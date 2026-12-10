# Copyright (c) 2026, MicroNXT Solutions

import frappe
from frappe import _
from frappe.utils import flt

from mxt_ai_sales.ai_sales.config_document import AISConfigDocument, validate_key
from mxt_ai_sales.ai_sales.doctype.ais_industry_profile.ais_industry_profile import get_attribute_definitions
from mxt_ai_sales.engine.rules import NUMERIC_OPERATORS, RuleError, classify, evaluate, parse_rule


class AISScoringModel(AISConfigDocument):
	def publish_requirements(self):
		if not self.scoring_rules:
			return [_("At least one scoring rule")]
		return []

	def validate_config(self):
		if flt(self.nurture_threshold) > flt(self.qualify_threshold):
			frappe.throw(_("Nurture threshold cannot be above the qualify threshold"))

		definitions = get_attribute_definitions(self.industry) if self.industry else None
		for row in self.scoring_rules:
			row.attribute_key = validate_key(row.attribute_key, _("Attribute key"))
			try:
				parse_rule(row.as_dict())
			except RuleError as e:
				frappe.throw(_("Rule row {0}: {1}").format(row.idx, e))
			if definitions is not None:
				definition = definitions.get(row.attribute_key)
				if not definition:
					frappe.throw(
						_("Rule row {0}: {1} is not an attribute of industry {2}").format(
							row.idx, frappe.bold(row.attribute_key), frappe.bold(self.industry)
						)
					)
				if row.operator in NUMERIC_OPERATORS and definition.data_type not in ("Int", "Float", "Check"):
					frappe.throw(
						_("Rule row {0}: {1} needs a numeric attribute, {2} is {3}").format(
							row.idx, row.operator, row.attribute_key, definition.data_type
						)
					)

		self.max_score = sum(flt(r.weight) for r in self.scoring_rules if flt(r.weight) > 0)
		if self.scoring_rules and flt(self.qualify_threshold) > self.max_score:
			frappe.throw(
				_("Qualify threshold {0} can never be reached; the maximum score is {1}").format(
					self.qualify_threshold, self.max_score
				)
			)

	def score(self, attributes: dict) -> dict:
		"""Score a set of attributes with this model's rules."""
		result = evaluate([r.as_dict() for r in self.scoring_rules], attributes).as_dict()
		result["band"] = classify(result["score"], flt(self.qualify_threshold), flt(self.nurture_threshold))
		return result
