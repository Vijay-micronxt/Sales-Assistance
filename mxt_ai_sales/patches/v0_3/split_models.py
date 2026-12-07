"""Research is split: a low-cost model researches, a strong model judges, a retry runs once."""

import frappe

from mxt_ai_sales.engine.research import DEFAULT_JUDGE, DEFAULT_MODEL, DEFAULT_RETRY, MODELS

SETTINGS = "AIS AI Settings"


def execute():
	# Before any research has run, move the research step to the low-cost model.
	if not frappe.db.count("AIS Lead Research"):
		frappe.db.set_single_value(SETTINGS, "model", MODELS[DEFAULT_MODEL])
		frappe.db.set_single_value(SETTINGS, "max_searches_per_lead", 3)
	if not frappe.db.get_single_value(SETTINGS, "judge_model"):
		frappe.db.set_single_value(SETTINGS, "judge_model", MODELS[DEFAULT_JUDGE])
	if not frappe.db.get_single_value(SETTINGS, "retry_model"):
		frappe.db.set_single_value(SETTINGS, "retry_model", MODELS[DEFAULT_RETRY])
