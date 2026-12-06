"""Lead Review page: one row per Lead, safe bulk actions."""

import frappe
from frappe.tests.utils import FrappeTestCase

from mxt_ai_sales import hygiene, lead_review
from mxt_ai_sales.tests.phase2_fixtures import follow_up_policy, lead, setup_users
from mxt_ai_sales.tests.utils import as_user, user


def row_for(data, lead_name):
	return next((r for r in data["rows"] if r["lead"] == lead_name), None)


class TestLeadReview(FrappeTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		setup_users()
		follow_up_policy()

	def test_one_row_per_lead(self):
		messy = lead(lead_name="Rev Messy Person", lead_owner="Administrator")  # no owner, contact, company
		lead(lead_name="Rev Clean Person", company_name="Rev Clean Co", email_id="clean@rev-clean.example", lead_owner=user("sales"))
		hygiene.run_audit()
		with as_user("manager"):
			data = lead_review.get_lead_review()
		rows = [r for r in data["rows"] if r["lead"] == messy.name]
		self.assertEqual(len(rows), 1)
		types = [p["type"] for p in rows[0]["problems"]]
		self.assertEqual(types[:3], ["Unassigned Owner", "Missing Contact", "Missing Company"])
		self.assertEqual(rows[0]["suggested_owner"], user("manager"))
		self.assertGreaterEqual(data["totals"]["Unassigned Owner"], 1)

		with as_user("manager"):
			only_spam = lead_review.get_lead_review(problem="Possible Test or Spam")
			self.assertIsNone(row_for(only_spam, messy.name))
			self.assertTrue(row_for(lead_review.get_lead_review(search="rev messy"), messy.name))

	def test_apply_never_disables(self):
		spam = lead(lead_name="qwertyuiop asdf", company_name="Rev Spam Co", mobile_no="9999999999", lead_owner="Administrator")
		hygiene.run_audit()
		with as_user("manager"):
			lead_review.apply_suggestions([spam.name])
		values = frappe.db.get_value("Lead", spam.name, ["lead_owner", "disabled"], as_dict=True)
		self.assertEqual(values.lead_owner, user("manager"))
		self.assertEqual(values.disabled, 0)

	def test_assign_and_ignore(self):
		a = lead(lead_name="Rev Assign One", company_name="Rev Assign Co", lead_owner="Administrator")
		b = lead(lead_name="Rev Ignore One", company_name="Rev Ignore Co", lead_owner="Administrator")
		hygiene.run_audit()
		for key in ("sales", "auditor"):
			with as_user(key), self.assertRaises(frappe.PermissionError):
				lead_review.assign_owner([a.name], user("sales"))
		with as_user("manager"):
			lead_review.assign_owner([a.name], user("sales"))
			self.assertGreater(lead_review.dismiss_lead(b.name), 0)
		self.assertEqual(frappe.db.get_value("Lead", a.name, "lead_owner"), user("sales"))
		hygiene.run_audit()
		with as_user("manager"):
			data = lead_review.get_lead_review()
		self.assertIsNone(row_for(data, b.name))
		self.assertNotIn("Unassigned Owner", [p["type"] for p in (row_for(data, a.name) or {"problems": []})["problems"]])

	def test_sales_user_cannot_read(self):
		with as_user("sales"), self.assertRaises(frappe.PermissionError):
			lead_review.get_lead_review()
