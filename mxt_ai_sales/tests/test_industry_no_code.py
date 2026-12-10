"""Acceptance: an administrator adds a new industry from records alone."""

import frappe
from frappe.tests.utils import FrappeTestCase

from mxt_ai_sales.ai_sales.doctype.ais_industry_profile.ais_industry_profile import get_attribute_definitions
from mxt_ai_sales.tests.utils import as_user, ensure_users, make, publish, transition


class TestNewIndustryWithoutCode(FrappeTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		ensure_users()

	def test_manufacturing_end_to_end(self):
		# Everything below is what an AIS Administrator does in Desk.
		pain = make(
			{
				"doctype": "AIS Pain Point",
				"title": "Test Unplanned machine downtime",
				"statement": "Breakdowns stop production and nobody sees them coming.",
				"detection_signals": [{"signal": "Hiring maintenance technicians", "source_hint": "Website"}],
			}
		)
		industry = make(
			{
				"doctype": "AIS Industry Profile",
				"industry_name": "Test Manufacturing",
				"description": "Discrete manufacturers",
				"agent_guidance": "Talk about uptime and order-to-dispatch time.",
				"attributes": [
					{"attribute_key": "plant_count", "label": "Plants", "data_type": "Int"},
					{"attribute_key": "uses_erp", "label": "Uses an ERP", "data_type": "Check"},
					{
						"attribute_key": "production_type",
						"label": "Production type",
						"data_type": "Select",
						"options": "Make to Order\nMake to Stock",
					},
				],
				"pain_points": [{"pain_point": pain.name, "relevance": "High"}],
				"buyer_personas": [{"persona_title": "Plant Head", "authority": "Decision Maker"}],
			}
		)
		category = make(
			{
				"doctype": "AIS Business Category",
				"category_name": "Test Job Shop",
				"industry": industry.name,
				"attributes": [{"attribute_key": "production_type", "expected_value": "Make to Order"}],
				"size_bands": [{"band_label": "Small", "min_employees": 10, "max_employees": 50}],
			}
		)
		product = make(
			{
				"doctype": "AIS Product",
				"product_name": "Test Maintenance Module",
				"product_type": "Software",
				"description": "Maintenance planning module",
				"capabilities": [{"capability": "Preventive maintenance schedules"}],
				"claims": [{"claim": "Schedules preventive maintenance"}],
			}
		)
		model = make(
			{
				"doctype": "AIS Scoring Model",
				"model_name": "Test Manufacturing Fit",
				"industry": industry.name,
				"qualify_threshold": 50,
				"nurture_threshold": 20,
				"scoring_rules": [
					{"attribute_key": "plant_count", "operator": "gte", "value": "2", "weight": 40},
					{"attribute_key": "uses_erp", "operator": "eq", "value": "0", "weight": 30},
					{"attribute_key": "production_type", "operator": "eq", "value": "Make to Order", "weight": 30},
				],
				"qualification_criteria": [{"question": "Do you track downtime today?", "mandatory": 1}],
			}
		)
		self.assertEqual(model.max_score, 100)

		for doc in (pain, industry, category, product, model):
			publish(doc)

		mapping = make(
			{
				"doctype": "AIS Solution Mapping",
				"industry": industry.name,
				"business_category": category.name,
				"pain_point": pain.name,
				"pitch_angle": "Fewer surprises on the shop floor",
				"products": [{"product": product.name, "role": "Primary"}],
			}
		)
		publish(mapping)

		for doc in (pain, industry, category, product, model, mapping):
			doc.reload()
			self.assertEqual(doc.ais_status, "Published")
			self.assertTrue(doc.published_version)

		snapshot = frappe.get_doc("AIS Config Version", mapping.published_version).snapshot()
		self.assertEqual(
			{r["doctype"] for r in snapshot["references"]},
			{"AIS Industry Profile", "AIS Business Category", "AIS Pain Point", "AIS Product"},
		)

		self.assertEqual(set(get_attribute_definitions(industry.name)), {"plant_count", "uses_erp", "production_type"})
		result = model.score({"plant_count": 3, "production_type": "Make to Order"})
		self.assertEqual(result["score"], 70)
		self.assertEqual(result["band"], "Qualified")
		self.assertEqual(result["missing"], ["uses_erp"])

	def test_sub_industry_inherits_attributes(self):
		parent = make(
			{
				"doctype": "AIS Industry Profile",
				"industry_name": "Test Parent Industry",
				"attributes": [{"attribute_key": "branch_count", "label": "Branches", "data_type": "Int"}],
			}
		)
		child = make(
			{
				"doctype": "AIS Industry Profile",
				"industry_name": "Test Child Industry",
				"parent_industry": parent.name,
				"attributes": [{"attribute_key": "fleet_size", "label": "Fleet", "data_type": "Int"}],
			}
		)
		self.assertEqual(set(get_attribute_definitions(child.name)), {"branch_count", "fleet_size"})

		with as_user("admin"), self.assertRaises(frappe.ValidationError):
			child.append("attributes", {"attribute_key": "branch_count", "label": "Again", "data_type": "Int"})
			child.save()

		with as_user("admin"), self.assertRaises(frappe.ValidationError):
			parent.reload()
			parent.parent_industry = child.name
			parent.save()

	def test_publish_requires_published_references(self):
		pain = make(
			{
				"doctype": "AIS Pain Point",
				"title": "Test Draft Pain",
				"statement": "Not yet published",
				"detection_signals": [{"signal": "Signal", "source_hint": "Website"}],
			}
		)
		industry = make(
			{
				"doctype": "AIS Industry Profile",
				"industry_name": "Test Industry With Draft Pain",
				"attributes": [{"attribute_key": "branch_count", "label": "Branches", "data_type": "Int"}],
				"pain_points": [{"pain_point": pain.name}],
			}
		)
		transition(industry, "Submit for Review", "admin")
		with self.assertRaises(frappe.ValidationError):
			transition(industry, "Approve", "reviewer")
		industry.reload()
		self.assertEqual(industry.ais_status, "In Review")
		self.assertFalse(industry.published_version)

	def test_attribute_rules_are_checked_against_industry(self):
		industry = make({"doctype": "AIS Industry Profile", "industry_name": "Test Bare Industry"})
		with self.assertRaises(frappe.ValidationError):
			make(
				{
					"doctype": "AIS Scoring Model",
					"model_name": "Test Bad Key Model",
					"industry": industry.name,
					"qualify_threshold": 1,
					"nurture_threshold": 0,
					"scoring_rules": [{"attribute_key": "unknown_key", "operator": "exists", "weight": 5}],
				}
			)
		with self.assertRaises(frappe.ValidationError):
			make(
				{
					"doctype": "AIS Scoring Model",
					"model_name": "Test Bad Operator Model",
					"qualify_threshold": 1,
					"nurture_threshold": 0,
					"scoring_rules": [{"attribute_key": "x", "operator": "regex", "value": ".*", "weight": 5}],
				}
			)
