"""Daily follow-up lists: each salesperson's short, ranked list with reasons."""

from __future__ import annotations

import frappe
from frappe import _
from frappe.utils import add_days, date_diff, get_datetime, getdate, now_datetime, today

from mxt_ai_sales.ai_sales.config_document import has_any_role
from mxt_ai_sales.ai_sales.doctype.ais_follow_up_policy.ais_follow_up_policy import get_active_policy
from mxt_ai_sales.constants import CLOSED_PROSPECT_STAGES, MANAGER_ROLES, OPEN_LEAD_STATUSES
from mxt_ai_sales.engine.followup import Candidate, build_lists
from mxt_ai_sales.hygiene import last_activity

ITEM = "AIS Follow-up Item"


class _Collector:
	def __init__(self, policy, on_date):
		self.policy = policy
		self.on_date = getdate(on_date)
		self.not_people = {u.lower() for u in policy.not_people}
		self.candidates: list[Candidate] = []
		self.titles: dict[tuple[str, str], str] = {}
		self.campaigns: dict[tuple[str, str], str] = {}

	def person(self, user: str | None) -> str | None:
		"""The user if they are a real, enabled person; else the default owner."""
		if user and user.lower() not in self.not_people and frappe.db.get_value("User", user, "enabled"):
			return user
		return self.policy.default_owner

	def add(self, user, reason, doctype, name, detail, age_days=0, title=None, campaign=None):
		user = self.person(user)
		if not user:
			return
		self.candidates.append(Candidate(user, reason, doctype, name, detail, max(int(age_days), 0)))
		self.titles[(doctype, name)] = title or name
		if campaign:
			self.campaigns[(doctype, name)] = campaign

	def days_since(self, value) -> int:
		return date_diff(self.on_date, get_datetime(value).date())

	# ------------------------------------------------------------- sources
	def prospects(self):
		active = frappe.get_all("AIS Campaign", filters={"status": "Active"}, fields=["name", "campaign_manager"])
		managers = {c.name: c.campaign_manager for c in active}
		if not managers:
			return
		rows = frappe.get_all(
			"AIS Prospect",
			filters={"campaign": ["in", list(managers)], "stage": ["not in", CLOSED_PROSPECT_STAGES]},
			fields=["name", "company_name", "campaign", "stage", "assigned_to", "next_action", "next_action_date", "opportunity"],
		)
		for p in rows:
			user = p.assigned_to or managers[p.campaign]
			if p.next_action_date and getdate(p.next_action_date) <= self.on_date:
				late = date_diff(self.on_date, p.next_action_date)
				when = _("due today") if late == 0 else _("{0} days overdue").format(late)
				self.add(user, "next_action_due", "AIS Prospect", p.name,
					_("{0} ({1})").format(p.next_action or _("Next action"), when), late, p.company_name, p.campaign)
			if p.stage == "Qualified" and not p.opportunity:
				self.add(user, "qualified_no_opportunity", "AIS Prospect", p.name,
					_("Qualified but no Opportunity yet"), 0, p.company_name, p.campaign)

	def todos(self):
		rows = frappe.get_all(
			"ToDo",
			filters={"status": "Open", "date": ["<", self.on_date], "reference_type": ["in", ["Lead", "Opportunity", "Quotation"]]},
			fields=["name", "allocated_to", "date", "description", "reference_type", "reference_name"],
		)
		for t in rows:
			late = date_diff(self.on_date, t.date)
			text = frappe.utils.strip_html(t.description or "")[:120]
			self.add(t.allocated_to, "overdue_todo", t.reference_type, t.reference_name,
				_("Task {0} days overdue: {1}").format(late, text), late)

	def leads(self):
		rows = frappe.get_all(
			"Lead",
			filters={"disabled": 0, "status": ["in", OPEN_LEAD_STATUSES]},
			fields=["name", "title", "status", "lead_owner", "creation"],
		)
		activity = last_activity([r.name for r in rows])
		for lead in rows:
			owner = lead.lead_owner
			if not owner or owner.lower() in self.not_people:
				self.add(None, "lead_unassigned", "Lead", lead.name,
					_("No salesperson owns this Lead; assign one"), self.days_since(lead.creation), lead.title)
				continue
			last = activity.get(lead.name)
			if not last:
				age = self.days_since(lead.creation)
				if lead.status == "Lead" and age >= self.policy.first_contact_within_days:
					self.add(owner, "new_lead_uncontacted", "Lead", lead.name,
						_("New {0} days ago, no contact logged yet").format(age), age, lead.title)
					continue
			since = last or lead.creation
			quiet = self.days_since(since)
			if quiet > self.policy.stale_after_days:
				self.add(owner, "stale_lead", "Lead", lead.name,
					_("No activity for {0} days; status {1}").format(quiet, lead.status), quiet, lead.title)

	def opportunities(self):
		cutoff = add_days(self.on_date, -self.policy.opportunity_grace_days)
		rows = frappe.get_all(
			"Opportunity",
			filters={"status": ["in", ["Open", "Replied"]], "expected_closing": ["<", cutoff]},
			fields=["name", "title", "opportunity_owner", "expected_closing", "owner"],
		)
		for o in rows:
			late = date_diff(self.on_date, o.expected_closing)
			self.add(o.opportunity_owner or o.owner, "opportunity_overdue", "Opportunity", o.name,
				_("Expected to close {0} days ago").format(late), late, o.title)

	def quotations(self):
		cutoff = add_days(self.on_date, -self.policy.quotation_followup_days)
		rows = frappe.get_all(
			"Quotation",
			filters={"docstatus": 1, "status": "Open", "transaction_date": ["<=", cutoff]},
			fields=["name", "title", "owner", "transaction_date", "party_name"],
		)
		for q in rows:
			last_mail = frappe.db.get_value(
				"Communication", {"reference_doctype": "Quotation", "reference_name": q.name}, "max(communication_date)"
			)
			if last_mail and getdate(last_mail) > getdate(cutoff):
				continue
			age = date_diff(self.on_date, q.transaction_date)
			self.add(q.owner, "quotation_no_followup", "Quotation", q.name,
				_("Quotation sent {0} days ago with no follow-up").format(age), age, q.title or q.party_name)


