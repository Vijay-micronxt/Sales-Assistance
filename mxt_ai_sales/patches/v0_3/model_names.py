"""AIS AI Settings shows model names instead of ids."""

import frappe

from mxt_ai_sales.engine.research import MODELS


def execute():
	value = frappe.db.get_single_value("AIS AI Settings", "model")
	if value in MODELS:
		frappe.db.set_single_value("AIS AI Settings", "model", MODELS[value])
