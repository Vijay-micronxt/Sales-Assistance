"""Shared helpers for site tests."""

import frappe
from frappe.model.workflow import apply_workflow

from mxt_ai_sales.constants import ROLE_ADMIN, ROLE_AUDITOR, ROLE_MANAGER, ROLE_REVIEWER, ROLE_SALES

USERS = {
	"admin": ("ais-admin@example.com", ROLE_ADMIN),
	"admin2": ("ais-admin2@example.com", ROLE_ADMIN),
	"manager": ("ais-manager@example.com", ROLE_MANAGER),
	"reviewer": ("ais-reviewer@example.com", ROLE_REVIEWER),
	"sales": ("ais-sales@example.com", ROLE_SALES),
	"auditor": ("ais-auditor@example.com", ROLE_AUDITOR),
}


def ensure_users():
	for email, role in USERS.values():
		if frappe.db.exists("User", email):
			user = frappe.get_doc("User", email)
		else:
			user = frappe.get_doc(
				{
					"doctype": "User",
					"email": email,
					"first_name": email.split("@")[0],
					"send_welcome_email": 0,
					"user_type": "System User",
				}
			).insert(ignore_permissions=True)
		if role not in [r.role for r in user.roles]:
			user.add_roles(role)


def user(key: str) -> str:
	return USERS[key][0]


class as_user:
	"""Context manager: run a block as another user, then restore."""

	def __init__(self, key_or_email: str):
		self.email = USERS[key_or_email][0] if key_or_email in USERS else key_or_email

	def __enter__(self):
		self.previous = frappe.session.user
		frappe.set_user(self.email)
		return self

	def __exit__(self, *exc):
		frappe.set_user(self.previous)
		return False


def transition(doc, action: str, key: str):
	with as_user(key):
		return apply_workflow(frappe.get_doc(doc.doctype, doc.name), action)


def publish(doc, submitter: str = "admin", approver: str = "reviewer"):
	"""Run Draft > In Review > Published with two different people."""
	transition(doc, "Submit for Review", submitter)
	return transition(doc, "Approve", approver)


def make(data: dict, key: str = "admin"):
	with as_user(key):
		return frappe.get_doc(data).insert()


FIXTURE_PAIN = "Test Fixture Pain"


def fixture_pain_point() -> str:
	"""A published pain point for fixtures; a top-level industry needs one to publish."""
	name = frappe.db.get_value("AIS Pain Point", {"title": FIXTURE_PAIN}, "name")
	if not name:
		doc = make(
			{
				"doctype": "AIS Pain Point",
				"title": FIXTURE_PAIN,
				"statement": "Manual work slows the team down",
				"detection_signals": [{"signal": "Mentions spreadsheets", "source_hint": "Website"}],
			}
		)
		publish(doc)
		name = doc.name
	return name


PUBLISH_ORDER = (
	"AIS Pain Point",
	"AIS Communication Policy",
	"AIS Industry Profile",
	"AIS Business Category",
	"AIS Scoring Model",
	"AIS Product",
	"AIS Solution Mapping",
)


def find_pack_record(record: dict) -> str | None:
	"""The name of the record a seed-pack entry loaded."""
	data = record["data"]
	if record["doctype"] == "AIS Solution Mapping":
		filters = {"industry": data["industry"], "pain_point": data["pain_point"],
			"business_category": data["business_category"] or ["is", "not set"]}
	else:
		filters = {f: data.get(f) for f in record["match"] if data.get(f)}
	return frappe.db.get_value(record["doctype"], filters, "name")


def publish_pack(pack_name: str) -> list[tuple[str, str]]:
	"""Load a pack and publish it, and the offerings it uses, in the README's order.

	Returns (doctype, name) for every record published or already live.
	"""
	from mxt_ai_sales.seed import load_pack, read_pack

	load_pack(pack_name)
	baseline = frappe.get_doc("AIS Communication Policy", "Baseline Outreach Policy")
	if baseline.ais_status == "Draft":
		publish(baseline)  # already published on a live site
	records = read_pack(pack_name)["records"]
	if "micronxt_offerings" in read_pack(pack_name).get("requires", []):
		records = records + read_pack("micronxt_offerings")["records"]
	done = []
	for doctype in PUBLISH_ORDER:
		for record in [r for r in records if r["doctype"] == doctype]:
			name = find_pack_record(record)
			if (doctype, name) in done:
				continue
			doc = frappe.get_doc(doctype, name)
			if doc.ais_status == "Draft":
				publish(doc)
			done.append((doctype, name))
	return done