def _suppressed(on_date, policy) -> list[tuple[str, str, str, str]]:
	since = add_days(on_date, -policy.dismiss_suppress_days)
	rows = frappe.get_all(
		ITEM,
		filters={"status": ["in", ["Dismissed", "Snoozed"]]},
		fields=["user", "reason_code", "reference_doctype", "reference_name", "status", "snoozed_until", "resolved_on"],
	)
	keys = []
	for r in rows:
		if r.status == "Snoozed" and r.snoozed_until and getdate(r.snoozed_until) > getdate(on_date):
			keys.append((r.user, r.reason_code, r.reference_doctype, r.reference_name))
		elif r.status == "Dismissed" and r.resolved_on and getdate(r.resolved_on) > getdate(since):
			keys.append((r.user, r.reason_code, r.reference_doctype, r.reference_name))
	return keys


def generate(on_date=None, users: list[str] | None = None) -> dict[str, int]:
	"""Rebuild the Open items for a date. Done, snoozed and dismissed items are kept.

	Running it again the same day gives the same list. Returns {user: count}.
	"""
	policy = get_active_policy()
	on_date = getdate(on_date or today())
	collector = _Collector(policy, on_date)
	collector.prospects()
	collector.todos()
	collector.leads()
	collector.opportunities()
	collector.quotations()

	already_handled = {
		(r.user, r.reason_code, r.reference_doctype, r.reference_name)
		for r in frappe.get_all(
			ITEM,
			filters={"for_date": on_date, "status": ["in", ["Done", "Dismissed", "Snoozed"]]},
			fields=["user", "reason_code", "reference_doctype", "reference_name"],
		)
	}
	lists = build_lists(
		collector.candidates,
		policy.priorities,
		policy.max_items_per_user,
		suppressed=set(_suppressed(on_date, policy)) | already_handled,
	)
	if users is not None:
		lists = {u: items for u, items in lists.items() if u in users}

	delete_filters = {"for_date": on_date, "status": "Open"}
	if users is not None:
		delete_filters["user"] = ["in", users]
	frappe.db.delete(ITEM, delete_filters)

	counts = {}
	for user, items in lists.items():
		for candidate, priority in items:
			label = policy.labels.get(candidate.reason, candidate.reason)
			frappe.get_doc(
				{
					"doctype": ITEM,
					"user": user,
					"for_date": on_date,
					"priority": priority,
					"status": "Open",
					"reason_code": candidate.reason,
					"reason": f"{label}: {candidate.detail}",
					"reference_doctype": candidate.reference_doctype,
					"reference_name": candidate.reference_name,
					"reference_title": collector.titles.get((candidate.reference_doctype, candidate.reference_name)),
					"campaign": collector.campaigns.get((candidate.reference_doctype, candidate.reference_name)),
				}
			).insert(ignore_permissions=True)
		counts[user] = len(items)
	return counts


def scheduled_generate():
	try:
		get_active_policy()
	except frappe.ValidationError:
		return
	generate()


@frappe.whitelist()
def refresh_my_list() -> int:
	"""Rebuild today's list for the current user."""
	user = frappe.session.user
	return generate(users=[user]).get(user, 0)


@frappe.whitelist()
def refresh_all_lists() -> dict:
	if not has_any_role(MANAGER_ROLES):
		frappe.throw(_("Only an AIS Campaign Manager or Administrator can do this"), frappe.PermissionError)
	return generate()


@frappe.whitelist()
def set_item_status(name: str, status: str, snoozed_until: str | None = None) -> str:
	item = frappe.get_doc(ITEM, name)
	item.check_permission("write")
	item.status = status
	item.snoozed_until = snoozed_until if status == "Snoozed" else None
	item.save()
	return item.status
