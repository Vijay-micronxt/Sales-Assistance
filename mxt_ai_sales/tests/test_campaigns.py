"""Campaigns pin published configuration; prospects stay inside their campaign's team."""

import frappe
from frappe.tests.utils import FrappeTestCase
from frappe.utils import add_days, today

from mxt_ai_sales.tests.phase2_fixtures import campaign, ensure_company, lead, outreach_policy, setup_users
from mxt_ai_sales.tests.utils import as_user, make, publish, transition, user


def prospect(camp, key="sales", **fields):
	data = {"doctype": "AIS Prospect", "campaign": camp.name, "stage": "New"}
	data.update(fields)
	return make(data, key=key)


class TestCampaigns(FrappeTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		setup_users()
		outreach_policy()

	def test_activation_pins_published_versions(self):
		camp, industry, model = campaign("Pin")
		self.assertEqual(camp.status, "Active")
		self.assertEqual(camp.activated_by, user("manager"))
		pins = {(p.config_doctype, p.config_name): p.config_version for p in camp.pinned_versions}
		self.assertEqual(pins[("AIS Industry Profile", industry.name)], industry.published_version)
		self.assertEqual(pins[("AIS Scoring Model", model.name)], model.published_version)
		self.assertIn(("AIS Communication Policy", "Baseline Outreach Policy"), pins)
		self.assertIn(user("manager"), [m.user for m in camp.members])

		with as_user("manager"):
			camp.reload()
			camp.goal = "Goals may change"
			camp.save()
			camp.scoring_model = None
			camp.industry = "Something else"
			with self.assertRaises(frappe.ValidationError):
				camp.save()
			camp.reload()
			camp.status = "Closed"
			with self.assertRaises(frappe.ValidationError):
				camp.save()

	def test_activation_needs_published_configuration(self):
		industry = make({"doctype": "AIS Industry Profile", "industry_name": "Test Draft Industry", "attributes": []})
		model = make(
			{
				"doctype": "AIS Scoring Model",
				"model_name": "Test Draft Model",
				"industry": industry.name,
				"qualify_threshold": 50,
				"nurture_threshold": 20,
				"scoring_rules": [],
			}
		)
		camp = make(
			{
				"doctype": "AIS Campaign",
				"campaign_name": "Test Unpublished Campaign",
				"campaign_manager": user("manager"),
				"industry": industry.name,
				"communication_policy": "Baseline Outreach Policy",
				"scoring_model": model.name,
			},
			key="manager",
		)
		with as_user("manager"), self.assertRaises(frappe.ValidationError):
			camp.activate()
		with as_user("sales"), self.assertRaises(frappe.PermissionError):
			frappe.get_doc("AIS Campaign", camp.name).activate()

	def test_policy_must_tighten_industry_default(self):
		other = make(
			{
				"doctype": "AIS Communication Policy",
				"policy_name": "Test Unrelated Global Policy",
				"scope": "Global",
				"timezone": "Asia/Kolkata",
				"send_window_start": "09:00",
				"send_window_end": "18:00",
				"approval_mode": "Every Message",
				"channel_rules": [{"channel": "Email", "daily_cap": 5, "cooldown_hours": 24, "consent_basis": "Legitimate Interest"}],
			}
		)
		industry = make(
			{
				"doctype": "AIS Industry Profile",
				"industry_name": "Test Policy Industry",
				"default_policy": "Baseline Outreach Policy",
				"attributes": [],
			}
		)
		model = make(
			{
				"doctype": "AIS Scoring Model",
				"model_name": "Test Policy Model",
				"industry": industry.name,
				"qualify_threshold": 50,
				"nurture_threshold": 20,
				"scoring_rules": [],
			}
		)
		with self.assertRaises(frappe.ValidationError):
			make(
				{
					"doctype": "AIS Campaign",
					"campaign_name": "Test Loose Policy Campaign",
					"campaign_manager": user("manager"),
					"industry": industry.name,
					"communication_policy": other.name,
					"scoring_model": model.name,
				},
				key="manager",
			)

	def test_prospects_are_isolated_by_campaign(self):
		mine, _, _ = campaign("Mine", members=("sales",))
		theirs, _, _ = campaign("Theirs", members=())
		p_mine = prospect(mine, company_name="Iso Alpha Movers")
		p_theirs = prospect(theirs, key="manager", company_name="Iso Beta Movers")

		with as_user("sales"):
			visible = set(frappe.get_list("AIS Prospect", pluck="name"))
			self.assertIn(p_mine.name, visible)
			self.assertNotIn(p_theirs.name, visible)
			self.assertFalse(frappe.has_permission("AIS Prospect", "read", doc=p_theirs.name))
			self.assertNotIn(theirs.name, frappe.get_list("AIS Campaign", pluck="name"))
			with self.assertRaises(frappe.PermissionError):
				prospect(theirs, company_name="Iso Sneaky Entry")
		with as_user("auditor"):
			self.assertIn(p_theirs.name, frappe.get_list("AIS Prospect", pluck="name"))
		self.assertEqual(p_mine.assigned_to, user("sales"))

	def test_unique_within_campaign(self):
		camp, _, _ = campaign("Unique")
		prospect(camp, company_name="Uniq Carriers Pvt Ltd")
		with self.assertRaises(frappe.ValidationError):
			prospect(camp, company_name="UNIQ Carriers")

	def test_scoring_uses_pinned_version(self):
		camp, industry, model = campaign("Score")
		p = prospect(camp, company_name="Score Fleet Co", attributes=[{"attribute_key": "fleet_size", "value": "25"}])
		self.assertEqual(p.score, 60)
		self.assertEqual(p.band, "Qualified")
		self.assertEqual(p.missing_attributes, "has_erp")
		self.assertEqual(p.scored_with, model.published_version)

		# Revise and republish the model with a different weight: the campaign keeps its pin.
		transition(model, "Revise", "admin")
		with as_user("admin"):
			model.reload()
			model.scoring_rules[0].weight = 70
			model.save()
		publish(model)
		with as_user("sales"):
			p.reload()
			p.notes = "rescored"
			p.save()
		self.assertEqual(p.score, 60)

		with self.assertRaises(frappe.ValidationError):
			prospect(camp, company_name="Score Bad Attr", attributes=[{"attribute_key": "not_defined", "value": "1"}])
		with self.assertRaises(frappe.ValidationError):
			prospect(camp, company_name="Score Bad Type", attributes=[{"attribute_key": "fleet_size", "value": "many"}])

	def test_todo_sync_and_stage_rules(self):
		camp, _, _ = campaign("Todo")
		p = prospect(camp, company_name="Todo Haulage", next_action="Call the owner", next_action_date=add_days(today(), 2))
		todo = frappe.get_doc("ToDo", p.todo)
		self.assertEqual((todo.allocated_to, todo.reference_type, todo.status), (user("sales"), "AIS Prospect", "Open"))

		with as_user("sales"):
			p.reload()
			p.next_action_date = add_days(today(), 5)
			p.save()
			self.assertEqual(str(frappe.db.get_value("ToDo", p.todo, "date")), add_days(today(), 5))
			p.stage = "Disqualified"
			with self.assertRaises(frappe.ValidationError):
				p.save()
			p.reload()
			p.stage = "Disqualified"
			p.disqualification_reason = "Too small"
			p.save()
		self.assertEqual(frappe.db.get_value("ToDo", todo.name, "status"), "Closed")

	def test_create_lead_and_opportunity(self):
		ensure_company()
		camp, _, _ = campaign("Convert")
		p = prospect(camp, company_name="Convert Cargo Lines", contact_person="Meera Shah")
		with as_user("sales"):
			p.reload()
			lead_name = p.create_lead()
			self.assertEqual(frappe.db.get_value("Lead", lead_name, "lead_owner"), user("sales"))
			with self.assertRaises(frappe.ValidationError):
				p.create_opportunity()  # not yet qualified
			p.reload()
			p.stage = "Qualified"
			p.save()
			opportunity = p.create_opportunity()
		p.reload()
		self.assertEqual(p.stage, "Converted")
		self.assertEqual(frappe.db.get_value("Opportunity", opportunity, "party_name"), lead_name)

	def test_existing_lead_prefills(self):
		camp, _, _ = campaign("Prefill")
		existing = lead(lead_name="Anil", company_name="Prefill Roadways", city="Nagpur", lead_owner=user("sales"))
		p = prospect(camp, lead=existing.name, company_name=None)
		self.assertEqual((p.company_name, p.city, p.assigned_to), ("Prefill Roadways", "Nagpur", user("sales")))
		with self.assertRaises(frappe.ValidationError):
			prospect(camp, lead=existing.name, company_name="Other Name")
