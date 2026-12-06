# Copyright (c) 2026, MicroNXT Solutions

import frappe
from frappe import _
from frappe.model.document import Document


class AISLeadFinding(Document):
	def validate(self):
		before = self.get_doc_before_save()
		if before and before.status != "Open" and before.suggested_value != self.suggested_value:
			frappe.throw(_("A resolved finding cannot change"))
