"""Acceptance: least-privilege roles."""

import frappe
from frappe.tests.utils import FrappeTestCase

from mxt_ai_sales.tests.utils import as_user, ensure_users, make, publish, transition


class TestRoles(FrappeTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		ensure_users()

	def pain(self, title):
		return make(
			{
				"doctype": "AIS Pain Point",
				"title": title,
				"statement": "Statement",
				"detection_signals": [{"signal": "Signal", "source_hint": "Website"}],
			}
		)

	def test_sales_user_cannot_create(self):
		with as_user("sales"), self.assertRaises(frappe.PermissionError):
			frappe.get_doc({"doctype": "AIS Pain Point", "title": "Test Sales Pain", "statement": "x"}).insert()

	def test_sales_user_cannot_edit_or_publish(self):
		draft = self.pain("Test Sales Draft")
		published = publish(self.pain("Test Sales Published"))
		with as_user("sales"):
			self.assertFalse(frappe.has_permission("AIS Pain Point", "read", doc=draft.name))
			self.assertTrue(frappe.has_permission("AIS Pain Point", "read", doc=published.name))
			self.assertFalse(frappe.has_permission("AIS Pain Point", "write", doc=published.name))
			with self.assertRaises(frappe.PermissionError):
				frappe.get_doc("AIS Pain Point", draft.name).check_permission("read")

		with as_user("sales"):
			doc = frappe.get_doc("AIS Pain Point", published.name)
			doc.statement = "Edited by sales"
			with self.assertRaises(frappe.PermissionError):
				doc.save()

		review = self.pain("Test Sales Review")
		transition(review, "Submit for Review", "admin")
		for action in ("Approve", "Reject"):
			with self.assertRaises((frappe.PermissionError, frappe.ValidationError)):
				transition(review, action, "sales")
		for action in ("Revise", "Retire"):
			with self.assertRaises((frappe.PermissionError, frappe.ValidationError)):
				transition(published, action, "sales")

	def test_sales_user_sees_only_published(self):
		draft = self.pain("Test Hidden Draft")
		published = publish(self.pain("Test Visible Published"))
		with as_user("sales"):
			names = frappe.get_list("AIS Pain Point", pluck="name", limit_page_length=0)
		self.assertIn(published.name, names)
		self.assertNotIn(draft.name, names)
		with as_user("auditor"):
			names = frappe.get_list("AIS Pain Point", pluck="name", limit_page_length=0)
		self.assertIn(draft.name, names)

	def test_sales_user_has_no_lead_source_access(self):
		with as_user("sales"):
			self.assertFalse(frappe.has_permission("AIS Lead Source", "read"))

	def test_auditor_is_read_only(self):
		draft = self.pain("Test Auditor Draft")
		with as_user("auditor"):
			doc = frappe.get_doc("AIS Pain Point", draft.name)
			doc.statement = "Auditor edit"
			with self.assertRaises(frappe.PermissionError):
				doc.save()
		with self.assertRaises((frappe.PermissionError, frappe.ValidationError)):
			transition(draft, "Submit for Review", "auditor")

	def test_campaign_manager_cannot_approve_or_retire(self):
		draft = self.pain("Test Manager Approve")
		transition(draft, "Submit for Review", "manager")
		with self.assertRaises(frappe.ValidationError):
			transition(draft, "Approve", "manager")
		published = publish(self.pain("Test Manager Retire"))
		with self.assertRaises(frappe.ValidationError):
			transition(published, "Retire", "manager")

	def test_reviewer_cannot_create_or_edit_content(self):
		with as_user("reviewer"), self.assertRaises(frappe.PermissionError):
			frappe.get_doc({"doctype": "AIS Pain Point", "title": "Test Reviewer Pain", "statement": "x"}).insert()
		draft = self.pain("Test Reviewer Edit")
		with as_user("reviewer"):
			doc = frappe.get_doc("AIS Pain Point", draft.name)
			doc.statement = "Reviewer edit"
			with self.assertRaises(frappe.PermissionError):
				doc.save()

	def test_only_reviewers_approve_claims(self):
		product = make(
			{
				"doctype": "AIS Product",
				"product_name": "Test Claim Product",
				"product_type": "Service",
				"description": "Finance close service",
				"capabilities": [{"capability": "Month-end close"}],
				"claims": [{"claim": "Cuts month-end close time"}],
			},
			key="manager",
		)
		with as_user("manager"):
			doc = frappe.get_doc("AIS Product", product.name)
			doc.claims[0].is_approved = 1
			with self.assertRaises(frappe.PermissionError):
				doc.save()
		with as_user("manager"), self.assertRaises(frappe.PermissionError):
			frappe.get_doc(
				{
					"doctype": "AIS Product",
					"product_name": "Test Pre-approved Product",
					"product_type": "Service",
					"claims": [{"claim": "Self approved", "is_approved": 1}],
				}
			).insert()

		transition(product, "Submit for Review", "manager")
		with as_user("reviewer"):
			doc = frappe.get_doc("AIS Product", product.name)
			doc.claims[0].is_approved = 1
			doc.save()
			self.assertEqual(doc.claims[0].approved_by, "ais-reviewer@example.com")
		transition(product, "Reject", "reviewer")

		# Changing an approved claim's text withdraws the approval.
		with as_user("manager"):
			doc = frappe.get_doc("AIS Product", product.name)
			doc.claims[0].claim = "Cuts month-end close time by half"
			doc.claims[0].is_approved = 0
			doc.save()
			self.assertFalse(doc.claims[0].approved_by)

	def test_credential_hidden_from_campaign_manager(self):
		source = make(
			{
				"doctype": "AIS Lead Source",
				"source_name": "Test Hidden Credential",
				"access_method": "Manual Entry",
				"permitted_use": "Sales team entry",
				"credential": "top-secret",
			}
		)
		with as_user("manager"):
			doc = frappe.get_doc("AIS Lead Source", source.name)
			self.assertFalse(doc.has_permlevel_access_to("credential"))
			doc.apply_fieldlevel_read_permissions()
			self.assertFalse(doc.get("credential"))
