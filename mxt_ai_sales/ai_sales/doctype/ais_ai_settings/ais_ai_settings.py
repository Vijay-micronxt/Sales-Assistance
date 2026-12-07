# Copyright (c) 2026, MicroNXT Solutions

import frappe
from frappe import _
from frappe.model.document import Document


class AISAISettings(Document):
	def validate(self):
		if (self.daily_lead_limit or 0) < 1:
			frappe.throw(_("Leads per day must be at least 1."))
		if not 1 <= (self.max_searches_per_lead or 0) <= 10:
			frappe.throw(_("Web searches per Lead must be between 1 and 10."))
