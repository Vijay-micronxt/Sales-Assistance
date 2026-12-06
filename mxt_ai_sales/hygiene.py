"""Lead data-quality audit: findings and duplicate groups.

The audit only proposes. A Campaign Manager or Administrator applies,
acknowledges, dismisses or merges; ERPNext then makes the change.
"""

from __future__ import annotations

import json

import frappe
from frappe import _
from frappe.utils import cint, date_diff, get_datetime, now_datetime, today

from mxt_ai_sales.ai_sales.config_document import has_any_role
from mxt_ai_sales.ai_sales.doctype.ais_follow_up_policy.ais_follow_up_policy import get_active_policy
from mxt_ai_sales.constants import MANAGER_ROLES, OPEN_LEAD_STATUSES
from mxt_ai_sales.engine.duplicates import find_groups, make_record, pick_keeper
from mxt_ai_sales.engine.lead_checks import email_domain, spam_signals, suggest_owner

FINDING = "AIS Lead Finding"
GROUP = "AIS Duplicate Group"
AUDIT = "AIS Lead Audit"

# Leads the audit looks at: not disabled and not finished with.
SKIPPED_STATUSES = ("Converted", "Do Not Contact")
# Fields a finding may change on a Lead when a person applies it.
APPLICABLE_FIELDS = {"lead_owner", "company_name", "disabled"}
STATUS_PROGRESS = {
	"Lead": 0,
	"Open": 1,
	"Lost Quotation": 1,
	"Replied": 2,
	"Interested": 3,
	"Opportunity": 4,
	"Quotation": 5,
	"Converted": 6,
}
LEAD_FIELDS = [
	"name",
	"title",
	"lead_name",
	"company_name",
	"email_id",
	"mobile_no",
	"phone",
	"whatsapp_no",
	"website",
	"city",
	"status",
	"source",
	"lead_owner",
	"owner",
	"modified_by",
	"creation",
]


def require_manager():
	if not has_any_role(MANAGER_ROLES):
		frappe.throw(_("Only an AIS Campaign Manager or Administrator can do this"), frappe.PermissionError)


# --------------------------------------------------------------------- data
def load_leads() -> list[frappe._dict]:
	return frappe.get_all(
		"Lead",
		filters={"disabled": 0, "status": ["not in", SKIPPED_STATUSES]},
		fields=LEAD_FIELDS,
		order_by="creation asc",
	)


def load_contact_details(lead_names: list[str]) -> dict[str, frappe._dict]:
	"""Emails, phones and company names from Contacts linked to each Lead."""
	out = {name: frappe._dict(emails=[], phones=[], companies=[]) for name in lead_names}
	if not lead_names:
		return out
	links = frappe.get_all(
		"Dynamic Link",
		filters={"link_doctype": "Lead", "parenttype": "Contact", "link_name": ["in", lead_names]},
		fields=["parent", "link_name"],
	)
	by_contact: dict[str, list[str]] = {}
	for link in links:
		by_contact.setdefault(link.parent, []).append(link.link_name)
	if not by_contact:
		return out
	contacts = list(by_contact)
	for c in frappe.get_all("Contact", filters={"name": ["in", contacts]}, fields=["name", "email_id", "mobile_no", "phone", "company_name"]):
		for lead in by_contact[c.name]:
			out[lead].emails.append(c.email_id)
			out[lead].phones.extend([c.mobile_no, c.phone])
			out[lead].companies.append(c.company_name)
	for row in frappe.get_all("Contact Email", filters={"parent": ["in", contacts]}, fields=["parent", "email_id"]):
		for lead in by_contact[row.parent]:
			out[lead].emails.append(row.email_id)
	for row in frappe.get_all("Contact Phone", filters={"parent": ["in", contacts]}, fields=["parent", "phone"]):
		for lead in by_contact[row.parent]:
			out[lead].phones.append(row.phone)
	return out


