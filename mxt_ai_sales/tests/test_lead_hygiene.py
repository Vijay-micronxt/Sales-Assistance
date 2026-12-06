"""Lead audit: findings, owner suggestions, duplicate groups and merges."""

import frappe
from frappe.tests.utils import FrappeTestCase
from frappe.utils import add_days, now_datetime

from mxt_ai_sales import hygiene
from mxt_ai_sales.tests.phase2_fixtures import follow_up_policy, lead, setup_users
from mxt_ai_sales.tests.utils import as_user, user


def findings(lead_name):
	return {
		f.finding_type: f
		for f in frappe.get_all(
			"AIS Lead Finding",
			filters={"lead": lead_name},
			fields=["name", "finding_type", "status", "suggested_field", "suggested_value"],
		)
	}


def group_of(lead_name):
	parents = frappe.get_all("AIS Duplicate Member", filters={"lead": lead_name}, pluck="parent")
	groups = frappe.get_all("AIS Duplicate Group", filters={"name": ["in", parents or [""]], "status": "Open"}, pluck="name")
	return groups[0] if groups else None


class TestLeadHygiene(FrappeTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		setup_users()
		follow_up_policy()

	def test_findings_and_owner_suggestion(self):
		# Created by a real person, owner left as Administrator.
		with as_user("sales"):
			mine = lead(lead_name="Hyg Person One", company_name="Hyg Orbit Freight", email_id="one@hyg-orbit.example", lead_owner="Administrator")
		# Created by Administrator: falls back to the policy's default owner.
		admin_made = lead(lead_name="Hyg Person Two", lead_owner="Administrator")
		spam = lead(lead_name="asdfghjkl qwerty", company_name="Test Test", mobile_no="9999999999", lead_owner=user("sales"))
		internal = lead(lead_name="Hyg Colleague", company_name="Hyg Inside Co", email_id="someone@micronxt.com", lead_owner=user("sales"))
		old = lead(lead_name="Hyg Old Lead", company_name="Hyg Dusty Traders", email_id="old@hyg-dusty.example", lead_owner=user("sales"))
		frappe.db.set_value("Lead", old.name, "creation", add_days(now_datetime(), -90), update_modified=False)

		audit = frappe.get_doc("AIS Lead Audit", hygiene.run_audit())
		self.assertEqual(audit.status, "Completed")
		self.assertGreaterEqual(audit.leads_checked, 5)

		f = findings(mine.name)
		self.assertEqual(f["Unassigned Owner"].suggested_value, user("sales"))
		self.assertNotIn("Missing Contact", f)

		f = findings(admin_made.name)
		self.assertEqual(f["Unassigned Owner"].suggested_value, user("manager"))
		self.assertIn("Missing Contact", f)
		self.assertIn("Missing Company", f)

		f = findings(spam.name)
		self.assertIn("Possible Test or Spam", f)
		self.assertEqual(f["Possible Test or Spam"].suggested_field, "disabled")

		self.assertIn("Internal Contact", findings(internal.name))
		self.assertIn("Stale", findings(old.name))

		# A second run updates instead of duplicating.
		hygiene.run_audit()
		self.assertEqual(frappe.db.count("AIS Lead Finding", {"lead": mine.name, "finding_type": "Unassigned Owner"}), 1)

	def test_apply_dismiss_and_resolve(self):
		with as_user("sales"):
			target = lead(lead_name="Hyg Apply Me", company_name="Hyg Apply Co", email_id="apply@hyg-apply.example", lead_owner="Administrator")
		spam = lead(lead_name="zzzzzz xxxxxx", company_name="Hyg Spam Co", mobile_no="1111111111", lead_owner=user("sales"))
		hygiene.run_audit()
		owner_finding = findings(target.name)["Unassigned Owner"].name
		spam_finding = findings(spam.name)["Possible Test or Spam"].name

		# Sales users and auditors cannot act on findings.
		for key in ("sales", "auditor"):
			with as_user(key), self.assertRaises(frappe.PermissionError):
				hygiene.apply_finding(owner_finding)

		with as_user("manager"):
			self.assertEqual(hygiene.apply_finding(owner_finding), "Applied")
			self.assertEqual(hygiene.dismiss_finding(spam_finding), "Dismissed")
			with self.assertRaises(frappe.ValidationError):
				hygiene.apply_finding(owner_finding)
		self.assertEqual(frappe.db.get_value("Lead", target.name, "lead_owner"), user("sales"))
		self.assertEqual(frappe.db.get_value("Lead", spam.name, "disabled"), 0)

		# Dismissed findings stay dismissed; fixed problems resolve themselves.
		hygiene.run_audit()
		self.assertEqual(frappe.db.get_value("AIS Lead Finding", spam_finding, "status"), "Dismissed")
		self.assertNotIn("Unassigned Owner", {k for k, v in findings(target.name).items() if v.status == "Open"})

	def test_apply_only_known_fields(self):
		bad = lead(lead_name="Hyg Field Guard", lead_owner=user("sales"))
		hygiene.run_audit()
		name = findings(bad.name)["Missing Contact"].name
		frappe.db.set_value("AIS Lead Finding", name, {"suggested_field": "status", "suggested_value": "Converted"})
		with as_user("manager"), self.assertRaises(frappe.ValidationError):
			hygiene.apply_finding(name)
		self.assertEqual(frappe.db.get_value("Lead", bad.name, "status"), "Lead")

	def test_duplicates_grouped_and_merged(self):
		a = lead(lead_name="Ravi Kumar", company_name="Hyg Sunrise Logistics Pvt Ltd", mobile_no="+91 98450 11122", lead_owner=user("sales"))
		b = lead(lead_name="Ravi K", company_name="Hyg Sunrise Logistics", mobile_no="9845011122", lead_owner=user("sales"), city="Pune")
		other = lead(lead_name="Unrelated Person", company_name="Hyg Moonset Packaging", mobile_no="9000012345", lead_owner=user("sales"))
		frappe.get_doc({"doctype": "ToDo", "description": "Call back", "reference_type": "Lead", "reference_name": b.name, "allocated_to": user("sales")}).insert(ignore_permissions=True)

		hygiene.run_audit()
		group = group_of(a.name)
		self.assertTrue(group)
		self.assertEqual(group, group_of(b.name))
		self.assertIsNone(group_of(other.name))

		with as_user("sales"), self.assertRaises(frappe.PermissionError):
			hygiene.merge_group(group)
		with as_user("manager"):
			with self.assertRaises(frappe.ValidationError):
				hygiene.merge_group(group, keep_lead=other.name)
			kept = hygiene.merge_group(group, keep_lead=a.name)
		self.assertEqual(kept, a.name)
		self.assertFalse(frappe.db.exists("Lead", b.name))
		self.assertTrue(frappe.db.exists("ToDo", {"reference_type": "Lead", "reference_name": a.name, "description": ["like", "%Call back%"]}))
		self.assertEqual(frappe.db.get_value("AIS Duplicate Group", group, "status"), "Merged")

		# The merged pair does not come back.
		hygiene.run_audit()
		self.assertIsNone(group_of(a.name))

	def test_not_duplicates_stays_dismissed(self):
		a = lead(lead_name="Hyg Twin A", company_name="Hyg Twin Traders", mobile_no="9811100001", lead_owner=user("sales"))
		b = lead(lead_name="Hyg Twin B", company_name="Hyg Twin Traders", mobile_no="9811100002", lead_owner=user("sales"))
		hygiene.run_audit()
		group = group_of(a.name)
		self.assertTrue(group)
		with as_user("manager"):
			hygiene.dismiss_group(group)
		hygiene.run_audit()
		self.assertIsNone(group_of(b.name))
		self.assertEqual(frappe.db.get_value("AIS Duplicate Group", group, "status"), "Dismissed")
