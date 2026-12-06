"""Campaign helpers: pinned configuration and membership."""

from __future__ import annotations

import frappe
from frappe import _

from mxt_ai_sales.constants import VERSION_DOCTYPE

CAMPAIGN = "AIS Campaign"
MEMBER = "AIS Campaign Member"


def user_campaigns(user: str | None = None) -> list[str]:
	"""Campaigns the user is a member of."""
	user = user or frappe.session.user
	return frappe.get_all(MEMBER, filters={"user": user, "parenttype": CAMPAIGN}, pluck="parent", distinct=True)


def is_member(campaign: str, user: str | None = None) -> bool:
	user = user or frappe.session.user
	return bool(frappe.db.exists(MEMBER, {"parent": campaign, "parenttype": CAMPAIGN, "user": user}))


def pinned_snapshots(campaign, doctype: str) -> list[dict]:
	"""Snapshots pinned on a campaign for one configuration DocType, in pin order."""
	doc = campaign if not isinstance(campaign, str) else frappe.get_doc(CAMPAIGN, campaign)
	out = []
	for pin in doc.pinned_versions:
		if pin.config_doctype == doctype:
			out.append(frappe.get_doc(VERSION_DOCTYPE, pin.config_version).snapshot())
	return out


def pinned_snapshot(campaign, doctype: str) -> dict:
	snapshots = pinned_snapshots(campaign, doctype)
	if not snapshots:
		frappe.throw(_("The campaign has no pinned {0}. Activate it first.").format(_(doctype)))
	return snapshots[0]


def attribute_definitions(campaign) -> dict[str, frappe._dict]:
	"""Attribute definitions from the pinned industry and its pinned ancestors."""
	defs: dict[str, frappe._dict] = {}
	# Pins are stored nearest industry first; apply ancestors first.
	for snapshot in reversed(pinned_snapshots(campaign, "AIS Industry Profile")):
		for row in snapshot["content"].get("attributes", []):
			defs[row["attribute_key"]] = frappe._dict(row)
	return defs
