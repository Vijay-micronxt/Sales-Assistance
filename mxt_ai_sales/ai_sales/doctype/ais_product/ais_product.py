# Copyright (c) 2026, MicroNXT Solutions

import frappe
from frappe import _
from frappe.utils import cint, now_datetime

from mxt_ai_sales.ai_sales.config_document import AISConfigDocument


class AISProduct(AISConfigDocument):
	# Claim approval belongs to reviewers, not to whoever edits the product.
	review_fields = {"claims": ("is_approved", "approved_by", "approved_on")}

	def publish_requirements(self):
		missing = []
		if not (self.description or "").strip():
			missing.append(_("A description"))
		if not self.capabilities:
			missing.append(_("At least one capability"))
		return missing

	def reviewer_changes(self, before):
		previous = {row.name: row for row in (before.claims if before else [])}
		changes = []
		for row in self.claims:
			old = previous.get(row.name)
			was_approved = bool(old and cint(old.is_approved))
			text_changed = bool(old and (old.claim or "").strip() != (row.claim or "").strip())
			if cint(row.is_approved) and (not was_approved or text_changed):
				changes.append(_("Approve claim: {0}").format(frappe.bold(row.claim)))
		return changes

	def validate_config(self):
		previous = {row.name: row for row in (self.get_doc_before_save() or frappe._dict(claims=[])).claims}
		seen = set()
		for row in self.claims:
			key = (row.claim or "").strip().casefold()
			if key in seen:
				frappe.throw(_("Claim {0} is listed twice").format(frappe.bold(row.claim)))
			seen.add(key)
			old = previous.get(row.name)
			if cint(row.is_approved):
				changed = not old or not cint(old.is_approved) or (old.claim or "").strip() != (row.claim or "").strip()
				if changed:
					row.approved_by = frappe.session.user
					row.approved_on = now_datetime()
			else:
				row.approved_by = None
				row.approved_on = None

		for row in self.proof_assets:
			if not (row.url or row.attachment):
				frappe.throw(_("Proof asset {0} needs a URL or an attachment").format(frappe.bold(row.title)))

	def approved_claims(self) -> list[str]:
		return [row.claim for row in self.claims if cint(row.is_approved)]
