# Copyright (c) 2026, MicroNXT Solutions

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import flt

from mxt_ai_sales import campaigns
from mxt_ai_sales.ai_sales.config_document import has_any_role, validate_key
from mxt_ai_sales.ai_sales.doctype.ais_business_category.ais_business_category import check_value_type
from mxt_ai_sales.constants import ALL_CAMPAIGNS_ROLES, CLOSED_PROSPECT_STAGES
from mxt_ai_sales.engine.duplicates import normalize_name
from mxt_ai_sales.engine.rules import classify, evaluate

DOCTYPE = "AIS Prospect"
OPEN_CAMPAIGN_STATUSES = ("Active", "Paused")


class AISProspect(Document):
	def before_validate(self):
		if self.lead and not self.company_name:
			lead = frappe.db.get_value("Lead", self.lead, ["company_name", "lead_name", "website", "city"], as_dict=True) or {}
			self.company_name = lead.get("company_name") or lead.get("lead_name")
			self.website = self.website or lead.get("website")
			self.city = self.city or lead.get("city")

	def validate(self):
		self.campaign_doc = frappe.get_doc("AIS Campaign", self.campaign)
		if self.campaign_doc.status not in OPEN_CAMPAIGN_STATUSES:
			frappe.throw(_("Campaign {0} is {1}; prospects can change only while it is Active or Paused").format(
				self.campaign, self.campaign_doc.status))
		if self.is_new() and self.campaign_doc.status != "Active":
			frappe.throw(_("Add prospects only to an Active campaign"))
		self.validate_membership()
		self.validate_unique()
		self.validate_stage()
		self.validate_attributes()
		self.compute_score()

	def validate_membership(self):
		if not has_any_role(ALL_CAMPAIGNS_ROLES) and not campaigns.is_member(self.campaign):
			frappe.throw(_("You are not on the team of campaign {0}").format(self.campaign), frappe.PermissionError)
		if not self.assigned_to:
			owner = frappe.db.get_value("Lead", self.lead, "lead_owner") if self.lead else None
			if owner and campaigns.is_member(self.campaign, owner):
				self.assigned_to = owner
			elif campaigns.is_member(self.campaign):
				self.assigned_to = frappe.session.user
		if self.assigned_to and not campaigns.is_member(self.campaign, self.assigned_to):
			frappe.throw(_("{0} is not on the campaign team").format(self.assigned_to))

	def validate_unique(self):
		others = frappe.get_all(
			DOCTYPE, filters={"campaign": self.campaign, "name": ["!=", self.name or ""]}, fields=["name", "lead", "company_name"]
		)
		mine = normalize_name(self.company_name)
		for other in others:
			if self.lead and other.lead == self.lead:
				frappe.throw(_("Lead {0} is already prospect {1} in this campaign").format(self.lead, other.name))
			if mine and normalize_name(other.company_name) == mine:
				frappe.throw(_("{0} is already prospect {1} in this campaign").format(self.company_name, other.name))

	def validate_stage(self):
		if self.stage == "Disqualified" and not (self.disqualification_reason or "").strip():
			frappe.throw(_("Give a reason for disqualifying"))
		if self.stage == "Converted" and not self.opportunity:
			frappe.throw(_("Use Create Opportunity to convert a prospect"))

	def validate_attributes(self):
		definitions = campaigns.attribute_definitions(self.campaign_doc)
		seen = set()
		for row in self.attributes:
			row.attribute_key = validate_key(row.attribute_key, _("Attribute key"))
			if row.attribute_key not in definitions:
				frappe.throw(_("{0} is not an attribute of this campaign's industry").format(frappe.bold(row.attribute_key)))
			if row.attribute_key in seen:
				frappe.throw(_("Attribute {0} is listed twice").format(frappe.bold(row.attribute_key)))
			seen.add(row.attribute_key)
			check_value_type(definitions[row.attribute_key], row.value, _("Attribute"))

	def compute_score(self):
		"""Score with the campaign's pinned model, so later edits never change it."""
		pin = next(p for p in self.campaign_doc.pinned_versions if p.config_doctype == "AIS Scoring Model")
		model = frappe.get_doc("AIS Config Version", pin.config_version).snapshot()["content"]
		attributes = {row.attribute_key: row.value for row in self.attributes}
		result = evaluate(model.get("scoring_rules", []), attributes)
		self.score = result.score
		self.band = classify(result.score, flt(model["qualify_threshold"]), flt(model["nurture_threshold"]))
		self.missing_attributes = ", ".join(result.missing)
		self.scored_with = pin.config_version

	def on_update(self):
		self.sync_todo()

	def sync_todo(self):
		"""Keep one ERPNext ToDo for the next action."""
		wanted = self.stage not in CLOSED_PROSPECT_STAGES and self.assigned_to and self.next_action_date
		description = _("{0}: {1} ({2})").format(self.next_action or _("Follow up"), self.company_name, self.campaign)
		todo = frappe.get_doc("ToDo", self.todo) if self.todo and frappe.db.exists("ToDo", self.todo) else None
		if wanted:
			if not todo or todo.status != "Open":
				todo = frappe.get_doc(
					{"doctype": "ToDo", "reference_type": DOCTYPE, "reference_name": self.name, "assigned_by": frappe.session.user}
				)
			todo.update({"allocated_to": self.assigned_to, "date": self.next_action_date, "description": description, "status": "Open"})
			todo.save(ignore_permissions=True)
			if self.todo != todo.name:
				self.db_set("todo", todo.name, update_modified=False)
		elif todo and todo.status == "Open":
			todo.status = "Closed"
			todo.save(ignore_permissions=True)

	# ---------------------------------------------------------------- actions
	@frappe.whitelist()
	def create_lead(self):
		"""Create the ERPNext Lead for this prospect."""
		self.check_permission("write")
		if self.lead:
			frappe.throw(_("This prospect already has Lead {0}").format(self.lead))
		lead = frappe.get_doc(
			{
				"doctype": "Lead",
				"lead_name": self.contact_person or self.company_name,
				"company_name": self.company_name,
				"website": self.website,
				"city": self.city,
				"lead_owner": self.assigned_to or frappe.session.user,
				"status": "Lead",
			}
		).insert()  # checks the user's create permission on Lead
		self.lead = lead.name
		self.save()
		return lead.name

	@frappe.whitelist()
	def create_opportunity(self):
		"""Create an ERPNext Opportunity once a person has qualified the prospect."""
		self.check_permission("write")
		if self.stage != "Qualified":
			frappe.throw(_("Set the stage to Qualified before creating an Opportunity"))
		if self.opportunity:
			frappe.throw(_("Opportunity {0} already exists").format(self.opportunity))
		if not self.lead:
			frappe.throw(_("Create or link the ERPNext Lead first"))
		company = frappe.defaults.get_user_default("Company") or frappe.db.get_single_value(
			"Global Defaults", "default_company"
		)
		if not company:
			frappe.throw(_("Set a default Company before creating Opportunities"))
		opportunity = frappe.get_doc(
			{
				"doctype": "Opportunity",
				"opportunity_from": "Lead",
				"party_name": self.lead,
				"opportunity_owner": self.assigned_to,
				"company": company,
				"status": "Open",
			}
		).insert()  # checks the user's create permission on Opportunity
		self.opportunity = opportunity.name
		self.stage = "Converted"
		self.save()
		return opportunity.name
