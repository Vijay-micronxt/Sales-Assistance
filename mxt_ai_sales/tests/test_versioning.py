"""Acceptance: published configuration is immutable and versioned."""

import frappe
from frappe.tests.utils import FrappeTestCase

from mxt_ai_sales.tests.utils import as_user, ensure_users, make, publish, transition


class TestVersioning(FrappeTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		ensure_users()

	def new_pain(self, title):
		return make(
			{
				"doctype": "AIS Pain Point",
				"title": title,
				"statement": "Original statement",
				"detection_signals": [{"signal": "Signal A"}],
			}
		)

	def test_editing_published_record_keeps_old_snapshot(self):
		pain = publish(self.new_pain("Test Versioned Pain"))
		v1 = frappe.get_doc("AIS Config Version", pain.published_version)
		v1_json, v1_hash = v1.snapshot_json, v1.content_hash
		self.assertEqual(v1.version_no, 1)
		self.assertEqual(v1.status, "Published")
		self.assertEqual(v1.snapshot()["content"]["statement"], "Original statement")

		transition(pain, "Revise", "manager")
		with as_user("manager"):
			pain = frappe.get_doc("AIS Pain Point", pain.name)
			pain.statement = "Changed statement"
			pain.append("detection_signals", {"signal": "Signal B"})
			pain.save()
		pain = publish(pain, submitter="manager")

		v1.reload()
		self.assertEqual(v1.snapshot_json, v1_json)
		self.assertEqual(v1.content_hash, v1_hash)
		self.assertTrue(v1.verify())
		self.assertEqual(v1.status, "Superseded")

		v2 = frappe.get_doc("AIS Config Version", pain.published_version)
		self.assertEqual(v2.version_no, 2)
		self.assertEqual(v2.status, "Published")
		self.assertEqual(v2.snapshot()["content"]["statement"], "Changed statement")
		self.assertNotEqual(v2.content_hash, v1_hash)

	def test_published_record_cannot_be_edited_in_place(self):
		pain = publish(self.new_pain("Test Locked Pain"))
		with as_user("admin"), self.assertRaises(frappe.ValidationError):
			doc = frappe.get_doc("AIS Pain Point", pain.name)
			doc.statement = "Sneaky edit"
			doc.save()

	def test_record_in_review_cannot_be_edited(self):
		pain = self.new_pain("Test Review Pain")
		transition(pain, "Submit for Review", "manager")
		with as_user("manager"), self.assertRaises(frappe.ValidationError):
			doc = frappe.get_doc("AIS Pain Point", pain.name)
			doc.statement = "Edit during review"
			doc.save()

	def test_version_cannot_be_saved_or_deleted(self):
		pain = publish(self.new_pain("Test Immutable Version"))
		version = frappe.get_doc("AIS Config Version", pain.published_version)
		version.snapshot_json = "{}"
		with self.assertRaises(frappe.PermissionError):
			version.save(ignore_permissions=True)
		with self.assertRaises(frappe.PermissionError):
			frappe.delete_doc("AIS Config Version", version.name, ignore_permissions=True)

	def test_version_cannot_be_created_directly(self):
		with self.assertRaises(frappe.PermissionError):
			frappe.get_doc(
				{
					"doctype": "AIS Config Version",
					"source_doctype": "AIS Pain Point",
					"source_name": "x",
					"snapshot_json": "{}",
					"content_hash": "x",
				}
			).insert(ignore_permissions=True)

	def test_published_record_cannot_be_deleted(self):
		pain = publish(self.new_pain("Test Undeletable Pain"))
		with self.assertRaises(frappe.ValidationError):
			frappe.delete_doc("AIS Pain Point", pain.name, ignore_permissions=True)

	def test_retire(self):
		pain = publish(self.new_pain("Test Retired Pain"))
		transition(pain, "Retire", "admin")
		self.assertEqual(frappe.db.get_value("AIS Config Version", pain.published_version, "status"), "Retired")
		pain.reload()
		self.assertEqual(pain.ais_status, "Retired")

	def test_new_record_always_starts_as_draft(self):
		pain = make(
			{
				"doctype": "AIS Pain Point",
				"title": "Test Forced Draft",
				"statement": "x",
				"ais_status": "Published",
			}
		)
		self.assertEqual(pain.ais_status, "Draft")
		self.assertFalse(pain.published_version)

	def test_creator_cannot_approve_own_record(self):
		pain = self.new_pain("Test Self Approval")
		transition(pain, "Submit for Review", "admin")
		with self.assertRaises(frappe.ValidationError):
			transition(pain, "Approve", "admin")
		transition(pain, "Approve", "admin2")

	def test_lead_source_credential_not_in_snapshot(self):
		source = make(
			{
				"doctype": "AIS Lead Source",
				"source_name": "Test API Source",
				"access_method": "API",
				"base_url": "https://api.example.com",
				"permitted_use": "Company names and public contact details only",
				"credential_user": "svc-user",
				"credential": "very-secret-value",
				"storable_fields": [{"fieldname": "company_name"}],
			}
		)
		source = publish(source)
		version = frappe.get_doc("AIS Config Version", source.published_version)
		self.assertNotIn("very-secret-value", version.snapshot_json)
		self.assertNotIn("credential", version.snapshot()["content"])
		self.assertNotIn("svc-user", version.snapshot_json)
		# The stored field is masked; the secret lives only in the encrypted store.
		self.assertNotEqual(frappe.db.get_value("AIS Lead Source", source.name, "credential"), "very-secret-value")
		self.assertEqual(source.get_password("credential"), "very-secret-value")
