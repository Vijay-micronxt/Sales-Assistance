"""Configuration health: what is wrong or weak across published configuration.

Each record is validated on its own when it is saved and when it is published.
This module looks across records, for problems that appear later: a product
retired after a mapping that offers it was published, an industry whose
attributes changed under a scoring model, an industry with nothing to pitch.

Read-only. It reports configuration records only, never Leads or people.
"""

from __future__ import annotations

from collections import defaultdict

import frappe
from frappe import _
from frappe.utils import cint, now_datetime

from mxt_ai_sales.ai_sales.config_document import has_any_role
from mxt_ai_sales.constants import FULL_VIEW_ROLES, PUBLISHED, RETIRED

ERROR, WARNING, INFO = "Error", "Warning", "Info"
SEVERITY_ORDER = {ERROR: 0, WARNING: 1, INFO: 2}
# Placeholder products from the baseline pack are named like this.
PLACEHOLDER_PREFIX = "Sample:"

INDUSTRY = "AIS Industry Profile"
CATEGORY = "AIS Business Category"
PAIN = "AIS Pain Point"
PRODUCT = "AIS Product"
MAPPING = "AIS Solution Mapping"
SCORING = "AIS Scoring Model"
POLICY = "AIS Communication Policy"
FOLLOW_UP = "AIS Follow-up Policy"


class Findings:
	def __init__(self):
		self.rows = []

	def add(self, severity, check, doctype, name, message):
		self.rows.append(
			{
				"severity": severity,
				"check": check,
				"doctype": doctype,
				"name": name,
				"message": message,
				"route": f"Form/{doctype}/{name}" if doctype and name else None,
			}
		)

	def sorted(self):
		return sorted(self.rows, key=lambda r: (SEVERITY_ORDER[r["severity"]], r["check"], r["doctype"] or "", r["name"] or ""))


def _states(doctype: str) -> dict[str, frappe._dict]:
	return {r.name: r for r in frappe.get_all(doctype, fields=["name", "ais_status", "published_version"])}


def _usable(states: dict, name: str | None) -> bool:
	"""Published, or being revised with a live published version; not retired."""
	row = states.get(name)
	return bool(row and row.ais_status != RETIRED and row.published_version)


def _children(child: str, parenttype: str, fields: list[str], parentfield: str | None = None) -> dict[str, list]:
	filters = {"parenttype": parenttype}
	if parentfield:
		filters["parentfield"] = parentfield
	out = defaultdict(list)
	for row in frappe.get_all(child, filters=filters, fields=["parent", *fields], order_by="idx asc"):
		out[row.parent].append(row)
	return out


def _published(states: dict) -> list[str]:
	return sorted(n for n, r in states.items() if r.ais_status == PUBLISHED)


