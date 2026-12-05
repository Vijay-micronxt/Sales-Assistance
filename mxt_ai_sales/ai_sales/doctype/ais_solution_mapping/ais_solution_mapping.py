# Copyright (c) 2026, MicroNXT Solutions

import frappe
from frappe import _

from mxt_ai_sales.ai_sales.config_document import AISConfigDocument
from mxt_ai_sales.ai_sales.doctype.ais_industry_profile.ais_industry_profile import get_lineage


class AISSolutionMapping(AISConfigDocument):
	def validate_config(self):
		if self.business_category:
			category_industry = frappe.db.get_value("AIS Business Category", self.business_category, "industry")
			if category_industry not in get_lineage(self.industry):
				frappe.throw(
					_("Business category {0} belongs to {1}, not to {2}").format(
						frappe.bold(self.business_category), category_industry, frappe.bold(self.industry)
					)
				)
		if not self.products:
			frappe.throw(_("Map at least one product"))
		products = [row.product for row in self.products]
		if len(products) != len(set(products)):
			frappe.throw(_("A product is listed twice"))
		if not any(row.role == "Primary" for row in self.products):
			frappe.throw(_("Mark at least one product as Primary"))