def last_activity(lead_names: list[str]) -> dict[str, object]:
	"""Latest human activity per Lead: emails, comments, notes, ToDos, Opportunities.

	Edits to the Lead record itself are not counted, so fixes applied by the
	audit never make a quiet Lead look active.
	"""
	result: dict[str, object] = {}
	if not lead_names:
		return result

	def take(rows):
		for row in rows:
			if row.at and (row.ref not in result or get_datetime(row.at) > get_datetime(result[row.ref])):
				result[row.ref] = row.at

	take(frappe.get_all("Communication", filters={"reference_doctype": "Lead", "reference_name": ["in", lead_names]},
		fields=["reference_name as ref", "max(communication_date) as at"], group_by="reference_name"))
	take(frappe.get_all("Comment", filters={"reference_doctype": "Lead", "reference_name": ["in", lead_names], "comment_type": "Comment"},
		fields=["reference_name as ref", "max(creation) as at"], group_by="reference_name"))
	take(frappe.get_all("CRM Note", filters={"parenttype": "Lead", "parent": ["in", lead_names]},
		fields=["parent as ref", "max(added_on) as at"], group_by="parent"))
	take(frappe.get_all("ToDo", filters={"reference_type": "Lead", "reference_name": ["in", lead_names]},
		fields=["reference_name as ref", "max(modified) as at"], group_by="reference_name"))
	take(frappe.get_all("Opportunity", filters={"opportunity_from": "Lead", "party_name": ["in", lead_names]},
		fields=["party_name as ref", "max(modified) as at"], group_by="party_name"))
	return result


# ------------------------------------------------------------------ checks
def check_lead(lead, contact, activity_at, policy) -> list[dict]:
	"""Return the findings for one Lead as plain dicts."""
	findings = []
	emails = [e for e in [lead.email_id, *contact.emails] if e]
	phones = [p for p in [lead.mobile_no, lead.phone, lead.whatsapp_no, *contact.phones] if p]
	not_people = {u.lower() for u in policy.not_people}

	if not lead.lead_owner or lead.lead_owner.lower() in not_people:
		suggestion = suggest_owner([lead.owner, lead.modified_by], policy.not_people, policy.default_owner)
		findings.append(
			{
				"finding_type": "Unassigned Owner",
				"detail": _("Owner is {0}, which is not a salesperson").format(lead.lead_owner or _("empty")),
				"suggested_field": "lead_owner" if suggestion else None,
				"suggested_value": suggestion,
			}
		)
	if not emails and not phones:
		findings.append({"finding_type": "Missing Contact", "detail": _("No email or phone on the Lead or its Contacts")})
	if not lead.company_name:
		company = next((c for c in contact.companies if c), None)
		findings.append(
			{
				"finding_type": "Missing Company",
				"detail": _("Organization name is empty"),
				"suggested_field": "company_name" if company else None,
				"suggested_value": company,
			}
		)
	if not lead.source:
		findings.append({"finding_type": "Missing Source", "detail": _("Source is empty, so channel results cannot be measured")})

	signals = spam_signals([lead.lead_name, lead.company_name, lead.title], phones)
	if signals:
		findings.append(
			{
				"finding_type": "Possible Test or Spam",
				"detail": "; ".join(signals),
				"suggested_field": "disabled",
				"suggested_value": "1",
			}
		)
	internal = sorted({e for e in emails if email_domain(e) in policy.internal_email_domains})
	if internal:
		findings.append(
			{
				"finding_type": "Internal Contact",
				"detail": _("Contact details belong to our own team: {0}").format(", ".join(internal)),
			}
		)
	if lead.status in OPEN_LEAD_STATUSES:
		since = activity_at or lead.creation
		days = date_diff(today(), get_datetime(since).date())
		if days > policy.stale_after_days:
			what = _("last activity") if activity_at else _("created, no activity since")
			findings.append(
				{
					"finding_type": "Stale",
					"detail": _("Status {0}; {1} {2} days ago").format(lead.status, what, days),
				}
			)
	return findings


# ------------------------------------------------------------------ upserts
def _sync_findings(audit_name, per_lead: dict[str, list[dict]], checked: set[str]) -> int:
	existing: dict[tuple[str, str], list] = {}
	for row in frappe.get_all(FINDING, fields=["name", "lead", "finding_type", "status"], order_by="creation asc"):
		existing.setdefault((row.lead, row.finding_type), []).append(row)

	now = now_datetime()
	current = {(lead, f["finding_type"]) for lead, items in per_lead.items() for f in items}
	for lead, items in per_lead.items():
		for f in items:
			rows = existing.get((lead, f["finding_type"]), [])
			if any(r.status in ("Dismissed", "Acknowledged") for r in rows):
				continue
			open_row = next((r for r in rows if r.status == "Open"), None)
			values = {
				"detail": f["detail"],
				"suggested_field": f.get("suggested_field"),
				"suggested_value": f.get("suggested_value"),
				"last_audit": audit_name,
			}
			if open_row:
				frappe.db.set_value(FINDING, open_row.name, values, update_modified=False)
			else:
				frappe.get_doc({"doctype": FINDING, "lead": lead, "finding_type": f["finding_type"], "status": "Open", "first_seen": now, **values}).insert(ignore_permissions=True)

	# Issues that went away on their own.
	for (lead, finding_type), rows in existing.items():
		if lead in checked and (lead, finding_type) not in current:
			for r in rows:
				if r.status == "Open":
					frappe.db.set_value(FINDING, r.name, {"status": "Resolved", "resolved_on": now, "last_audit": audit_name})
	# Leads that are no longer audited (converted, disabled, merged away).
	for (lead, _type), rows in existing.items():
		if lead not in checked:
			for r in rows:
				if r.status == "Open":
					frappe.db.set_value(FINDING, r.name, {"status": "Resolved", "resolved_on": now})
	return frappe.db.count(FINDING, {"status": "Open"})


