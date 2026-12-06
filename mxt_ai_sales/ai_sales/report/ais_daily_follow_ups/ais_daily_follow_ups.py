# Copyright (c) 2026, MicroNXT Solutions

import frappe
from frappe import _
from frappe.utils import today

from mxt_ai_sales.ai_sales.config_document import has_any_role
from mxt_ai_sales.constants import ALL_CAMPAIGNS_ROLES


def execute(filters=None):
	filters = frappe._dict(filters or {})
	user = filters.get("user") or frappe.session.user
	if user != frappe.session.user and not has_any_role(ALL_CAMPAIGNS_ROLES):
		frappe.throw(_("You can only see your own list"), frappe.PermissionError)
	conditions = {"user": user, "for_date": filters.get("for_date") or today()}
	if filters.get("status"):
		conditions["status"] = filters.status
	rows = frappe.get_all(
		"AIS Follow-up Item",
		filters=conditions,
		fields=["name", "priority", "status", "reason", "reference_doctype", "reference_name", "reference_title", "campaign"],
		order_by="priority desc, creation asc",
	)
	columns = [
		{"fieldname": "priority", "label": _("Priority"), "fieldtype": "Int", "width": 80},
		{"fieldname": "reference_title", "label": _("Record"), "fieldtype": "Data", "width": 220},
		{"fieldname": "reason", "label": _("Why"), "fieldtype": "Data", "width": 380},
		{"fieldname": "reference_doctype", "label": _("Type"), "fieldtype": "Link", "options": "DocType", "width": 110},
		{"fieldname": "reference_name", "label": _("Open"), "fieldtype": "Dynamic Link", "options": "reference_doctype", "width": 170},
		{"fieldname": "campaign", "label": _("Campaign"), "fieldtype": "Link", "options": "AIS Campaign", "width": 150},
		{"fieldname": "status", "label": _("Status"), "fieldtype": "Data", "width": 90},
		{"fieldname": "name", "label": _("Item"), "fieldtype": "Link", "options": "AIS Follow-up Item", "width": 110},
	]
	return columns, rows
