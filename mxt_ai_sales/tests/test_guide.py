"""The AI Sales Guide page: open to every AI Sales role, shows setup progress only as counts."""

import frappe
from frappe.tests.utils import FrappeTestCase

from mxt_ai_sales import guide
from mxt_ai_sales.tests.utils import as_user, ensure_users


class TestGuide(FrappeTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		ensure_users()

	def test_every_role_can_read_it(self):
		for key in ("admin", "manager", "reviewer", "sales", "auditor"):
			with as_user(key):
				data = guide.get_guide()
			self.assertTrue(data["roles"], key)
			keys = [s["key"] for s in data["steps"]]
			self.assertEqual(keys[0], "packs")
			self.assertIn("discovery", keys)
			for step in data["steps"]:
				self.assertIsInstance(step["done"], bool)
				self.assertTrue(step["route"])

	def test_people_without_a_role_cannot(self):
		email = "ais-guide-norole@example.com"
		if not frappe.db.exists("User", email):
			frappe.get_doc({"doctype": "User", "email": email, "first_name": "No Role", "send_welcome_email": 0}).insert(
				ignore_permissions=True
			)
		frappe.set_user(email)
		try:
			with self.assertRaises(frappe.PermissionError):
				guide.get_guide()
		finally:
			frappe.set_user("Administrator")

	def test_page_is_open_to_all_ais_roles(self):
		roles = {r.role for r in frappe.get_doc("Page", "ais-guide").roles}
		self.assertEqual(roles, {"AIS Administrator", "AIS Campaign Manager", "AIS Reviewer", "AIS Sales User", "AIS Auditor"})