def _sync_groups(audit_name, leads, contacts, policy) -> int:
	by_name = {lead.name: lead for lead in leads}
	internal = policy.internal_email_domains
	records = []
	ignore = set()
	for lead in leads:
		c = contacts[lead.name]
		emails = [lead.email_id, *c.emails]
		ignore.update(e.lower() for e in emails if e and email_domain(e) in internal)
		records.append(
			make_record(
				lead.name,
				[lead.company_name, lead.lead_name, lead.title, *c.companies],
				emails,
				[lead.mobile_no, lead.phone, lead.whatsapp_no, *c.phones],
			)
		)
	groups = find_groups(records, policy.duplicate_name_similarity, ignore_emails=ignore)

	existing = {g.member_key: g for g in frappe.get_all(GROUP, fields=["name", "member_key", "status"])}
	seen = set()
	now = now_datetime()
	for group in groups:
		key = ",".join(group.members)
		seen.add(key)
		prior = existing.get(key)
		if prior and prior.status != "Open":
			continue
		keep = pick_keeper(
			{
				m: {
					"progress": STATUS_PROGRESS.get(by_name[m].status, 0),
					"filled": sum(1 for f in ("company_name", "email_id", "mobile_no", "phone", "source", "city", "website") if by_name[m].get(f)),
					"created": by_name[m].creation,
				}
				for m in group.members
			}
		)
		members = [
			{
				"lead": m,
				"lead_title": by_name[m].title or by_name[m].lead_name,
				"lead_status": by_name[m].status,
				"lead_owner": by_name[m].lead_owner,
				"created_on": by_name[m].creation,
			}
			for m in group.members
		]
		if prior:
			doc = frappe.get_doc(GROUP, prior.name)
			doc.match_reasons = "\n".join(group.reasons)
			doc.last_audit = audit_name
			doc.set("members", members)
			if doc.keep_lead not in group.members:
				doc.keep_lead = keep
			doc.save(ignore_permissions=True)
		else:
			frappe.get_doc(
				{
					"doctype": GROUP,
					"status": "Open",
					"member_key": key,
					"keep_lead": keep,
					"match_reasons": "\n".join(group.reasons),
					"members": members,
					"last_audit": audit_name,
				}
			).insert(ignore_permissions=True)

	for key, row in existing.items():
		if row.status == "Open" and key not in seen:
			frappe.db.set_value(GROUP, row.name, {"status": "Resolved", "resolved_on": now})
	return frappe.db.count(GROUP, {"status": "Open"})


# --------------------------------------------------------------- entry points
def run_audit() -> str:
	"""Audit every active Lead. Returns the AIS Lead Audit name."""
	policy = get_active_policy()
	audit = frappe.get_doc(
		{"doctype": AUDIT, "status": "Running", "started_on": now_datetime(), "run_by": frappe.session.user, "policy_version": policy.version}
	).insert(ignore_permissions=True)
	try:
		leads = load_leads()
		names = [lead.name for lead in leads]
		contacts = load_contact_details(names)
		activity = last_activity(names)
		per_lead = {lead.name: check_lead(lead, contacts[lead.name], activity.get(lead.name), policy) for lead in leads}
		open_findings = _sync_findings(audit.name, per_lead, set(names))
		open_groups = _sync_groups(audit.name, leads, contacts, policy)
		audit.db_set(
			{
				"status": "Completed",
				"finished_on": now_datetime(),
				"leads_checked": len(leads),
				"open_findings": open_findings,
				"open_duplicate_groups": open_groups,
			}
		)
	except Exception:
		error = frappe.get_traceback()
		frappe.db.rollback()
		# The rollback removed the Running record; keep a Failed one instead.
		frappe.get_doc(
			{
				"doctype": AUDIT,
				"status": "Failed",
				"started_on": audit.started_on,
				"finished_on": now_datetime(),
				"run_by": audit.run_by,
				"policy_version": policy.version,
				"error": error[-1000:],
			}
		).insert(ignore_permissions=True)
		frappe.db.commit()  # nosemgrep
		raise
	return audit.name


