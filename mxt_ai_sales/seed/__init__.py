"""Idempotent seed packs.

A pack is a JSON file in ``packs/``: ``{"name", "description", "requires": [...],
"records": [{"doctype", "match": [fields], "data": {...}}]}``. Records are
matched on the ``match`` fields; a Draft match is updated, a match in any other
state is left alone, and a missing record is created as a Draft. Packs never
publish anything and never approve claims.

Load a pack from the Starter Packs page in Desk (AIS Administrators), or with::

	bench --site <site> execute mxt_ai_sales.seed.load_pack --kwargs '{"name": "<pack>"}'
"""

from __future__ import annotations

import json
from pathlib import Path

import frappe
from frappe import _

from mxt_ai_sales.ai_sales.config_document import has_any_role
from mxt_ai_sales.constants import CONFIG_DOCTYPES, DRAFT, ROLE_ADMIN, STATUS_FIELD
from mxt_ai_sales.engine.snapshot import content_hash
from mxt_ai_sales.versioning import doc_content

PACKS_DIR = Path(__file__).parent / "packs"


def available_packs() -> list[str]:
	return sorted(p.stem for p in PACKS_DIR.glob("*.json"))


def read_pack(name: str) -> dict:
	if name not in available_packs():
		frappe.throw(_("Unknown seed pack {0}. Available: {1}").format(name, ", ".join(available_packs())))
	return json.loads((PACKS_DIR / f"{name}.json").read_text(encoding="utf-8"))


def _filters(doctype: str, match: list[str], data: dict) -> dict:
	filters = {}
	for field in match:
		value = data.get(field)
		filters[field] = value if value not in (None, "") else ["is", "not set"]
	return filters


def _sanitize(doctype: str, data: dict) -> dict:
	data = dict(data)
	data.pop(STATUS_FIELD, None)
	data.pop("published_version", None)
	if doctype == "AIS Product":
		# Seed claims are examples; a reviewer must approve them.
		data["claims"] = [{**c, "is_approved": 0} for c in data.get("claims", [])]
	return data


def _upsert(record: dict, result: dict) -> None:
	doctype = record["doctype"]
	if doctype not in CONFIG_DOCTYPES:
		frappe.throw(_("Seed packs may only contain configuration records, not {0}").format(doctype))
	data = _sanitize(doctype, record["data"])
	existing = frappe.db.get_value(doctype, _filters(doctype, record["match"], data), "name")
	label = f"{doctype}: {existing or data.get(record['match'][0])}"

	if not existing:
		doc = frappe.get_doc({"doctype": doctype, **data})
		doc.insert()
		result["created"].append(f"{doctype}: {doc.name}")
		return

	doc = frappe.get_doc(doctype, existing)
	if doc.get(STATUS_FIELD) != DRAFT:
		result["skipped"].append(f"{label} ({doc.get(STATUS_FIELD)})")
		return
	before = content_hash(doc_content(doc))
	doc.update(data)
	if content_hash(doc_content(doc)) == before:
		result["unchanged"].append(label)
		return
	doc.save()
	result["updated"].append(label)


def _require_loader():
	if frappe.session.user != "Administrator" and not has_any_role({ROLE_ADMIN, "System Manager"}):
		frappe.throw(_("Only an AIS Administrator can load starter packs"), frappe.PermissionError)


def _record_label(record: dict) -> str:
	data = record["data"]
	return " / ".join(str(data.get(field) or "-") for field in record["match"])


def _record_state(record: dict) -> str:
	"""New, or the state of the record the pack would update."""
	data = _sanitize(record["doctype"], record["data"])
	existing = frappe.db.get_value(record["doctype"], _filters(record["doctype"], record["match"], data), STATUS_FIELD)
	return existing or "New"


@frappe.whitelist()
def get_packs() -> list[dict]:
	"""Packs with each record and what loading would do to it, for the Starter Packs page."""
	_require_page_user()
	out = []
	for name in available_packs():
		pack = read_pack(name)
		out.append(
			{
				"name": name,
				"title": pack.get("title") or name,
				"description": pack.get("description"),
				"requires": pack.get("requires", []),
				"records": [
					{"doctype": r["doctype"], "label": _record_label(r), "state": _record_state(r)} for r in pack["records"]
				],
			}
		)
	return out


@frappe.whitelist(methods=["POST"])
def load_starter_pack(name: str) -> dict:
	"""Load a pack from Desk. All or nothing: an error rolls the whole request back."""
	_require_page_user()
	return load_pack(name)


def _require_page_user():
	if frappe.session.user != "Administrator" and not has_any_role({ROLE_ADMIN}):
		frappe.throw(_("Only an AIS Administrator can load starter packs"), frappe.PermissionError)


def load_pack(name: str, _loaded: set | None = None) -> dict:
	"""Load a pack and the packs it requires. Safe to run any number of times."""
	_require_loader()
	_loaded = set() if _loaded is None else _loaded
	result = {"packs": [], "created": [], "updated": [], "unchanged": [], "skipped": []}
	if name in _loaded:
		return result
	_loaded.add(name)

	pack = read_pack(name)
	for required in pack.get("requires", []):
		sub = load_pack(required, _loaded)
		for key in result:
			result[key].extend(sub[key])

	for record in pack["records"]:
		_upsert(record, result)
	result["packs"].append(name)
	return result
