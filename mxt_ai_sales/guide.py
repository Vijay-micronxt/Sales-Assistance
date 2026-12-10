"""Data for the Guide page: the reader's roles and how far this site has got with setup."""

from __future__ import annotations

import frappe
from frappe import _

from mxt_ai_sales.ai_sales.config_document import has_any_role
from mxt_ai_sales.constants import FULL_VIEW_ROLES, PUBLISHED, ROLES, ROLE_SALES


def _require_ais_user():
	if frappe.session.user == "Administrator":
		return
	if not set(frappe.get_roles()) & set(ROLES):
		frappe.throw(_("The AI Sales guide is for people with an AI Sales role."), frappe.PermissionError)


def _published(doctype: str) -> int:
	return frappe.db.count(doctype, {"ais_status": PUBLISHED})


def _people_with(role: str) -> int:
	users = frappe.get_all("Has Role", filters={"role": role, "parenttype": "User"}, pluck="parent", distinct=True)
	return len([u for u in users if u not in ("Administrator", "Guest")])


def _ai_ready() -> bool:
	from mxt_ai_sales.research import api_keys, settings

	return bool(settings().enabled and api_keys()[0])


@frappe.whitelist()
def get_guide() -> dict:
	"""Who is reading, and which setup steps this site has done. Counts only, never records."""
	_require_ais_user()
	policy = frappe.get_all(
		"AIS Follow-up Policy", filters={"is_default": 1, "ais_status": PUBLISHED}, fields=["default_owner"], limit=1
	)
	steps = [
		("packs", _("Load a starter pack"), bool(frappe.db.count("AIS Industry Profile")), "ais-starter-packs"),
		("publish", _("Publish an industry, its pain points and policy"), bool(_published("AIS Industry Profile")), "List/AIS Industry Profile"),
		("followup", _("Publish a default Follow-up Policy with a Default Owner"), bool(policy and policy[0].default_owner), "List/AIS Follow-up Policy"),
		("roles", _("Give people their AI Sales roles"), _people_with(ROLE_SALES) > 0, "List/User"),
		("audit", _("Run the first Lead audit"), bool(frappe.db.count("AIS Lead Audit")), "ais-lead-review"),
		("ai", _("Turn on AI in AIS AI Settings"), _ai_ready(), "Form/AIS AI Settings"),
		("research", _("Research a Lead with AI"), bool(frappe.db.count("AIS Lead Research")), "ais-lead-review"),
		("discovery", _("Run a Lead Discovery search"), bool(frappe.db.count("AIS Discovery Search")), "ais-lead-discovery"),
		("campaign", _("Activate a campaign"), bool(frappe.db.exists("AIS Campaign", {"status": "Active"})), "List/AIS Campaign"),
	]
	return {
		"roles": sorted(set(frappe.get_roles()) & set(ROLES)) or (["Administrator"] if frappe.session.user == "Administrator" else []),
		"steps": [{"key": k, "label": label, "done": done, "route": route} for k, label, done, route in steps],
		"can_check_health": has_any_role(FULL_VIEW_ROLES),
		"counts": {
			"industries": _published("AIS Industry Profile"),
			"products": _published("AIS Product"),
			"leads_researched": frappe.db.count("AIS Lead Research"),
			"discovery_searches": frappe.db.count("AIS Discovery Search"),
		},
	}
