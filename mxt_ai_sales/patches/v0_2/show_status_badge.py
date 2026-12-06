"""Show the Draft / In Review / Published badge on configuration forms and lists.

Workflows made by earlier versions had "Don't Override Status" on, which hides it.
"""

import frappe

from mxt_ai_sales.constants import CONFIG_DOCTYPES
from mxt_ai_sales.install import workflow_name


def execute():
	for doctype in CONFIG_DOCTYPES:
		name = workflow_name(doctype)
		if frappe.db.exists("Workflow", name):
			frappe.db.set_value("Workflow", name, "override_status", 0)
	frappe.clear_cache()
