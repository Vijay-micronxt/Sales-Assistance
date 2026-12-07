"""Sales Dashboard: what needs doing today, for the person looking at it.

Everything is read with the viewer's own permissions, so a Sales User sees only
their own items and campaigns.
"""

from __future__ import annotations

import frappe
from frappe import _
from frappe.utils import add_days, getdate, today

from mxt_ai_sales.ai_sales.config_document import has_any_role
from mxt_ai_sales.constants import ALL_CAMPAIGNS_ROLES, CLOSED_PROSPECT_STAGES, MANAGER_ROLES, PUBLISHED, ROLE_SALES

ITEM = "AIS Follow-up Item"
PROSPECT = "AIS Prospect"
STAGES = ("New", "Researching", "Contacted", "Engaged", "Qualified", "Disqualified", "Converted")


def _count(doctype: str, filters: dict) -> int:
	return len(frappe.get_list(doctype, filters=filters, pluck="name", limit_page_length=0))


def _action(key, label, count, hint, route, tone="orange"):
	return {"key": key, "label": label, "count": count, "hint": hint, "route": route, "tone": tone if count else "green"}


def _my_actions(user: str, day) -> list[dict]:
	open_prospects = {"assigned_to": user, "stage": ["not in", CLOSED_PROSPECT_STAGES]}
	return [
		_action(
			"followups",
			_("Follow-ups for today"),
			_count(ITEM, {"user": user, "for_date": day, "status": "Open"}),
			_("Your ranked list, with the reason for each"),
			["List", ITEM, {"user": user, "for_date": day, "status": "Open"}],
			"blue",
		),
		_action(
			"overdue_tasks",
			_("Overdue tasks"),
			_count("ToDo", {"allocated_to": user, "status": "Open", "date": ["<", day]}),
			_("ToDos past their date"),
			["List", "ToDo", {"allocated_to": user, "status": "Open", "date": ["<", day]}],
			"red",
		),
		_action(
			"next_actions",
			_("Prospect actions due"),
			_count(PROSPECT, {**open_prospects, "next_action_date": ["<=", day]}),
			_("Next action date is today or past"),
			["List", PROSPECT, {**open_prospects, "next_action_date": ["<=", day]}],
		),
		_action(
			"qualified",
			_("Qualified, no Opportunity"),
			_count(PROSPECT, {"assigned_to": user, "stage": "Qualified", "opportunity": ["is", "not set"]}),
			_("Create the Opportunity to move them on"),
			["List", PROSPECT, {"assigned_to": user, "stage": "Qualified"}],
			"green",
		),
	]


def _team_actions() -> list[dict]:
	open_findings = frappe.get_all("AIS Lead Finding", filters={"status": "Open"}, fields=["lead", "finding_type"])
	leads_with_issues = len({f.lead for f in open_findings})
	no_owner = len({f.lead for f in open_findings if f.finding_type == "Unassigned Owner"})
	return [
		_action(
			"no_owner",
			_("Leads with no owner"),
			no_owner,
			_("Assign a salesperson so someone follows up"),
			["ais-lead-review", {"problem": "Unassigned Owner"}],
			"red",
		),
		_action(
			"data_issues",
			_("Leads to clean up"),
			leads_with_issues,
			_("Missing details, test records or stale Leads"),
			["ais-lead-review", {}],
		),
		_action(
			"duplicates",
			_("Possible duplicate Leads"),
			frappe.db.count("AIS Duplicate Group", {"status": "Open"}),
			_("Review and merge, or mark as not duplicates"),
			["List", "AIS Duplicate Group", {"status": "Open"}],
		),
		_ai_action(),
		_discovery_action(),
		_action(
			"planned",
			_("Campaigns not started"),
			frappe.db.count("AIS Campaign", {"status": "Planned"}),
			_("Activate them to start adding prospects"),
			["List", "AIS Campaign", {"status": "Planned"}],
			"blue",
		),
	]


def _ai_action() -> dict:
	from mxt_ai_sales.research import RESEARCH, cap_usd, spent_this_month

	return _action(
		"ai_research",
		_("AI research to review"),
		frappe.db.count(RESEARCH, {"status": "Ready for Review"}),
		_("US${0} of US${1} AI budget used this month").format(f"{spent_this_month():.2f}", f"{cap_usd():g}"),
		["List", RESEARCH, {"status": "Ready for Review"}],
		"blue",
	)


def _discovery_action() -> dict:
	from mxt_ai_sales.discovery import BUSINESS

	return _action(
		"ai_discovery",
		_("New businesses to review"),
		frappe.db.count(BUSINESS, {"status": "New"}),
		_("Found by Lead Discovery; create Leads or reject them"),
		["ais-lead-discovery", {}],
		"blue",
	)


