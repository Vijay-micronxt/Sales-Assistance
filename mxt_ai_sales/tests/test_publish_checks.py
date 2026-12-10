"""Records must be complete before they go to review or publish."""

import frappe
from frappe.tests.utils import FrappeTestCase

from mxt_ai_sales.tests.utils import ensure_users, fixture_pain_point, make, publish, transition


class TestPublishChecks(FrappeTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		ensure_users()

	def assert_blocked(self, doc, *phrases):
		with self.assertRaises(frappe.ValidationError) as ctx:
			transition(doc, "Submit for Review", "admin")
		for phrase in phrases:
			self.assertIn(phrase, str(ctx.exception))
		doc.reload()
		self.assertEqual(doc.ais_status, "Draft")

	def test_pain_point_needs_a_signal(self):
		doc = make({"doctype": "AIS Pain Point", "title": "Test Silent Pain", "statement": "x"})
		self.assert_blocked(doc, "detection signal")
		doc.reload()
		doc.append("detection_signals", {"signal": "Hiring billing staff", "source_hint": "Website"})
		doc.save()
		publish(doc)
		self.assertEqual(frappe.db.get_value(doc.doctype, doc.name, "ais_status"), "Published")

	def test_product_needs_description_and_capability(self):
		doc = make({"doctype": "AIS Product", "product_name": "Test Empty Product", "product_type": "Service"})
		self.assert_blocked(doc, "description", "capability")

	def test_industry_needs_attributes_and_pain_points(self):
		doc = make({"doctype": "AIS Industry Profile", "industry_name": "Test Empty Industry"})
		self.assert_blocked(doc, "attribute", "pain point")

	def test_sub_industry_inherits_what_it_needs(self):
		parent = make(
			{
				"doctype": "AIS Industry Profile",
				"industry_name": "Test Complete Parent",
				"attributes": [{"attribute_key": "branch_count", "label": "Branches", "data_type": "Int"}],
				"pain_points": [{"pain_point": fixture_pain_point()}],
			}
		)
		publish(parent)
		child = make({"doctype": "AIS Industry Profile", "industry_name": "Test Bare Child", "parent_industry": parent.name})
		publish(child)
		self.assertEqual(frappe.db.get_value(child.doctype, child.name, "ais_status"), "Published")

	def test_scoring_model_needs_a_rule(self):
		doc = make(
			{
				"doctype": "AIS Scoring Model",
				"model_name": "Test Ruleless Model",
				"qualify_threshold": 0,
				"nurture_threshold": 0,
			}
		)
		self.assert_blocked(doc, "scoring rule")
