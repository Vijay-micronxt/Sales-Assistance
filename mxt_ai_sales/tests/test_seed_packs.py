"""Seed packs load cleanly, are idempotent and never publish or approve."""

import frappe
from frappe.tests.utils import FrappeTestCase

from mxt_ai_sales.ai_sales.doctype.ais_communication_policy.ais_communication_policy import get_effective_policy
from mxt_ai_sales.seed import available_packs, get_packs, load_pack, load_starter_pack, read_pack
from mxt_ai_sales.tests.utils import as_user, ensure_users, publish


class TestSeedPacks(FrappeTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		ensure_users()

	def test_packs_present(self):
		self.assertEqual(set(available_packs()), {"baseline", "tiles_sanitaryware", "healthcare_b2b", "retail_stores"})

	def test_load_twice_changes_nothing(self):
		for name in ("tiles_sanitaryware", "healthcare_b2b", "retail_stores"):
			first = load_pack(name)
			self.assertIn(name, first["packs"])
			second = load_pack(name)
			self.assertEqual(second["created"], [], name)
			self.assertEqual(second["updated"], [], name)
			self.assertTrue(second["unchanged"], name)

	def test_seeded_records_are_drafts_with_unapproved_claims(self):
		load_pack("tiles_sanitaryware")
		load_pack("healthcare_b2b")
		for doctype in ("AIS Industry Profile", "AIS Product", "AIS Scoring Model", "AIS Communication Policy"):
			for row in frappe.get_all(doctype, fields=["name", "ais_status", "published_version"]):
				self.assertEqual(row.ais_status, "Draft", row.name)
				self.assertFalse(row.published_version, row.name)
		self.assertFalse(frappe.db.exists("AIS Product Claim", {"is_approved": 1}))

	def test_seeded_policies_tighten_baseline(self):
		load_pack("tiles_sanitaryware")
		load_pack("healthcare_b2b")
		load_pack("retail_stores")
		for name in ("Tiles and Sanitaryware Outreach", "Healthcare Business Outreach", "Retail Store Outreach"):
			eff = get_effective_policy(name)
			self.assertIn("Identify MicroNXT Solutions as the sender.", eff["disclosures"])
		self.assertNotIn("WhatsApp", get_effective_policy("Healthcare Business Outreach")["channels"])

	def test_published_records_are_not_overwritten(self):
		load_pack("baseline")
		frappe.db.savepoint("seed_publish")
		try:
			publish(frappe.get_doc("AIS Communication Policy", "Baseline Outreach Policy"))
			result = load_pack("baseline")
			self.assertIn("AIS Communication Policy: Baseline Outreach Policy (Published)", result["skipped"])
		finally:
			frappe.db.rollback(save_point="seed_publish")

	def test_healthcare_pack_holds_no_patient_attributes(self):
		pack = read_pack("healthcare_b2b")
		blocked = ("patient", "diagnos", "medical_record", "health_record", "prescription")
		for record in pack["records"]:
			for row in record["data"].get("attributes", []):
				key = row["attribute_key"]
				self.assertFalse(any(b in key for b in blocked), key)

	def test_packs_never_approve_claims(self):
		for name in available_packs():
			for record in read_pack(name)["records"]:
				for claim in record["data"].get("claims", []):
					self.assertFalse(claim.get("is_approved"), claim)

	def test_starter_packs_page(self):
		for key in ("manager", "reviewer", "sales", "auditor"):
			with as_user(key):
				with self.assertRaises(frappe.PermissionError):
					get_packs()
				with self.assertRaises(frappe.PermissionError):
					load_starter_pack("baseline")

		with as_user("admin"):
			packs = {p["name"]: p for p in get_packs()}
			self.assertEqual(set(packs), set(available_packs()))
			self.assertTrue(all(p["title"] for p in packs.values()))
			states = {r["label"]: r["state"] for r in packs["tiles_sanitaryware"]["records"]}
			self.assertIn("Tiles and Sanitaryware Outreach", states)

			first = load_starter_pack("tiles_sanitaryware")
			self.assertEqual(first["packs"], ["baseline", "tiles_sanitaryware"])
			again = load_starter_pack("tiles_sanitaryware")
			self.assertEqual((again["created"], again["updated"]), ([], []))

			after = {r["label"]: r["state"] for r in next(p for p in get_packs() if p["name"] == "tiles_sanitaryware")["records"]}
			self.assertNotIn("New", after.values())
		self.assertFalse(frappe.db.exists("AIS Product Claim", {"is_approved": 1}))