def check_configuration() -> dict:
	"""Run every check. Returns findings sorted by severity, with counts."""
	f = Findings()
	industries, categories, pains = _states(INDUSTRY), _states(CATEGORY), _states(PAIN)
	products, mappings, models, policies = _states(PRODUCT), _states(MAPPING), _states(SCORING), _states(POLICY)

	industry_rows = {
		r.name: r for r in frappe.get_all(INDUSTRY, fields=["name", "default_policy", "parent_industry"])
	}
	category_rows = {r.name: r for r in frappe.get_all(CATEGORY, fields=["name", "industry"])}
	mapping_rows = {
		r.name: r for r in frappe.get_all(MAPPING, fields=["name", "industry", "business_category", "pain_point"])
	}
	model_rows = {r.name: r for r in frappe.get_all(SCORING, fields=["name", "industry"])}

	attributes = _children("AIS Attribute Definition", INDUSTRY, ["attribute_key"], "attributes")
	industry_pains = _children("AIS Pain Point Link", INDUSTRY, ["pain_point"], "pain_points")
	category_pains = _children("AIS Pain Point Link", CATEGORY, ["pain_point"], "pain_points")
	category_attrs = _children("AIS Category Attribute", CATEGORY, ["attribute_key"], "attributes")
	mapped = _children("AIS Mapped Product", MAPPING, ["product", "role"], "products")
	rules = _children("AIS Scoring Rule", SCORING, ["attribute_key"], "scoring_rules")
	claims = _children("AIS Product Claim", PRODUCT, ["is_approved"], "claims")
	signals = _children("AIS Detection Signal", PAIN, ["signal"], "detection_signals")

	def lineage_keys(industry: str) -> set[str]:
		keys, current, seen = set(), industry, set()
		while current and current not in seen:
			seen.add(current)
			keys |= {a.attribute_key for a in attributes.get(current, [])}
			current = (industry_rows.get(current) or frappe._dict()).parent_industry
		return keys

	live_industries = _published(industries)
	live_categories = _published(categories)
	live_mappings = _published(mappings)
	live_models = _published(models)
	live_products = _published(products)
	live_pains = _published(pains)

	# Solution mappings: everything they point to must still be usable.
	offered = set()
	for name in live_mappings:
		row = mapping_rows[name]
		for doctype, states, ref, label in (
			(INDUSTRY, industries, row.industry, _("industry")),
			(CATEGORY, categories, row.business_category, _("business category")),
			(PAIN, pains, row.pain_point, _("pain point")),
		):
			if ref and not _usable(states, ref):
				f.add(ERROR, "mapping_reference", MAPPING, name,
					_("Its {0} {1} is retired or was never published.").format(label, ref))
		if row.pain_point and row.industry and _usable(industries, row.industry):
			linked = {p.pain_point for p in industry_pains.get(row.industry, [])}
			if row.pain_point not in linked:
				f.add(WARNING, "mapping_pain_not_in_industry", MAPPING, name,
					_("Pain point {0} is not listed on industry {1}.").format(row.pain_point, row.industry))
		for item in mapped.get(name, []):
			offered.add(item.product)
			if not _usable(products, item.product):
				f.add(ERROR, "mapping_product", MAPPING, name,
					_("It offers {0}, which is retired or was never published.").format(item.product))
			elif item.product.startswith(PLACEHOLDER_PREFIX):
				f.add(WARNING, "mapping_placeholder_product", MAPPING, name,
					_("It offers the placeholder product {0}. Map a real product instead.").format(item.product))

	# Industries: a policy, something to score with, something to pitch.
	models_by_industry = defaultdict(list)
	for name in live_models:
		models_by_industry[model_rows[name].industry].append(name)
	mapped_industries = {mapping_rows[n].industry for n in live_mappings}
	for name in live_industries:
		row = industry_rows[name]
		if not row.default_policy:
			f.add(WARNING, "industry_no_policy", INDUSTRY, name, _("It has no default communication policy."))
		elif not _usable(policies, row.default_policy):
			f.add(ERROR, "industry_policy", INDUSTRY, name,
				_("Its default policy {0} is retired or was never published.").format(row.default_policy))
		if not industry_pains.get(name):
			f.add(WARNING, "industry_no_pain_points", INDUSTRY, name, _("It lists no pain points."))
		if not models_by_industry.get(name):
			f.add(WARNING, "industry_no_scoring", INDUSTRY, name, _("No published scoring model scores it."))
		elif len(models_by_industry[name]) > 1:
			f.add(WARNING, "industry_many_scoring", INDUSTRY, name,
				_("{0} published scoring models score it: {1}. Campaigns pick one; retire the others.").format(
					len(models_by_industry[name]), ", ".join(models_by_industry[name])))
		if name not in mapped_industries:
			f.add(WARNING, "industry_no_mapping", INDUSTRY, name, _("No published solution mapping pitches to it."))
		for pain in industry_pains.get(name, []):
			if not _usable(pains, pain.pain_point):
				f.add(ERROR, "industry_pain_point", INDUSTRY, name,
					_("It lists pain point {0}, which is retired or was never published.").format(pain.pain_point))

	# Business categories: a live industry, attributes it still defines.
	for name in live_categories:
		row = category_rows[name]
		if not _usable(industries, row.industry):
			f.add(ERROR, "category_industry", CATEGORY, name,
				_("Its industry {0} is retired or was never published.").format(row.industry))
			continue
		keys = lineage_keys(row.industry)
		for attr in category_attrs.get(name, []):
			if attr.attribute_key not in keys:
				f.add(ERROR, "category_attribute", CATEGORY, name,
					_("Attribute {0} is no longer defined by industry {1}.").format(attr.attribute_key, row.industry))
		industry_listed = {p.pain_point for p in industry_pains.get(row.industry, [])}
		for pain in category_pains.get(name, []):
			if pain.pain_point not in industry_listed:
				f.add(WARNING, "category_pain_not_in_industry", CATEGORY, name,
					_("Pain point {0} is not listed on industry {1}.").format(pain.pain_point, row.industry))
		if not category_pains.get(name):
			f.add(INFO, "category_no_pain_points", CATEGORY, name, _("It lists no pain points."))

	# Scoring models: every rule's attribute must still exist.
	for name in live_models:
		row = model_rows[name]
		if not _usable(industries, row.industry):
			f.add(ERROR, "scoring_industry", SCORING, name,
				_("Its industry {0} is retired or was never published.").format(row.industry))
			continue
		keys = lineage_keys(row.industry)
		for rule in rules.get(name, []):
			if rule.attribute_key not in keys:
				f.add(ERROR, "scoring_attribute", SCORING, name,
					_("A rule uses {0}, which industry {1} no longer defines.").format(rule.attribute_key, row.industry))

	# Products: something the AI may say, and something that offers them.
	for name in live_products:
		if not any(cint(c.is_approved) for c in claims.get(name, [])):
			f.add(WARNING, "product_no_approved_claims", PRODUCT, name,
				_("No claim is approved, so the AI will not quote any claim for it."))
		if name not in offered:
			f.add(INFO, "product_unmapped", PRODUCT, name, _("No published solution mapping offers it."))

	# Pain points: research needs signals to look for.
	used = {p.pain_point for rows in industry_pains.values() for p in rows}
	for name in live_pains:
		if not signals.get(name):
			f.add(WARNING, "pain_point_no_signals", PAIN, name, _("It has no detection signals for research to look for."))
		if name not in used:
			f.add(INFO, "pain_point_unused", PAIN, name, _("No industry lists it."))

	# Follow-ups: someone must own them.
	for row in frappe.get_all(FOLLOW_UP, filters={"is_default": 1, "ais_status": PUBLISHED}, fields=["name", "default_owner"]):
		if not row.default_owner:
			f.add(WARNING, "follow_up_no_owner", FOLLOW_UP, row.name,
				_("It has no Default Owner, so follow-ups without a Lead owner go to no one."))

	# AI: switched on but unable to call the API.
	from mxt_ai_sales.research import api_keys, settings

	if settings().enabled and not api_keys()[0]:
		f.add(ERROR, "ai_no_keys", "AIS AI Settings", "AIS AI Settings",
			_("AI is switched on but no API key is configured."))

	rows = f.sorted()
	counts = {s: sum(1 for r in rows if r["severity"] == s) for s in (ERROR, WARNING, INFO)}
	return {
		"checked_on": str(now_datetime()),
		"counts": counts,
		"published": {
			"industries": len(live_industries),
			"categories": len(live_categories),
			"products": len(live_products),
			"mappings": len(live_mappings),
			"scoring_models": len(live_models),
		},
		"findings": rows,
	}


@frappe.whitelist()
def get_health() -> dict:
	"""Configuration health for people who can see all configuration."""
	if not has_any_role(FULL_VIEW_ROLES):
		frappe.throw(_("Configuration health is for AI Sales administrators, managers, reviewers and auditors."), frappe.PermissionError)
	return check_configuration()
