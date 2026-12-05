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
