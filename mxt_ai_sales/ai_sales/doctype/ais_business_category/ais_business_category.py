# Copyright (c) 2026, MicroNXT Solutions

import frappe
from frappe import _
from frappe.utils import flt

from mxt_ai_sales.ai_sales.config_document import AISConfigDocument, validate_key
from mxt_ai_sales.ai_sales.doctype.ais_industry_profile.ais_industry_profile import get_attribute_definitions


def check_value_type(definition, value, context):
	"""Check a configured value against an attribute definition."""
	if value in (None, ""):
		return
	if definition.data_type in ("Int", "Float", "Check"):
		try:
			float(str(value).replace(",", ""))
		except ValueError:
			frappe.throw(_("{0}: {1} expects a number").format(context, frappe.bold(definition.attribute_key)))
	elif definition.data_type == "Select":
		options = [o.strip() for o in (definition.options or "").splitlines() if o.strip()]
		for part in [p.strip() for p in str(value).split(",")]:
			if part and part not in options:
				frappe.throw(
					_("{0}: {1} must be one of {2}").format(
						context, frappe.bold(definition.attribute_key), ", ".join(options)
					)
				)


class AISBusinessCategory(AISConfigDocument):
	def validate_config(self):
		self.category_name = (self.category_name or "").strip()
		definitions = get_attribute_definitions(self.industry)
		seen = set()
		for row in self.attributes:
			row.attribute_key = validate_key(row.attribute_key, _("Attribute key"))
			if row.attribute_key not in definitions:
				frappe.throw(
					_("Row {0}: {1} is not an attribute of industry {2}").format(
						row.idx, frappe.bold(row.attribute_key), frappe.bold(self.industry)
					)
				)
			if row.attribute_key in seen:
				frappe.throw(_("Attribute {0} is listed twice").format(frappe.bold(row.attribute_key)))
			seen.add(row.attribute_key)
			check_value_type(definitions[row.attribute_key], row.expected_value, _("Row {0}").format(row.idx))

		for band in self.size_bands:
			for low, high, label in (
				("min_employees", "max_employees", _("employees")),
				("min_annual_revenue", "max_annual_revenue", _("revenue")),
			):
				if flt(band.get(high)) and flt(band.get(low)) > flt(band.get(high)):
					frappe.throw(_("Size band {0}: minimum {1} is above maximum").format(band.band_label, label))

		pains = [r.pain_point for r in self.pain_points]
		if len(pains) != len(set(pains)):
			frappe.throw(_("A pain point is listed twice"))
