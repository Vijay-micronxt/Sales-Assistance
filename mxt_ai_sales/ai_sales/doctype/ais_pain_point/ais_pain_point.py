# Copyright (c) 2026, MicroNXT Solutions

import frappe
from frappe import _

from mxt_ai_sales.ai_sales.config_document import AISConfigDocument


class AISPainPoint(AISConfigDocument):
	def publish_requirements(self):
		if not self.detection_signals:
			return [_("At least one detection signal, so research can recognise this pain point")]
		return []

	def validate_config(self):
		self.title = (self.title or "").strip()
		seen = set()
		for row in self.detection_signals:
			key = (row.signal or "").strip().casefold()
			if key in seen:
				frappe.throw(_("Signal {0} is listed twice").format(frappe.bold(row.signal)))
			seen.add(key)
