"""Leads per day and searches per Lead were saved as 0 on some sites; 0 means "use the default"."""

import frappe

SETTINGS = "AIS AI Settings"


def execute():
	for field, default in (("daily_lead_limit", 50), ("max_searches_per_lead", 3)):
		if not frappe.db.get_single_value(SETTINGS, field):
			frappe.db.set_single_value(SETTINGS, field, default)
