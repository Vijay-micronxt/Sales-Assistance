# Copyright (c) 2026, MicroNXT Solutions

import frappe
from frappe import _
from frappe.utils import cint, flt

from mxt_ai_sales.ai_sales.config_document import AISConfigDocument
from mxt_ai_sales.constants import PUBLISHED, RETIRED, VERSION_DOCTYPE, VERSION_PUBLISHED

DOCTYPE = "AIS Follow-up Policy"
POSITIVE_FIELDS = (
	"first_contact_within_days",
	"stale_after_days",
	"quotation_followup_days",
	"max_items_per_user",
	"dismiss_suppress_days",
)


def lines(text: str | None) -> list[str]:
	return [line.strip() for line in (text or "").splitlines() if line.strip()]


class AISFollowupPolicy(AISConfigDocument):
	def validate_config(self):
		for field in POSITIVE_FIELDS:
			if cint(self.get(field)) < 1:
				frappe.throw(_("{0} must be at least 1").format(self.meta.get_label(field)))
		if cint(self.opportunity_grace_days) < 0:
			frappe.throw(_("Opportunity grace days cannot be negative"))
		if not 50 <= flt(self.duplicate_name_similarity) <= 100:
			frappe.throw(_("Duplicate name similarity must be between 50 and 100"))
		reasons = [row.reason for row in self.reason_rules]
		if len(reasons) != len(set(reasons)):
			frappe.throw(_("Each follow-up reason can appear only once"))
		for domain in lines(self.internal_email_domains):
			if "@" in domain or "." not in domain:
				frappe.throw(_("{0} is not a domain like example.com").format(frappe.bold(domain)))
		if self.is_default:
			others = frappe.get_all(
				DOCTYPE,
				filters={"is_default": 1, "name": ["!=", self.name], "ais_status": ["!=", RETIRED]},
				pluck="name",
			)
			if others:
				frappe.throw(_("{0} is already the default policy").format(frappe.bold(others[0])))


def get_active_policy() -> frappe._dict:
	"""The published default policy, read from its immutable snapshot."""
	rows = frappe.get_all(
		DOCTYPE,
		filters={"is_default": 1, "ais_status": ["in", [PUBLISHED, "Draft", "In Review"]], "published_version": ["is", "set"]},
		pluck="published_version",
	)
	versions = [
		v for v in rows if frappe.db.get_value(VERSION_DOCTYPE, v, "status") == VERSION_PUBLISHED
	]
	if not versions:
		frappe.throw(_("Publish a default AIS Follow-up Policy first"), title=_("No follow-up policy"))
	version = versions[0]
	content = frappe.get_doc(VERSION_DOCTYPE, version).snapshot()["content"]
	return frappe._dict(
		version=version,
		default_owner=content.get("default_owner"),
		first_contact_within_days=cint(content["first_contact_within_days"]),
		stale_after_days=cint(content["stale_after_days"]),
		quotation_followup_days=cint(content["quotation_followup_days"]),
		opportunity_grace_days=cint(content["opportunity_grace_days"]),
		max_items_per_user=cint(content["max_items_per_user"]),
		dismiss_suppress_days=cint(content["dismiss_suppress_days"]),
		duplicate_name_similarity=flt(content["duplicate_name_similarity"]) / 100,
		not_people=lines(content.get("not_people")),
		internal_email_domains=[d.lower() for d in lines(content.get("internal_email_domains"))],
		priorities={r["reason"]: cint(r["priority"]) for r in content.get("reason_rules", []) if cint(r["enabled"])},
		labels={r["reason"]: r["label"] for r in content.get("reason_rules", [])},
	)
