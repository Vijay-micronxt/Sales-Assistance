"""Install, migrate and uninstall steps. Every step is idempotent."""

import json

import frappe

from mxt_ai_sales.constants import (
	CONFIG_DOCTYPES,
	DRAFT,
	IN_REVIEW,
	PUBLISHED,
	RETIRED,
	ROLE_ADMIN,
	ROLE_MANAGER,
	ROLE_REVIEWER,
	ROLES,
	STATUS_FIELD,
)

WORKFLOW_SUFFIX = " Approval"
CREATED_MASTERS_KEY = "mxt_ai_sales_created_masters"

STATE_STYLES = {DRAFT: "", IN_REVIEW: "Warning", PUBLISHED: "Success", RETIRED: "Inverse"}

# (state, roles whose form is editable in that state). Published and Retired
# records are read-only for everyone; only the site superuser sees an
# editable form, and the controller still refuses content changes.
STATES = (
	(DRAFT, (ROLE_MANAGER, ROLE_ADMIN)),
	(IN_REVIEW, (ROLE_REVIEWER, ROLE_ADMIN)),
	(PUBLISHED, ("Administrator",)),
	(RETIRED, ("Administrator",)),
)

# (from, action, to, roles, allow_self_approval)
TRANSITIONS = (
	(DRAFT, "Submit for Review", IN_REVIEW, (ROLE_MANAGER, ROLE_ADMIN), 1),
	(IN_REVIEW, "Approve", PUBLISHED, (ROLE_REVIEWER, ROLE_ADMIN), 0),
	(IN_REVIEW, "Reject", DRAFT, (ROLE_REVIEWER, ROLE_ADMIN), 1),
	(PUBLISHED, "Revise", DRAFT, (ROLE_MANAGER, ROLE_ADMIN), 1),
	(PUBLISHED, "Retire", RETIRED, (ROLE_ADMIN,), 1),
)
ACTIONS = tuple(dict.fromkeys(t[1] for t in TRANSITIONS))


def workflow_name(doctype: str) -> str:
	return doctype + WORKFLOW_SUFFIX


def after_install():
	setup()


def after_migrate():
	setup()


def setup():
	from mxt_ai_sales.patches.v0_3.settings_defaults import execute as store_settings_defaults

	make_roles()
	store_settings_defaults()
	make_workflow_masters()
	for doctype in CONFIG_DOCTYPES:
		make_workflow(doctype)


def make_roles():
	for role in ROLES:
		if not frappe.db.exists("Role", role):
			frappe.get_doc({"doctype": "Role", "role_name": role, "desk_access": 1}).insert(ignore_permissions=True)


def _created_masters() -> list[list[str]]:
	return json.loads(frappe.db.get_default(CREATED_MASTERS_KEY) or "[]")


def _remember_master(doctype: str, name: str):
	created = _created_masters()
	if [doctype, name] not in created:
		created.append([doctype, name])
		frappe.db.set_default(CREATED_MASTERS_KEY, json.dumps(created))


def make_workflow_masters():
	"""Workflow states and actions are shared masters; create only missing ones."""
	for state, style in STATE_STYLES.items():
		if not frappe.db.exists("Workflow State", state):
			frappe.get_doc({"doctype": "Workflow State", "workflow_state_name": state, "style": style}).insert(
				ignore_permissions=True
			)
			_remember_master("Workflow State", state)
	for action in ACTIONS:
		if not frappe.db.exists("Workflow Action Master", action):
			frappe.get_doc({"doctype": "Workflow Action Master", "workflow_action_name": action}).insert(
				ignore_permissions=True
			)
			_remember_master("Workflow Action Master", action)


def make_workflow(doctype: str):
	"""Create the approval workflow once; later edits made in Desk are kept."""
	name = workflow_name(doctype)
	if frappe.db.exists("Workflow", name):
		return
	transitions = []
	for state, action, next_state, roles, self_approval in TRANSITIONS:
		for role in roles:
			transitions.append(
				{
					"state": state,
					"action": action,
					"next_state": next_state,
					"allowed": role,
					"allow_self_approval": self_approval,
				}
			)
	frappe.get_doc(
		{
			"doctype": "Workflow",
			"workflow_name": name,
			"document_type": doctype,
			"workflow_state_field": STATUS_FIELD,
			"is_active": 1,
			"override_status": 0,  # show the status badge on forms and lists
			"send_email_alert": 0,
			"states": [
				{"state": state, "doc_status": "0", "allow_edit": role}
				for state, roles in STATES
				for role in roles
			],
			"transitions": transitions,
		}
	).insert(ignore_permissions=True)


def before_uninstall():
	"""Remove what the app created outside its own DocTypes."""
	frappe.flags.in_uninstall = True
	for doctype in CONFIG_DOCTYPES:
		if frappe.db.exists("Workflow", workflow_name(doctype)):
			frappe.delete_doc("Workflow", workflow_name(doctype), ignore_permissions=True, force=True)
		actions = frappe.get_all("Workflow Action", filters={"reference_doctype": doctype}, pluck="name")
		if actions:
			frappe.db.delete("Workflow Action Permitted Role", {"parent": ["in", actions]})
			frappe.db.delete("Workflow Action", {"name": ["in", actions]})

	# ToDos, comments and other rows that point at the app's records.
	app_doctypes = frappe.get_all("DocType", filters={"module": "AI Sales"}, pluck="name")
	frappe.db.delete("ToDo", {"reference_type": ["in", app_doctypes]})
	# Settings values and stored passwords (the fallback API key).
	frappe.db.delete("Singles", {"doctype": ["in", app_doctypes]})
	frappe.db.delete("__Auth", {"doctype": ["in", app_doctypes]})
	for table in ("Comment", "Version", "Communication Link", "File"):
		field = {"Comment": "reference_doctype", "Version": "ref_doctype", "Communication Link": "link_doctype", "File": "attached_to_doctype"}[table]
		frappe.db.delete(table, {field: ["in", app_doctypes]})

	# Shared masters: delete only those this app created and nothing else uses.
	for doctype, name in _created_masters():
		if doctype == "Workflow Action Master":
			in_use = frappe.db.exists("Workflow Transition", {"action": name})
		elif doctype == "Lead Source":
			in_use = frappe.db.exists("Lead", {"source": name})
		else:
			in_use = frappe.db.exists("Workflow Document State", {"state": name}) or frappe.db.exists(
				"Workflow Transition", {"next_state": name}
			)
		if not in_use:
			frappe.delete_doc_if_exists(doctype, name)
	frappe.db.set_default(CREATED_MASTERS_KEY, None)


def after_uninstall():
	"""Roles go last: the app's DocTypes reference them until they are removed."""
	for role in ROLES:
		frappe.db.delete("Has Role", {"role": role})
		frappe.db.delete("Workflow Action Permitted Role", {"role": role})
		frappe.db.delete("Custom DocPerm", {"role": role})
		frappe.delete_doc_if_exists("Role", role)
	# Frappe does not commit after after_uninstall hooks.
	frappe.db.commit()  # nosemgrep
