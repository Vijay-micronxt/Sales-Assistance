# Copyright (c) 2026, MicroNXT Solutions

from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import frappe
from frappe import _
from frappe.utils import cint

from mxt_ai_sales.ai_sales.config_document import AISConfigDocument
from mxt_ai_sales.engine.policy_merge import WEEKDAYS, PolicyError, format_time, merge_chain

DOCTYPE = "AIS Communication Policy"
DAY_FIELDS = ("send_mon", "send_tue", "send_wed", "send_thu", "send_fri", "send_sat", "send_sun")


def policy_dict(doc) -> dict:
	"""Convert a policy record to the engine's plain-dict form.

	In a child policy, empty settings inherit from the parent: no channel rows,
	no window, no days, and a cooldown of 0.
	"""
	has_parent = bool(doc.get("parent_policy"))
	window = None
	if doc.get("send_window_start") and doc.get("send_window_end"):
		window = {
			"start": format_time(doc.send_window_start),
			"end": format_time(doc.send_window_end),
		}
	days = [day for day, field in zip(WEEKDAYS, DAY_FIELDS) if cint(doc.get(field))]
	channels = {}
	for row in doc.get("channel_rules") or []:
		cooldown = cint(row.get("cooldown_hours"))
		channels[row.channel] = {
			"daily_cap": cint(row.daily_cap),
			"cooldown_hours": None if (has_parent and not cooldown) else cooldown,
			"consent_basis": row.consent_basis,
		}
	return {
		"timezone": doc.get("timezone"),
		"send_window": window,
		"send_days": days or None,
		"approval_mode": doc.get("approval_mode"),
		"channels": channels or None,
		"disclosures": [line.strip() for line in (doc.get("disclosures") or "").splitlines() if line.strip()],
		"banned_claims": [row.phrase for row in doc.get("banned_claims") or []],
	}


def get_chain(doc) -> list:
	"""Policy documents from the root down to ``doc``."""
	chain = [doc]
	seen = {doc.name}
	parent = doc.get("parent_policy")
	while parent:
		if parent in seen:
			frappe.throw(_("Policy hierarchy has a loop at {0}").format(frappe.bold(parent)))
		seen.add(parent)
		parent_doc = frappe.get_doc(DOCTYPE, parent)
		chain.append(parent_doc)
		parent = parent_doc.parent_policy
	return list(reversed(chain))


def get_effective_policy(name: str) -> dict:
	"""Merge a policy with all its ancestors. Raises if any layer loosens."""
	return merge_chain([policy_dict(d) for d in get_chain(frappe.get_doc(DOCTYPE, name))])


class AISCommunicationPolicy(AISConfigDocument):
	# The industry field tags the scope; it is not a dependency.
	publish_exempt_links = ("industry",)

	def validate_config(self):
		self.validate_scope()
		try:
			ZoneInfo(self.timezone or "")
		except (ZoneInfoNotFoundError, ValueError):
			frappe.throw(_("Unknown timezone {0}").format(frappe.bold(self.timezone)))
		self.send_window_start = (self.send_window_start or "").strip() or None
		self.send_window_end = (self.send_window_end or "").strip() or None
		if bool(self.send_window_start) != bool(self.send_window_end):
			frappe.throw(_("Set both the start and the end of the send window, or neither"))
		for field in ("send_window_start", "send_window_end"):
			if self.get(field):
				try:
					self.set(field, format_time(self.get(field))[:5])
				except PolicyError:
					frappe.throw(_("{0} must be a 24-hour time like 09:30").format(self.meta.get_label(field)))
		if not self.parent_policy and not any(cint(self.get(f)) for f in DAY_FIELDS):
			frappe.throw(_("Select at least one send day"))
		channels = [row.channel for row in self.channel_rules]
		if len(channels) != len(set(channels)):
			frappe.throw(_("Each channel can have only one rule"))
		for row in self.channel_rules:
			if cint(row.daily_cap) < 0 or cint(row.cooldown_hours) < 0:
				frappe.throw(_("{0}: caps and cooldowns cannot be negative").format(row.channel))

		try:
			merge_chain([policy_dict(d) for d in get_chain(self)])
		except PolicyError as e:
			frappe.throw("<br>".join(e.violations), title=_("Policy can only tighten its parent"))

	def validate_scope(self):
		if self.scope == "Global":
			if self.parent_policy:
				frappe.throw(_("A Global policy cannot have a parent policy"))
			self.industry = None
		elif self.scope == "Industry" and not self.industry:
			frappe.throw(_("An Industry policy needs an industry"))
		elif self.scope == "Campaign" and not self.parent_policy:
			frappe.throw(_("A Campaign policy must tighten a parent policy"))
		if self.parent_policy and self.parent_policy == self.name:
			frappe.throw(_("A policy cannot be its own parent"))

	def on_update(self):
		super().on_update()
		self.warn_conflicting_children()

	def warn_conflicting_children(self):
		children = frappe.get_all(DOCTYPE, filters={"parent_policy": self.name, "ais_status": ["!=", "Retired"]}, pluck="name")
		conflicts = []
		for child in children:
			try:
				get_effective_policy(child)
			except PolicyError:
				conflicts.append(child)
		if conflicts:
			frappe.msgprint(
				_("These child policies now loosen this policy and must be revised: {0}").format(
					", ".join(frappe.bold(c) for c in conflicts)
				),
				indicator="orange",
				alert=True,
			)
