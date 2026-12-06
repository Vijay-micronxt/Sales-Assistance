# Copyright (c) 2026, MicroNXT Solutions

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import getdate, now_datetime

from mxt_ai_sales.ai_sales.config_document import has_any_role
from mxt_ai_sales.ai_sales.doctype.ais_communication_policy.ais_communication_policy import get_chain
from mxt_ai_sales.ai_sales.doctype.ais_industry_profile.ais_industry_profile import get_lineage
from mxt_ai_sales.constants import MANAGER_ROLES, RETIRED, STATUS_FIELD, VERSION_DOCTYPE

LOCKED_FIELDS = ("industry", "business_category", "communication_policy", "scoring_model")
TRANSITIONS = {
	"activate": (("Planned", "Paused"), "Active"),
	"pause": (("Active",), "Paused"),
	"close": (("Planned", "Active", "Paused"), "Closed"),
}


class AISCampaign(Document):
	def validate(self):
		before = self.get_doc_before_save()
		if before:
			if before.status == "Closed":
				frappe.throw(_("A closed campaign cannot be changed"))
			if before.status != self.status and not self.flags.ais_transition:
				frappe.throw(_("Use the Activate, Pause or Close actions to change the status"))
			if before.status != "Planned":
				changed = [f for f in LOCKED_FIELDS if before.get(f) != self.get(f)]
				if changed:
					frappe.throw(
						_("{0} cannot change after activation; create a new campaign instead").format(
							", ".join(self.meta.get_label(f) for f in changed)
						)
					)
		elif self.status != "Planned":
			self.status = "Planned"

		if self.start_date and self.end_date and getdate(self.end_date) < getdate(self.start_date):
			frappe.throw(_("End date is before start date"))
		self.validate_configuration()
		self.validate_members()

	def validate_configuration(self):
		lineage = get_lineage(self.industry)
		if self.business_category:
			category_industry = frappe.db.get_value("AIS Business Category", self.business_category, "industry")
			if category_industry not in lineage:
				frappe.throw(_("Business category {0} does not belong to {1}").format(self.business_category, self.industry))
		model_industry = frappe.db.get_value("AIS Scoring Model", self.scoring_model, "industry")
		if model_industry and model_industry not in lineage:
			frappe.throw(_("Scoring model {0} is for {1}, not {2}").format(self.scoring_model, model_industry, self.industry))
		industry_policy = frappe.db.get_value("AIS Industry Profile", self.industry, "default_policy")
		if industry_policy:
			chain = [d.name for d in get_chain(frappe.get_doc("AIS Communication Policy", self.communication_policy))]
			if industry_policy not in chain:
				frappe.throw(
					_("The campaign policy must be {0} or a policy that tightens it").format(frappe.bold(industry_policy))
				)

	def validate_members(self):
		users = [row.user for row in self.members]
		if len(users) != len(set(users)):
			frappe.throw(_("A user is listed twice in the team"))
		if self.campaign_manager and self.campaign_manager not in users:
			self.append("members", {"user": self.campaign_manager, "member_role": "Lead"})

	# ------------------------------------------------------------ actions
	def _transition(self, action: str):
		if not has_any_role(MANAGER_ROLES):
			frappe.throw(_("Only an AIS Campaign Manager or Administrator can do this"), frappe.PermissionError)
		self.check_permission("write")
		allowed_from, target = TRANSITIONS[action]
		if self.status not in allowed_from:
			frappe.throw(_("Cannot {0} a campaign that is {1}").format(action, self.status))
		if action == "activate" and not self.pinned_versions:
			self.pin_configuration()
			self.activated_on = now_datetime()
			self.activated_by = frappe.session.user
		self.status = target
		self.flags.ais_transition = True
		try:
			self.save()
		finally:
			self.flags.ais_transition = False
		return self.status

	@frappe.whitelist()
	def activate(self):
		return self._transition("activate")

	@frappe.whitelist()
	def pause(self):
		return self._transition("pause")

	@frappe.whitelist()
	def close(self):
		return self._transition("close")

	def pin_configuration(self):
		"""Record the published version of every configuration record in use."""
		targets = [("AIS Industry Profile", name) for name in get_lineage(self.industry)]
		if self.business_category:
			targets.append(("AIS Business Category", self.business_category))
		policy_chain = get_chain(frappe.get_doc("AIS Communication Policy", self.communication_policy))
		targets += [("AIS Communication Policy", d.name) for d in reversed(policy_chain)]
		targets.append(("AIS Scoring Model", self.scoring_model))

		problems, pins = [], []
		for doctype, name in targets:
			row = frappe.db.get_value(doctype, name, [STATUS_FIELD, "published_version"], as_dict=True)
			if not row or not row.published_version or row.get(STATUS_FIELD) == RETIRED:
				problems.append(f"{_(doctype)}: {name}")
				continue
			pins.append(
				{
					"config_doctype": doctype,
					"config_name": name,
					"config_version": row.published_version,
					"version_no": frappe.db.get_value(VERSION_DOCTYPE, row.published_version, "version_no"),
				}
			)
		if problems:
			frappe.throw(_("Publish these before activating:") + "<br>" + "<br>".join(problems), title=_("Unpublished configuration"))
		self.set("pinned_versions", pins)
