"""AIS AI Settings shows model names instead of ids."""

import frappe

from mxt_ai_sales.engine.research import MODELS


OLD_LABELS = {
	"Claude Opus 5.5 (most accurate)": "claude-opus-5-5",
	"Claude Sonnet 5.5 (about half the cost)": "claude-sonnet-5-5",
}


def execute():
	value = frappe.db.get_single_value("AIS AI Settings", "model")
	model = OLD_LABELS.get(value) or (value if value in MODELS else None)
	if model:
		frappe.db.set_single_value("AIS AI Settings", "model", MODELS[model])
