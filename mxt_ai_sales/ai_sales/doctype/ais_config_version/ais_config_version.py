# Copyright (c) 2026, MicroNXT Solutions

import json

import frappe
from frappe import _
from frappe.model.document import Document

from mxt_ai_sales.engine.snapshot import content_hash


class AISConfigVersion(Document):
	"""Immutable snapshot of a published configuration record.

	Versions are created only by mxt_ai_sales.versioning.publish. Their status
	moves (Published > Superseded / Retired) through a direct column update; the
	document itself can never be saved again or deleted.
	"""

	def insert(self, *args, **kwargs):
		# Checked before Frappe's own link validation, so imports and API calls
		# get a clear refusal.
		if not self.flags.ais_versioning:
			frappe.throw(_("Versions are created by publishing a record"), frappe.PermissionError)
		return super().insert(*args, **kwargs)

	def validate(self):
		if not self.is_new():
			frappe.throw(_("Configuration versions are immutable"), frappe.PermissionError)
		if not self.flags.ais_versioning:
			frappe.throw(_("Versions are created by publishing a record"), frappe.PermissionError)
		if content_hash(json.loads(self.snapshot_json)) != self.content_hash:
			frappe.throw(_("Snapshot does not match its hash"))

	def on_trash(self):
		if not frappe.flags.in_uninstall:
			frappe.throw(_("Configuration versions cannot be deleted"), frappe.PermissionError)

	def verify(self) -> bool:
		"""True if the stored snapshot still matches its hash."""
		return content_hash(json.loads(self.snapshot_json)) == self.content_hash

	def snapshot(self) -> dict:
		return json.loads(self.snapshot_json)