def scheduled_audit():
	"""Daily job. Skips quietly when no follow-up policy is published yet."""
	try:
		get_active_policy()
	except frappe.ValidationError:
		return
	run_audit()


@frappe.whitelist()
def start_audit() -> str:
	require_manager()
	return run_audit()


@frappe.whitelist()
def apply_finding(name: str, value: str | None = None) -> str:
	"""Apply a finding's suggestion to its Lead, or acknowledge one with no suggestion."""
	require_manager()
	finding = frappe.get_doc(FINDING, name)
	if finding.status != "Open":
		frappe.throw(_("Finding {0} is already {1}").format(name, finding.status))
	if value is not None:
		finding.suggested_value = value
	if finding.suggested_field:
		if finding.suggested_field not in APPLICABLE_FIELDS:
			frappe.throw(_("Findings cannot change {0}").format(finding.suggested_field))
		if not finding.suggested_value:
			frappe.throw(_("Enter a value to apply"))
		lead = frappe.get_doc("Lead", finding.lead)
		value = cint(finding.suggested_value) if finding.suggested_field == "disabled" else finding.suggested_value
		lead.set(finding.suggested_field, value)
		lead.save()  # checks the user's write permission on the Lead
		lead.add_comment("Info", _("Updated {0} from data-quality finding {1}").format(finding.suggested_field, name))
		status = "Applied"
	else:
		status = "Acknowledged"
	finding.db_set(
		{"status": status, "suggested_value": finding.suggested_value, "resolved_by": frappe.session.user, "resolved_on": now_datetime()}
	)
	return status


@frappe.whitelist()
def dismiss_finding(name: str) -> str:
	require_manager()
	finding = frappe.get_doc(FINDING, name)
	if finding.status != "Open":
		frappe.throw(_("Finding {0} is already {1}").format(name, finding.status))
	finding.db_set({"status": "Dismissed", "resolved_by": frappe.session.user, "resolved_on": now_datetime()})
	return "Dismissed"


@frappe.whitelist()
def apply_findings(names: str | list) -> dict:
	"""Apply several findings; report each result instead of stopping at the first error."""
	require_manager()
	names = json.loads(names) if isinstance(names, str) else names
	results = {}
	for name in names:
		try:
			frappe.db.savepoint("ais_apply")
			results[name] = apply_finding(name)
		except Exception as e:
			frappe.db.rollback(save_point="ais_apply")
			results[name] = f"Error: {e}"
	return results


@frappe.whitelist()
def merge_group(name: str, keep_lead: str | None = None) -> str:
	"""Merge every other Lead of a duplicate group into the kept Lead (ERPNext merge)."""
	require_manager()
	group = frappe.get_doc(GROUP, name)
	if group.status != "Open":
		frappe.throw(_("Duplicate group {0} is already {1}").format(name, group.status))
	members = [row.lead for row in group.members]
	keep = keep_lead or group.keep_lead
	if keep not in members:
		frappe.throw(_("The Lead to keep must be one of the group's members"))
	for lead in members:
		if not frappe.db.exists("Lead", lead):
			frappe.throw(_("Lead {0} no longer exists. Run the audit again.").format(lead))
		for ptype in ("write", "delete"):
			if not frappe.has_permission("Lead", ptype, doc=lead):
				frappe.throw(_("You need {0} permission on Lead {1} to merge").format(ptype, lead), frappe.PermissionError)

	log = []
	for lead in members:
		if lead != keep:
			frappe.rename_doc("Lead", lead, keep, merge=True, show_alert=False)
			log.append(_("Merged {0} into {1}").format(lead, keep))
	group.db_set(
		{
			"status": "Merged",
			"keep_lead": keep,
			"merge_log": "\n".join(log),
			"resolved_by": frappe.session.user,
			"resolved_on": now_datetime(),
		}
	)
	return keep


@frappe.whitelist()
def dismiss_group(name: str) -> str:
	require_manager()
	group = frappe.get_doc(GROUP, name)
	if group.status != "Open":
		frappe.throw(_("Duplicate group {0} is already {1}").format(name, group.status))
	group.db_set({"status": "Dismissed", "resolved_by": frappe.session.user, "resolved_on": now_datetime()})
	return "Dismissed"