def _setup_checklist() -> list[dict]:
	policy = frappe.get_all(
		"AIS Follow-up Policy", filters={"is_default": 1, "ais_status": PUBLISHED}, fields=["name", "default_owner"], limit=1
	)
	sales_people = frappe.get_all("Has Role", filters={"role": ROLE_SALES, "parenttype": "User"}, pluck="parent", distinct=True)
	steps = [
		(
			_("Publish a default Follow-up Policy"),
			bool(policy),
			["List", "AIS Follow-up Policy", {}],
			_("Without it, the daily audit and follow-up lists do not run."),
		),
		(
			_("Set the Follow-up Policy's Default Owner"),
			bool(policy and policy[0].default_owner),
			["List", "AIS Follow-up Policy", {}],
			_("Leads with no real owner are suggested to this person."),
		),
		(
			_("Publish an industry and its scoring model"),
			bool(frappe.db.exists("AIS Industry Profile", {"ais_status": PUBLISHED}))
			and bool(frappe.db.exists("AIS Scoring Model", {"ais_status": PUBLISHED})),
			["List", "AIS Scoring Model", {}],
			_("A campaign needs both."),
		),
		(
			_("Give salespeople the AIS Sales User role"),
			bool([u for u in sales_people if u not in ("Administrator", frappe.session.user)]),
			["List", "User", {"enabled": 1, "user_type": "System User"}],
			_("Each person then gets their own follow-up list."),
		),
		(
			_("Activate a campaign"),
			bool(frappe.db.exists("AIS Campaign", {"status": "Active"})),
			["List", "AIS Campaign", {}],
			_("Prospects are added to an active campaign."),
		),
	]
	return [{"label": label, "done": done, "route": route, "hint": hint} for label, done, route, hint in steps]


def _team_table(day) -> list[dict]:
	rows = frappe.get_all(
		ITEM,
		filters={"for_date": day},
		fields=["user", "status", "count(name) as n"],
		group_by="user, status",
	)
	people: dict[str, dict] = {}
	for r in rows:
		person = people.setdefault(r.user, {"user": r.user, "Open": 0, "Done": 0, "Snoozed": 0, "Dismissed": 0})
		person[r.status] = r.n
	overdue = frappe.get_all(
		"ToDo",
		filters={"status": "Open", "date": ["<", day], "allocated_to": ["in", list(people) or [""]]},
		fields=["allocated_to", "count(name) as n"],
		group_by="allocated_to",
	)
	for r in overdue:
		people[r.allocated_to]["overdue"] = r.n
	out = sorted(people.values(), key=lambda p: (-p["Open"], p["user"]))
	for p in out:
		p.setdefault("overdue", 0)
		p["full_name"] = frappe.utils.get_fullname(p["user"])
	return out


def _campaigns() -> list[dict]:
	campaigns = frappe.get_list(
		"AIS Campaign",
		filters={"status": ["in", ["Active", "Paused"]]},
		fields=["name", "campaign_name", "status", "industry", "end_date"],
		order_by="modified desc",
		limit_page_length=10,
	)
	for c in campaigns:
		counts = frappe.get_list(
			PROSPECT, filters={"campaign": c.name}, fields=["stage", "count(name) as n"], group_by="stage"
		)
		by_stage = {r.stage: r.n for r in counts}
		c["stages"] = [{"stage": s, "count": by_stage.get(s, 0)} for s in STAGES]
		c["total"] = sum(by_stage.values())
		c["qualified"] = by_stage.get("Qualified", 0) + by_stage.get("Converted", 0)
	return campaigns


@frappe.whitelist()
def get_dashboard() -> dict:
	user = frappe.session.user
	day = getdate(today())
	is_manager = user == "Administrator" or has_any_role(MANAGER_ROLES)
	sees_team = user == "Administrator" or has_any_role(ALL_CAMPAIGNS_ROLES)

	my_items = frappe.get_list(
		ITEM,
		filters={"user": user, "for_date": day, "status": "Open"},
		fields=["name", "priority", "reason", "reason_code", "reference_doctype", "reference_name", "reference_title", "campaign"],
		order_by="priority desc, creation asc",
		limit_page_length=8,
	)
	audit = frappe.get_all(
		"AIS Lead Audit", fields=["name", "status", "finished_on", "leads_checked"], order_by="creation desc", limit=1
	)
	data = {
		"user": user,
		"full_name": frappe.utils.get_fullname(user),
		"today": str(day),
		"is_manager": is_manager,
		"my_actions": _my_actions(user, day),
		"my_items": my_items,
		"has_list_today": bool(frappe.db.exists(ITEM, {"user": user, "for_date": day})),
		"campaigns": _campaigns(),
		"last_audit": audit[0] if audit else None,
		"stale_audit": not audit or not audit[0].finished_on or getdate(audit[0].finished_on) < add_days(day, -2),
	}
	if sees_team:
		data["team_actions"] = _team_actions()
		data["team"] = _team_table(day)
	if is_manager:
		data["setup"] = _setup_checklist()
	return data
