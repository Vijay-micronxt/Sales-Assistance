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
		if not 5 <= (self.businesses_per_run or 0) <= 50:
			frappe.throw(_("Businesses per search must be between 5 and 50."))
		if not 1 <= (self.discovery_searches or 0) <= 10:
			frappe.throw(_("Web searches per discovery search must be between 1 and 10."))
		if (self.discovery_runs_per_day or 0) < 1:
			frappe.throw(_("Discovery searches per day must be at least 1."))
