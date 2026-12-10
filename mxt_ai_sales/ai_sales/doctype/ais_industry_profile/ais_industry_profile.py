# Copyright (c) 2026, MicroNXT Solutions

import frappe
from frappe import _

from mxt_ai_sales.ai_sales.config_document import AISConfigDocument, validate_key

DOCTYPE = "AIS Industry Profile"


def get_lineage(industry: str) -> list[str]:
	"""The industry and its ancestors, nearest first. Raises on a cycle."""
	chain, current = [], industry
	while current:
		if current in chain:
			frappe.throw(_("Industry hierarchy has a loop at {0}").format(frappe.bold(current)))
		chain.append(current)
		current = frappe.db.get_value(DOCTYPE, current, "parent_industry")
	return chain


def get_attribute_definitions(industry: str) -> dict[str, dict]:
	"""All attribute definitions an industry has, including inherited ones."""
	defs: dict[str, dict] = {}
	for name in reversed(get_lineage(industry)):
		for row in frappe.get_all(
			"AIS Attribute Definition",
			filters={"parent": name, "parenttype": DOCTYPE, "parentfield": "attributes"},
			fields=["attribute_key", "label", "data_type", "options", "required"],
			order_by="idx asc",
		):
			defs[row.attribute_key] = row
	return defs


class AISIndustryProfile(AISConfigDocument):
	def publish_requirements(self):
		# A sub-industry inherits from its parent, so only a top-level industry needs its own.
		if self.parent_industry:
			return []
		missing = []
		if not self.attributes:
			missing.append(_("At least one attribute, so leads can be described and scored"))
		if not self.pain_points:
			missing.append(_("At least one pain point"))
		return missing

	def validate_config(self):
		self.industry_name = (self.industry_name or "").strip()
		self.validate_parent()
		self.validate_attributes()
		self.validate_unique_rows("pain_points", "pain_point", _("Pain point"))
		self.validate_unique_rows("buyer_personas", "persona_title", _("Buyer persona"))

	def validate_parent(self):
		if not self.parent_industry:
			return
		if self.parent_industry == self.name:
			frappe.throw(_("An industry cannot be its own parent"))
		if self.name in get_lineage(self.parent_industry):
			frappe.throw(_("{0} is already below this industry").format(frappe.bold(self.parent_industry)))

	def validate_attributes(self):
		inherited = get_attribute_definitions(self.parent_industry) if self.parent_industry else {}
		seen = set()
		for row in self.attributes:
			row.attribute_key = validate_key(row.attribute_key, _("Attribute key"))
			if row.attribute_key in seen:
				frappe.throw(_("Attribute key {0} is defined twice").format(frappe.bold(row.attribute_key)))
			if row.attribute_key in inherited:
				frappe.throw(
					_("Attribute key {0} is already defined by a parent industry").format(
						frappe.bold(row.attribute_key)
					)
				)
			seen.add(row.attribute_key)
			if row.data_type == "Select" and not (row.options or "").strip():
				frappe.throw(_("Attribute {0} is a Select and needs options").format(frappe.bold(row.attribute_key)))

	def validate_unique_rows(self, table, field, label):
		seen = set()
		for row in self.get(table):
			value = (row.get(field) or "").strip().casefold()
			if value in seen:
				frappe.throw(_("{0} {1} is listed twice").format(label, frappe.bold(row.get(field))))
			seen.add(value)
