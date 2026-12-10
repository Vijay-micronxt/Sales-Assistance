"""Configuration health finds drift across published records, and only shows it to the right roles."""

import frappe
from frappe.tests.utils import FrappeTestCase

from mxt_ai_sales.guide import get_guide
from mxt_ai_sales.health import check_configuration, get_health
from mxt_ai_sales.tests.utils import as_user, ensure_users, make, publish, publish_pack, transition

PACK = "apparel_retail"


def findings(check: str | None = None, name: str | None = None) -> list[dict]:
	rows = check_configuration()["findings"]
	return [r for r in rows if (check is None or r["check"] == check) and (name is None or r["name"] == name)]


class TestHealth(FrappeTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		ensure_users()

	def setUp(self):
		frappe.db.savepoint("health")
		self.published = publish_pack(PACK)
		self.mappings = [n for d, n in self.published if d == "AIS Solution Mapping"]

	def tearDown(self):
		frappe.db.rollback(save_point="health")

	def mapping_offering(self, product: str) -> str:
		return next(
			m for m in self.mappings
			if frappe.db.exists("AIS Mapped Product", {"parent": m, "parenttype": "AIS Solution Mapping", "product": product})
		)

	def test_who_can_see_it(self):
		for key in ("admin", "manager", "reviewer", "auditor"):
			with as_user(key):
				self.assertIn("findings", get_health())
				self.assertTrue(get_guide()["can_check_health"])
		with as_user("sales"):
			with self.assertRaises(frappe.PermissionError):
				get_health()
			self.assertFalse(get_guide()["can_check_health"])

	def test_freshly_published_pack_has_no_errors(self):
		mine = {name for _, name in self.published}
		errors = [r for r in findings() if r["severity"] == "Error" and r["name"] in mine]
		self.assertEqual(errors, [])
		# Its claims load unapproved, which is worth a warning but not an error.
		self.assertTrue(findings("product_no_approved_claims", "StoreNXT POS"))

	def test_retired_product_breaks_its_mappings(self):
		mapping = self.mapping_offering("StoreNXT POS")
		transition(frappe.get_doc("AIS Product", "StoreNXT POS"), "Retire", "admin")
		rows = findings("mapping_product", mapping)
		self.assertTrue(rows)
		self.assertEqual(rows[0]["severity"], "Error")
		self.assertEqual(rows[0]["route"], f"Form/AIS Solution Mapping/{mapping}")

	def test_placeholder_product_is_flagged(self):
		# A placeholder product, published, then swapped into a mapping behind its back.
		placeholder = "Sample: Test Placeholder"
		publish(
			make(
				{
					"doctype": "AIS Product",
					"product_name": placeholder,
					"product_type": "Service",
					"description": "Placeholder",
					"capabilities": [{"capability": "Nothing yet"}],
				}
			)
		)
		mapping = self.mapping_offering("StoreNXT POS")
		row = frappe.db.get_value("AIS Mapped Product", {"parent": mapping, "product": "StoreNXT POS"}, "name")
		frappe.db.set_value("AIS Mapped Product", row, "product", placeholder)
		rows = findings("mapping_placeholder_product", mapping)
		self.assertTrue(rows)
		self.assertEqual(rows[0]["severity"], "Warning")

	def test_attribute_removed_under_scoring_model(self):
		industry = next(n for d, n in self.published if d == "AIS Industry Profile")
		model = next(n for d, n in self.published if d == "AIS Scoring Model")
		key = frappe.db.get_value("AIS Scoring Rule", {"parent": model}, "attribute_key")
		frappe.db.delete("AIS Attribute Definition", {"parent": industry, "attribute_key": key})
		rows = findings("scoring_attribute", model)
		self.assertTrue(rows)
		self.assertIn(key, rows[0]["message"])

	def test_industry_without_scoring_model(self):
		industry = next(n for d, n in self.published if d == "AIS Industry Profile")
		model = next(n for d, n in self.published if d == "AIS Scoring Model")
		self.assertFalse(findings("industry_no_scoring", industry))
		transition(frappe.get_doc("AIS Scoring Model", model), "Retire", "admin")
		self.assertTrue(findings("industry_no_scoring", industry))

	def test_results_are_sorted_and_counted(self):
		result = check_configuration()
		order = {"Error": 0, "Warning": 1, "Info": 2}
		severities = [order[r["severity"]] for r in result["findings"]]
		self.assertEqual(severities, sorted(severities))
		self.assertEqual(sum(result["counts"].values()), len(result["findings"]))
		self.assertGreaterEqual(result["published"]["industries"], 1)
