"""Lead Discovery on a site: records, permissions and the shared AI budget."""

import frappe
from frappe.tests.utils import FrappeTestCase

from mxt_ai_sales import research
from mxt_ai_sales.seed import load_pack
from mxt_ai_sales.tests.phase2_fixtures import setup_users
from mxt_ai_sales.tests.utils import as_user

SEARCH = "AIS Discovery Search"
BUSINESS = "AIS Discovered Business"


def industry() -> str:
	load_pack("retail_stores")
	return frappe.db.get_value("AIS Industry Profile", {"industry_name": "Independent Retail Stores"}, "name")


def make_search(**fields) -> "frappe.Document":
	data = {"doctype": SEARCH, "industry": industry(), "country": "India", "cities": "Bhubaneswar", "max_results": 10}
	data.update(fields)
	return frappe.get_doc(data).insert(ignore_permissions=True)


class TestDiscoveryRecords(FrappeTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		setup_users()

	def test_records_and_names(self):
		search = make_search()
		self.assertTrue(search.name.startswith("AIS-DSC-"))
		self.assertEqual(search.status, "Queued")
		business = frappe.get_doc(
			{"doctype": BUSINESS, "search": search.name, "business_name": "Test Store", "city": "Bhubaneswar"}
		).insert(ignore_permissions=True)
		self.assertTrue(business.name.startswith("AIS-DSB-"))
		self.assertEqual(business.status, "New")

	def test_permissions(self):
		for key in ("manager", "admin", "auditor"):
			with as_user(key):
				self.assertTrue(frappe.has_permission(SEARCH, "read"), key)
				self.assertTrue(frappe.has_permission(BUSINESS, "read"), key)
				# Records are written only through the app's own calls.
				self.assertFalse(frappe.has_permission(BUSINESS, "write"), key)
				self.assertFalse(frappe.has_permission(SEARCH, "create"), key)
		for key in ("sales", "reviewer"):
			with as_user(key):
				self.assertFalse(frappe.has_permission(SEARCH, "read"), key)
				self.assertFalse(frappe.has_permission(BUSINESS, "read"), key)

	def test_discovery_spends_from_the_same_budget(self):
		before = research.spent_this_month()
		make_search(cost_usd=0.1234)
		self.assertAlmostEqual(research.spent_this_month(), before + 0.1234, places=4)
