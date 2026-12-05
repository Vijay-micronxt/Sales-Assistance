"""Publishing configuration into immutable AIS Config Version records."""

from __future__ import annotations

import json

import frappe
from frappe import _
from frappe.model import no_value_fields, table_fields
from frappe.utils import cint, flt, get_time, now_datetime

from mxt_ai_sales.constants import (
	CONFIG_DOCTYPES,
	RETIRED,
	STATUS_FIELD,
	VERSION_DOCTYPE,
	VERSION_PUBLISHED,
	VERSION_RETIRED,
	VERSION_SUPERSEDED,
)
from mxt_ai_sales.engine.snapshot import content_hash

# Workflow bookkeeping, not content.
NON_CONTENT_FIELDS = frozenset({STATUS_FIELD, "published_version"})
SNAPSHOT_SCHEMA = 1


def _normalize(df, value):
	if df.fieldtype in ("Int", "Check"):
		return cint(value)
	if df.fieldtype in ("Float", "Currency", "Percent"):
		return flt(value)
	if value in (None, ""):
		return None
	if df.fieldtype == "Time":
		return get_time(value).strftime("%H:%M:%S")
	if df.fieldtype in ("Date", "Datetime"):
		return str(value)
	return value


def _fields(meta):
	for df in meta.fields:
		if df.fieldtype in no_value_fields and df.fieldtype not in table_fields:
			continue
		# Credentials (Password and other restricted fields) are never part of
		# content: they are not snapshotted and can be rotated without a re-publish.
		if df.fieldtype == "Password" or df.permlevel or df.fieldname in NON_CONTENT_FIELDS:
			continue
		yield df


def doc_content(doc, exclude_child: dict[str, tuple[str, ...]] | None = None) -> dict:
	"""Content of ``doc`` as plain, normalised data.

	Password fields are never included. ``exclude_child`` maps a table field to
	child fields to leave out (used to compare editor changes separately from
	reviewer-only fields).
	"""
	exclude_child = exclude_child or {}
	out = {}
	for df in _fields(doc.meta):
		if df.fieldtype in table_fields:
			child_meta = frappe.get_meta(df.options)
			skip = set(exclude_child.get(df.fieldname, ()))
			rows = []
			for row in doc.get(df.fieldname) or []:
				rows.append(
					{
						cdf.fieldname: _normalize(cdf, row.get(cdf.fieldname))
						for cdf in _fields(child_meta)
						if cdf.fieldname not in skip
					}
				)
			out[df.fieldname] = rows
		else:
			out[df.fieldname] = _normalize(df, doc.get(df.fieldname))
	return out


def _config_links(doc):
	"""Yield (label, doctype, name, fieldname) for every link to another config record."""
	for df in doc.meta.fields:
		if df.fieldtype == "Link" and df.options in CONFIG_DOCTYPES and doc.get(df.fieldname):
			yield df.label, df.options, doc.get(df.fieldname), df.fieldname
		elif df.fieldtype in table_fields:
			child_meta = frappe.get_meta(df.options)
			for row in doc.get(df.fieldname) or []:
				for cdf in child_meta.fields:
					if cdf.fieldtype == "Link" and cdf.options in CONFIG_DOCTYPES and row.get(cdf.fieldname):
						label = f"{df.label} row {row.idx}"
						yield label, cdf.options, row.get(cdf.fieldname), f"{df.fieldname}.{cdf.fieldname}"


def collect_references(doc, exempt: tuple[str, ...] = ()) -> list[dict]:
	"""Resolve every referenced config record to its published version.

	Raise if a required reference has never been published or is retired.
	Fields in ``exempt`` are recorded when published but not required.
	"""
	refs, problems, seen = [], [], set()
	for label, doctype, name, fieldname in _config_links(doc):
		if (doctype, name) in seen:
			continue
		seen.add((doctype, name))
		row = frappe.db.get_value(doctype, name, [STATUS_FIELD, "published_version"], as_dict=True)
		version = row.published_version if row and row.get(STATUS_FIELD) != RETIRED else None
		if not version:
			if fieldname.split(".")[0] not in exempt:
				problems.append(_("{0}: {1} {2} is not published").format(label, _(doctype), frappe.bold(name)))
			continue
		refs.append(
			{
				"doctype": doctype,
				"name": name,
				"version": version,
				"version_no": cint(frappe.db.get_value(VERSION_DOCTYPE, version, "version_no")),
			}
		)
	if problems:
		frappe.throw(
			_("Publish the referenced records first:") + "<br>" + "<br>".join(problems),
			title=_("Unpublished references"),
		)
	return sorted(refs, key=lambda r: (r["doctype"], r["name"]))


def build_snapshot(doc, exempt: tuple[str, ...] = ()) -> dict:
	return {
		"schema": SNAPSHOT_SCHEMA,
		"doctype": doc.doctype,
		"name": doc.name,
		"content": doc_content(doc),
		"references": collect_references(doc, exempt),
	}


def _versions(doctype: str, name: str) -> list:
	return frappe.get_all(
		VERSION_DOCTYPE,
		filters={"source_doctype": doctype, "source_name": name},
		fields=["name", "version_no", "status"],
		order_by="version_no desc",
	)


def _set_status(version_name: str, status: str) -> None:
	# Status is the only mutable part of a version; set it directly so the
	# controller's immutability guard never needs a bypass.
	frappe.db.set_value(
		VERSION_DOCTYPE, version_name, {"status": status, "status_changed_on": now_datetime()}, update_modified=False
	)


def publish(doc, exempt: tuple[str, ...] = ()) -> str:
	snapshot = build_snapshot(doc, exempt)
	previous = _versions(doc.doctype, doc.name)
	version_no = (previous[0].version_no if previous else 0) + 1

	version = frappe.new_doc(VERSION_DOCTYPE)
	version.update(
		{
			"source_doctype": doc.doctype,
			"source_name": doc.name,
			"version_no": version_no,
			"status": VERSION_PUBLISHED,
			"published_by": frappe.session.user,
			"published_on": now_datetime(),
			"snapshot_json": json.dumps(snapshot, indent=1, sort_keys=True, ensure_ascii=False, default=str),
			"content_hash": content_hash(snapshot),
		}
	)
	version.flags.ais_versioning = True
	version.insert(ignore_permissions=True)

	for row in previous:
		if row.status == VERSION_PUBLISHED:
			_set_status(row.name, VERSION_SUPERSEDED)
	doc.db_set("published_version", version.name, update_modified=False)
	return version.name


def retire(doc) -> None:
	for row in _versions(doc.doctype, doc.name):
		if row.status == VERSION_PUBLISHED:
			_set_status(row.name, VERSION_RETIRED)


def get_published_snapshot(doctype: str, name: str) -> dict | None:
	"""The live published snapshot of a record, or None. For later phases."""
	rows = frappe.get_all(
		VERSION_DOCTYPE,
		filters={"source_doctype": doctype, "source_name": name, "status": VERSION_PUBLISHED},
		fields=["snapshot_json"],
		limit=1,
	)
	return json.loads(rows[0].snapshot_json) if rows else None
