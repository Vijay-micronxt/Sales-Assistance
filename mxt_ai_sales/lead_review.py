"""Lead Review: the audit's findings shown as one row per Lead, with actions."""

from __future__ import annotations

import json

import frappe
from frappe import _

from mxt_ai_sales.hygiene import FINDING, apply_finding, dismiss_finding, require_manager
from mxt_ai_sales.research import can_research_now, latest_research

# Most serious first; the order chips appear in on each row.
PROBLEM_ORDER = (
	"Possible Test or Spam",
	"Unassigned Owner",
	"Missing Contact",
	"Missing Company",
	"Missing Source",
	"Internal Contact",
	"Stale",
)
# Suggestions that "Apply suggestions" may write without a separate click.
# Disabling a Lead is never bulk-applied; it has its own button.
SAFE_FIELDS = ("lead_owner", "company_name")
MAX_ROWS = 500


def _as_list(value) -> list:
	if value in (None, ""):
		return []
	return json.loads(value) if isinstance(value, str) else list(value)


def _open_findings(leads: list[str] | None = None) -> list[frappe._dict]:
	filters = {"status": "Open"}
	if leads is not None:
		filters["lead"] = ["in", leads or [""]]
	return frappe.get_list(
		FINDING,
		filters=filters,
		fields=["name", "lead", "lead_title", "finding_type", "detail", "suggested_field", "suggested_value"],
		limit_page_length=0,
	)


@frappe.whitelist()
def get_lead_review(problem: str | None = None, owner: str | None = None, search: str | None = None) -> dict:
	"""One row per Lead with open findings, most problems first, plus totals per problem."""
	findings = _open_findings()
	by_lead: dict[str, list] = {}
	for f in findings:
		by_lead.setdefault(f.lead, []).append(f)

	leads = {
		row.name: row
		for row in frappe.get_all(
			"Lead",
			filters={"name": ["in", list(by_lead) or [""]]},
			fields=["name", "title", "lead_name", "company_name", "lead_owner", "status", "email_id", "mobile_no", "source"],
		)
	}
	totals = {p: 0 for p in PROBLEM_ORDER}
	rows = []
	needle = (search or "").strip().lower()
	for name, items in by_lead.items():
		lead = leads.get(name)
		if not lead:
			continue
		items.sort(key=lambda f: PROBLEM_ORDER.index(f.finding_type) if f.finding_type in PROBLEM_ORDER else 99)
		for f in items:
			totals[f.finding_type] = totals.get(f.finding_type, 0) + 1
		types = [f.finding_type for f in items]
		if problem and problem not in types:
			continue
		if owner and (lead.lead_owner or "") != owner:
			continue
		if needle and needle not in " ".join(str(v or "") for v in (name, lead.title, lead.company_name, lead.lead_name)).lower():
			continue
		owner_finding = next((f for f in items if f.finding_type == "Unassigned Owner"), None)
		rows.append(
			{
				"lead": name,
				"title": (lead.title or lead.lead_name or name).strip(),
				"company_name": lead.company_name,
				"lead_owner": lead.lead_owner,
				"status": lead.status,
				"suggested_owner": owner_finding.suggested_value if owner_finding else None,
				"applicable": sum(1 for f in items if f.suggested_field in SAFE_FIELDS and f.suggested_value),
				"problems": [
					{
						"name": f.name,
						"type": f.finding_type,
						"detail": f.detail,
						"suggested_field": f.suggested_field,
						"suggested_value": f.suggested_value,
					}
					for f in items
				],
			}
		)
	rows.sort(key=lambda r: (-len(r["problems"]), r["title"].lower()))
	shown = rows[:MAX_ROWS]
	names = [r["lead"] for r in shown]
	research = latest_research(names)
	eligible = can_research_now(names)
	for r in shown:
		r["ai"] = research.get(r["lead"])
		r["can_research"] = r["lead"] in eligible
	last_audit = frappe.get_all(
		"AIS Lead Audit", fields=["name", "status", "finished_on", "leads_checked"], order_by="creation desc", limit=1
	)
	return {
		"rows": shown,
		"total_leads": len(rows),
		"totals": {k: v for k, v in totals.items() if v},
		"last_audit": last_audit[0] if last_audit else None,
		"can_act": frappe.has_permission(FINDING, "write"),
	}


def _apply_safe(findings) -> dict:
	results = {}
	for f in findings:
		if f.suggested_field not in SAFE_FIELDS or not f.suggested_value:
			continue
		try:
			frappe.db.savepoint("ais_review")
			results[f.name] = apply_finding(f.name)
		except Exception as e:
			frappe.db.rollback(save_point="ais_review")
			results[f.name] = f"Error: {e}"
	return results


@frappe.whitelist(methods=["POST"])
def apply_suggestions(leads) -> dict:
	"""Apply the owner and company suggestions of the given Leads. Never disables a Lead."""
	require_manager()
	return _apply_safe(_open_findings(_as_list(leads)))


@frappe.whitelist(methods=["POST"])
def assign_owner(leads, user: str) -> dict:
	"""Set a chosen salesperson as owner of Leads whose owner was flagged."""
	require_manager()
	if not frappe.db.get_value("User", user, "enabled"):
		frappe.throw(_("{0} is not an enabled user").format(user))
	results = {}
	for f in _open_findings(_as_list(leads)):
		if f.finding_type != "Unassigned Owner":
			continue
		try:
			frappe.db.savepoint("ais_review")
			results[f.lead] = apply_finding(f.name, user)
		except Exception as e:
			frappe.db.rollback(save_point="ais_review")
			results[f.lead] = f"Error: {e}"
	return results


@frappe.whitelist(methods=["POST"])
def dismiss_lead(lead: str) -> int:
	"""Dismiss every open finding on a Lead. Later audits leave them dismissed."""
	require_manager()
	findings = _open_findings([lead])
	for f in findings:
		dismiss_finding(f.name)
	return len(findings)
