"""Seed packs load cleanly, are idempotent and never publish or approve."""

import frappe
from frappe.tests.utils import FrappeTestCase

from mxt_ai_sales.ai_sales.doctype.ais_communication_policy.ais_communication_policy import get_effective_policy
from mxt_ai_sales.seed import available_packs, get_packs, load_pack, load_starter_pack, read_pack
from mxt_ai_sales.tests.utils import as_user, ensure_users, publish

# Industry packs built on MicroNXT's real offerings.
PRODUCTION_PACKS = (
	"apparel_retail",
	"tiles_sanitaryware",
	"distribution_wholesale",
	"public_venues",
	"parking_mobility",
	"education_campuses",
	"hospitality_cafeteria",
	"construction_projects",
)


class TestSeedPacks(FrappeTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		ensure_users()

	def test_packs_present(self):
		self.assertEqual(set(available_packs()), {"baseline", "healthcare_b2b", "micronxt_offerings", *PRODUCTION_PACKS})

	def test_load_twice_changes_nothing(self):
		for name in ("healthcare_b2b", "micronxt_offerings", *PRODUCTION_PACKS):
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
		load_pack("apparel_retail")
		for name in ("Tiles and Sanitaryware Outreach", "Healthcare Business Outreach", "Apparel Retail Outreach"):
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

	def test_production_packs_use_real_offerings(self):
		# Production packs map pains to MicroNXT's own products, not "Sample:" placeholders.
		offered = {r["data"]["product_name"] for r in read_pack("micronxt_offerings")["records"]}
		self.assertTrue(offered)
		self.assertFalse(any(name.startswith("Sample") for name in offered))
		for name in PRODUCTION_PACKS:
			pack = read_pack(name)
			self.assertIn("micronxt_offerings", pack["requires"], name)
			mapped = {
				row["product"]
				for record in pack["records"]
				if record["doctype"] == "AIS Solution Mapping"
				for row in record["data"]["products"]
			}
			self.assertTrue(mapped, name)
			self.assertLessEqual(mapped, offered, name)
			result = load_pack(name)
			self.assertIn("micronxt_offerings", result["packs"], name)

	def test_production_packs_publish_in_order(self):
		for name in PRODUCTION_PACKS:
			with self.subTest(pack=name):
				self.assert_publishes_in_order(name)

	def test_education_pack_holds_no_personal_data(self):
		# Counts about the institution only; never a student's or parent's details.
		blocked = ("name", "phone", "email", "address", "aadhaar", "dob", "birth", "roll", "mark", "grade_of")
		for record in read_pack("education_campuses")["records"]:
			for row in record["data"].get("attributes", []):
				key = row["attribute_key"]
				self.assertFalse(any(b in key for b in blocked), key)
		policy = next(r["data"] for r in read_pack("education_campuses")["records"] if r["doctype"] == "AIS Communication Policy")
		self.assertIn("never to parents or students", policy["disclosures"])

	def assert_publishes_in_order(self, pack_name):
		# The order the README gives: pain points, policy, industry, categories, then the rest.
		load_pack(pack_name)
		pack = read_pack(pack_name)
		frappe.db.savepoint("apparel_publish")
		try:
			baseline = frappe.get_doc("AIS Communication Policy", "Baseline Outreach Policy")
			if baseline.ais_status == "Draft":
				publish(baseline)  # already published on a live site
			order = ["AIS Pain Point", "AIS Communication Policy", "AIS Industry Profile", "AIS Business Category",
				"AIS Scoring Model", "AIS Product", "AIS Solution Mapping"]
			offerings = [r for r in read_pack("micronxt_offerings")["records"]]
			for doctype in order:
				records = [r for r in pack["records"] + offerings if r["doctype"] == doctype]
				for record in records:
					filters = {f: record["data"].get(f) for f in record["match"] if record["data"].get(f)}
					if doctype == "AIS Solution Mapping":
						filters = {"industry": record["data"]["industry"], "pain_point": record["data"]["pain_point"],
							"business_category": record["data"]["business_category"] or ["is", "not set"]}
					name = frappe.db.get_value(doctype, filters, "name")
					doc = frappe.get_doc(doctype, name)
					if doc.ais_status == "Draft":
						publish(doc)
					self.assertEqual(frappe.db.get_value(doctype, name, "ais_status"), "Published", name)
		finally:
			frappe.db.rollback(save_point="apparel_publish")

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
			self.assertEqual(first["packs"], ["baseline", "micronxt_offerings", "tiles_sanitaryware"])
			again = load_starter_pack("tiles_sanitaryware")
			self.assertEqual((again["created"], again["updated"]), ([], []))

			after = {r["label"]: r["state"] for r in next(p for p in get_packs() if p["name"] == "tiles_sanitaryware")["records"]}
			self.assertNotIn("New", after.values())
		self.assertFalse(frappe.db.exists("AIS Product Claim", {"is_approved": 1}))
