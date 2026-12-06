# Copyright (c) 2026, MicroNXT Solutions

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import getdate, now_datetime, today

from mxt_ai_sales.ai_sales.config_document import has_any_role
from mxt_ai_sales.constants import MANAGER_ROLES

# What a person may change on their own item; the rest is set by the generator.
EDITABLE = {"status", "snoozed_until", "resolved_on"}


class AISFollowupItem(Document):
	def validate(self):
		before = self.get_doc_before_save()
		if before is None:
			return
		changed = {
			df.fieldname
			for df in self.meta.fields
			if df.fieldname and before.get(df.fieldname) != self.get(df.fieldname)
		}
		if changed - EDITABLE:
			frappe.throw(_("Only the status of a follow-up item can change"))
		if before.user != frappe.session.user and not has_any_role(MANAGER_ROLES):
			frappe.throw(_("This item belongs to {0}").format(before.user), frappe.PermissionError)
		if self.status == "Snoozed":
			if not self.snoozed_until or getdate(self.snoozed_until) <= getdate(today()):
				frappe.throw(_("Snooze until a future date"))
		else:
			self.snoozed_until = None
		if self.status != "Open" and before.status != self.status:
			self.resolved_on = now_datetime()
		if self.status == "Open":
			self.resolved_on = None
