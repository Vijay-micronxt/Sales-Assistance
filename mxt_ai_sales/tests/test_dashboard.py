"""Sales Dashboard: personal actions, team view for managers, setup checklist."""

import frappe
from frappe.tests.utils import FrappeTestCase
from frappe.utils import add_days, now_datetime, today

from mxt_ai_sales import dashboard, followups
from mxt_ai_sales.tests.phase2_fixtures import campaign, follow_up_policy, lead, setup_users
from mxt_ai_sales.tests.utils import as_user, make, user


def action(data, key, group="my_actions"):
	return next(a for a in data[group] if a["key"] == key)


class TestDashboard(FrappeTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		setup_users()
		follow_up_policy()

	def test_sales_user_sees_own_actions_only(self):
		row = lead(lead_name="Dash New Lead", company_name="Dash New Co", lead_owner=user("sales"))
		frappe.db.set_value("Lead", row.name, "creation", add_days(now_datetime(), -5), update_modified=False)
		frappe.get_doc(
			{"doctype": "ToDo", "description": "Old task", "allocated_to": user("sales"), "date": add_days(today(), -2),
			 "reference_type": "Lead", "reference_name": row.name}
		).insert(ignore_permissions=True)
		camp, _, _ = campaign("Dash")
		make({"doctype": "AIS Prospect", "campaign": camp.name, "company_name": "Dash Prospect Co", "stage": "New",
			  "next_action": "Call", "next_action_date": today()}, key="sales")
		followups.generate()

		with as_user("sales"):
			data = dashboard.get_dashboard()
		self.assertGreaterEqual(action(data, "followups")["count"], 1)
		self.assertGreaterEqual(action(data, "overdue_tasks")["count"], 1)
		self.assertEqual(action(data, "next_actions")["count"], 1)
		self.assertTrue(data["my_items"])
		self.assertNotIn("team", data)
		self.assertNotIn("setup", data)
		self.assertIn(camp.name, [c.name for c in data["campaigns"]])
		mine = next(c for c in data["campaigns"] if c.name == camp.name)
		self.assertEqual(mine["total"], 1)

	def test_manager_sees_team_and_setup(self):
		lead(lead_name="Dash Orphan", company_name="Dash Orphan Co", lead_owner="Administrator")
		from mxt_ai_sales import hygiene

		hygiene.run_audit()
		with as_user("manager"):
			data = dashboard.get_dashboard()
		self.assertGreaterEqual(action(data, "no_owner", "team_actions")["count"], 1)
		self.assertIn("team", data)
		steps = {s["label"]: s["done"] for s in data["setup"]}
		self.assertTrue(steps["Publish a default Follow-up Policy"])
		self.assertTrue(steps["Set the Follow-up Policy's Default Owner"])
