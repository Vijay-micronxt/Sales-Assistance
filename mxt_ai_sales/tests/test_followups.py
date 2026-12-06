"""Daily follow-up lists: reasons, ownership, caps, idempotency and suppression."""

import frappe
from frappe.tests.utils import FrappeTestCase
from frappe.utils import add_days, now_datetime, today

from mxt_ai_sales import followups
from mxt_ai_sales.tests.phase2_fixtures import campaign, follow_up_policy, lead, setup_users
from mxt_ai_sales.tests.utils import as_user, make, user

ITEM = "AIS Follow-up Item"


def items(reference_name, **filters):
	conditions = {"reference_name": reference_name, "for_date": today()}
	conditions.update(filters)
	return frappe.get_all(ITEM, filters=conditions, fields=["name", "user", "reason_code", "status", "reason", "priority"])


class TestFollowups(FrappeTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		setup_users()
		follow_up_policy()

	def test_reasons_and_owners(self):
		fresh = lead(lead_name="Fu New Lead", company_name="Fu New Co", lead_owner=user("sales"))
		frappe.db.set_value("Lead", fresh.name, "creation", add_days(now_datetime(), -3), update_modified=False)
		stale = lead(lead_name="Fu Quiet Lead", company_name="Fu Quiet Co", lead_owner=user("sales"))
		frappe.db.set_value("Lead", stale.name, "creation", add_days(now_datetime(), -60), update_modified=False)
		frappe.get_doc(
			{"doctype": "Comment", "comment_type": "Comment", "reference_doctype": "Lead", "reference_name": stale.name, "content": "Spoke once"}
		).insert(ignore_permissions=True)
		frappe.db.sql("update tabComment set creation=%s where reference_name=%s", (add_days(now_datetime(), -45), stale.name))
		orphan = lead(lead_name="Fu Orphan Lead", company_name="Fu Orphan Co", lead_owner="Administrator")
		task_lead = lead(lead_name="Fu Task Lead", company_name="Fu Task Co", lead_owner=user("sales"))
		frappe.get_doc(
			{
				"doctype": "ToDo",
				"description": "Send brochure",
				"reference_type": "Lead",
				"reference_name": task_lead.name,
				"allocated_to": user("sales"),
				"date": add_days(today(), -4),
			}
		).insert(ignore_permissions=True)

		camp, _, _ = campaign("Followups")
		p = make(
			{
				"doctype": "AIS Prospect",
				"campaign": camp.name,
				"company_name": "Fu Prospect Co",
				"stage": "Qualified",
				"next_action": "Send proposal",
				"next_action_date": add_days(today(), -1),
			},
			key="sales",
		)

		waiting = make(
			{"doctype": "AIS Prospect", "campaign": camp.name, "company_name": "Fu Waiting Co", "stage": "Qualified"},
			key="sales",
		)

		followups.generate()

		self.assertEqual(items(fresh.name)[0].reason_code, "new_lead_uncontacted")
		self.assertEqual(items(fresh.name)[0].user, user("sales"))
		self.assertEqual(items(stale.name)[0].reason_code, "stale_lead")
		self.assertEqual((items(orphan.name)[0].reason_code, items(orphan.name)[0].user), ("lead_unassigned", user("manager")))
		task = items(task_lead.name, reason_code="overdue_todo")
		self.assertEqual(len(task), 1)
		self.assertIn("4 days overdue", task[0].reason)
		# One record appears once per person, under its most urgent reason.
		self.assertEqual([i.reason_code for i in items(p.name)], ["next_action_due"])
		self.assertEqual(items(waiting.name)[0].reason_code, "qualified_no_opportunity")
		due = items(p.name, reason_code="next_action_due")[0]
		self.assertIn("Send proposal", due.reason)
		self.assertGreater(due.priority, items(stale.name)[0].priority)

		# Running again the same day gives the same list, not a second copy.
		before = frappe.db.count(ITEM, {"for_date": today(), "status": "Open"})
		followups.generate()
		self.assertEqual(frappe.db.count(ITEM, {"for_date": today(), "status": "Open"}), before)

	def test_cap_per_user(self):
		policy = frappe.get_doc("AIS Follow-up Policy", "Baseline Follow-up Policy")
		cap = frappe.get_doc("AIS Config Version", policy.published_version).snapshot()["content"]["max_items_per_user"]
		for i in range(cap + 3):
			row = lead(lead_name=f"Fu Cap Lead {i}", company_name=f"Fu Cap Company {i}", lead_owner=user("admin2"))
			frappe.db.set_value("Lead", row.name, "creation", add_days(now_datetime(), -5), update_modified=False)
		followups.generate()
		self.assertEqual(frappe.db.count(ITEM, {"for_date": today(), "user": user("admin2")}), cap)

	def test_users_see_only_their_items_and_suppression(self):
		mine = lead(lead_name="Fu Own Lead", company_name="Fu Own Co", lead_owner=user("sales"))
		frappe.db.set_value("Lead", mine.name, "creation", add_days(now_datetime(), -5), update_modified=False)
		other = lead(lead_name="Fu Other Lead", company_name="Fu Other Co", lead_owner=user("manager"))
		frappe.db.set_value("Lead", other.name, "creation", add_days(now_datetime(), -5), update_modified=False)
		followups.generate()
		my_item = items(mine.name)[0].name
		other_item = items(other.name)[0].name

		with as_user("sales"):
			visible = set(frappe.get_list(ITEM, pluck="name"))
			self.assertIn(my_item, visible)
			self.assertNotIn(other_item, visible)
			with self.assertRaises(frappe.PermissionError):
				followups.set_item_status(other_item, "Done")
			with self.assertRaises(frappe.ValidationError):
				followups.set_item_status(my_item, "Snoozed", today())
			followups.set_item_status(my_item, "Dismissed")
			with self.assertRaises(frappe.PermissionError):
				followups.refresh_all_lists()
			followups.refresh_my_list()
		# Dismissed stays dismissed and is not re-added the same day or the next.
		self.assertEqual([i.status for i in items(mine.name)], ["Dismissed"])
		followups.generate(on_date=add_days(today(), 1))
		self.assertFalse(items(mine.name, for_date=add_days(today(), 1)))

	def test_snooze_hides_until_date(self):
		row = lead(lead_name="Fu Snooze Lead", company_name="Fu Snooze Co", lead_owner=user("sales"))
		frappe.db.set_value("Lead", row.name, "creation", add_days(now_datetime(), -5), update_modified=False)
		followups.generate()
		with as_user("sales"):
			followups.set_item_status(items(row.name)[0].name, "Snoozed", add_days(today(), 3))
		followups.generate(on_date=add_days(today(), 2))
		self.assertFalse(items(row.name, for_date=add_days(today(), 2)))
		followups.generate(on_date=add_days(today(), 3))
		self.assertTrue(items(row.name, for_date=add_days(today(), 3)))
