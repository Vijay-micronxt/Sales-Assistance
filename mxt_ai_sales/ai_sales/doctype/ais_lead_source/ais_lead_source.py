# Copyright (c) 2026, MicroNXT Solutions

import frappe
from frappe import _
from frappe.utils import cint

from mxt_ai_sales.ai_sales.config_document import AISConfigDocument, validate_key


class AISLeadSource(AISConfigDocument):
	def validate_config(self):
		if cint(self.refresh_period_days) < 1:
			frappe.throw(_("Refresh period must be at least one day"))
		if self.access_method == "API" and not self.base_url:
			frappe.throw(_("An API source needs a base URL"))
		seen = set()
		for row in self.storable_fields:
			row.fieldname = validate_key(row.fieldname, _("Storable field"))
			if row.fieldname in seen:
				frappe.throw(_("Storable field {0} is listed twice").format(frappe.bold(row.fieldname)))
			seen.add(row.fieldname)
