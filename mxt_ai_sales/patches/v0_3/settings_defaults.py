"""Store AIS AI Settings defaults that were never saved, so the page shows them (not 0)."""

import frappe

SETTINGS = "AIS AI Settings"


def execute():
	stored = {row[0] for row in frappe.db.sql("select field from `tabSingles` where doctype=%s", SETTINGS)}
	for df in frappe.get_meta(SETTINGS).fields:
		if df.default not in (None, "") and df.fieldname not in stored:
			frappe.db.set_single_value(SETTINGS, df.fieldname, df.default)
