"""Shared records for the Phase 2 site tests: a published follow-up policy and a ready campaign."""

import frappe

from mxt_ai_sales.seed import load_pack
from mxt_ai_sales.tests.utils import as_user, ensure_users, fixture_pain_point, make, publish, user

# ERPNext roles the test users need to work on Leads and Opportunities.
ERP_ROLES = {"admin": "Sales Manager", "manager": "Sales Manager", "sales": "Sales User"}


def setup_users():
	ensure_users()
	for key, role in ERP_ROLES.items():
		doc = frappe.get_doc("User", user(key))
		if role not in [r.role for r in doc.roles]:
			doc.add_roles(role)


def follow_up_policy():
	"""Publish the baseline follow-up policy with the manager as default owner."""
	load_pack("baseline")
	policy = frappe.get_doc("AIS Follow-up Policy", "Baseline Follow-up Policy")
	if policy.ais_status == "Draft":
		with as_user("admin"):
			policy.default_owner = user("manager")
			policy.save()
		publish(policy)
	return policy


def outreach_policy():
	load_pack("baseline")
	policy = frappe.get_doc("AIS Communication Policy", "Baseline Outreach Policy")
	if policy.ais_status == "Draft":
		publish(policy)
	return policy


def industry_setup(suffix: str):
	"""A published industry and scoring model, made from records only."""
	industry = make(
		{
			"doctype": "AIS Industry Profile",
			"industry_name": f"Test Logistics {suffix}",
			"attributes": [
				{"attribute_key": "fleet_size", "label": "Fleet", "data_type": "Int"},
				{"attribute_key": "has_erp", "label": "Has ERP", "data_type": "Check"},
			],
			"pain_points": [{"pain_point": fixture_pain_point()}],
		}
	)
	model = make(
		{
			"doctype": "AIS Scoring Model",
			"model_name": f"Test Logistics Fit {suffix}",
			"industry": industry.name,
			"qualify_threshold": 60,
			"nurture_threshold": 30,
			"scoring_rules": [
				{"attribute_key": "fleet_size", "operator": "gte", "value": "10", "weight": 60},
				{"attribute_key": "has_erp", "operator": "eq", "value": "0", "weight": 40},
			],
		}
	)
	publish(industry)
	publish(model)
	industry.reload()
	model.reload()
	return industry, model


def campaign(suffix: str, members=("sales",), activate=True):
	industry, model = industry_setup(suffix)
	policy = outreach_policy()
	doc = make(
		{
			"doctype": "AIS Campaign",
			"campaign_name": f"Test Campaign {suffix}",
			"campaign_manager": user("manager"),
			"industry": industry.name,
			"communication_policy": policy.name,
			"scoring_model": model.name,
			"members": [{"user": user(k), "member_role": "Member"} for k in members],
		},
		key="manager",
	)
	if activate:
		with as_user("manager"):
			doc.activate()
		doc.reload()
	return doc, industry, model


def lead(**fields):
	if not frappe.db.exists("Lead Source", "Advertisement"):
		frappe.get_doc({"doctype": "Lead Source", "source_name": "Advertisement"}).insert(ignore_permissions=True)
	data = {"doctype": "Lead", "status": "Lead", "source": "Advertisement"}
	data.update(fields)
	return frappe.get_doc(data).insert(ignore_permissions=True)


def ensure_company():
	# Masters the setup wizard makes on a real site.
	if not frappe.db.exists("Sales Stage", "Prospecting"):
		frappe.get_doc({"doctype": "Sales Stage", "stage_name": "Prospecting"}).insert(ignore_permissions=True)
	company = frappe.db.get_single_value("Global Defaults", "default_company")
	if company:
		return company
	company = frappe.db.get_value("Company", {}, "name")
	if not company:
		# A bare test site has not run the setup wizard; the Company needs these masters.
		for name in ("Transit",):
			if not frappe.db.exists("Warehouse Type", name):
				frappe.get_doc({"doctype": "Warehouse Type", "name": name}).insert(ignore_permissions=True)
		company = (
			frappe.get_doc(
				{
					"doctype": "Company",
					"company_name": "_Test AIS Company",
					"abbr": "_TAIS",
					"default_currency": "INR",
					"country": "India",
				}
			)
			.insert(ignore_permissions=True)
			.name
		)
	frappe.db.set_single_value("Global Defaults", "default_company", company)
	return company
