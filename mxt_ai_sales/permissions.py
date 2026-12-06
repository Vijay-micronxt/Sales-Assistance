"""Row-level visibility.

Sales Users see only Published configuration, only the campaigns they are on
(and those campaigns' prospects), and only their own follow-up items.
"""

import frappe

from mxt_ai_sales.constants import ALL_CAMPAIGNS_ROLES, FULL_VIEW_ROLES, PUBLISHED, ROLE_SALES, STATUS_FIELD


def _published_only(user: str | None) -> bool:
	user = user or frappe.session.user
	if user == "Administrator":
		return False
	roles = set(frappe.get_roles(user))
	return ROLE_SALES in roles and not (roles & FULL_VIEW_ROLES)


def config_query_conditions(user=None, doctype=None):
	if not _published_only(user):
		return ""
	column = f"`tab{doctype}`.`{STATUS_FIELD}`" if doctype else f"`{STATUS_FIELD}`"
	return f"{column} = {frappe.db.escape(PUBLISHED)}"


def config_has_permission(doc, ptype=None, user=None, debug=False):
	if _published_only(user) and doc.get(STATUS_FIELD) != PUBLISHED:
		return False
	return None


# ------------------------------------------------------------ campaign isolation
def _sees_all_campaigns(user: str | None) -> bool:
	user = user or frappe.session.user
	return user == "Administrator" or bool(set(frappe.get_roles(user)) & ALL_CAMPAIGNS_ROLES)


def _member_subquery(user: str) -> str:
	return (
		"select `parent` from `tabAIS Campaign Member` "
		f"where `parenttype` = 'AIS Campaign' and `user` = {frappe.db.escape(user)}"
	)


def campaign_query_conditions(user=None, doctype=None):
	user = user or frappe.session.user
	if _sees_all_campaigns(user):
		return ""
	return f"`tabAIS Campaign`.`name` in ({_member_subquery(user)})"


def prospect_query_conditions(user=None, doctype=None):
	user = user or frappe.session.user
	if _sees_all_campaigns(user):
		return ""
	return f"`tabAIS Prospect`.`campaign` in ({_member_subquery(user)})"


def follow_up_query_conditions(user=None, doctype=None):
	user = user or frappe.session.user
	if _sees_all_campaigns(user):
		return ""
	return f"`tabAIS Follow-up Item`.`user` = {frappe.db.escape(user)}"


def _is_member(campaign, user):
	return bool(frappe.db.exists("AIS Campaign Member", {"parent": campaign, "parenttype": "AIS Campaign", "user": user}))


def campaign_has_permission(doc, ptype=None, user=None, debug=False):
	user = user or frappe.session.user
	if _sees_all_campaigns(user) or doc.is_new():
		return None
	return None if _is_member(doc.name, user) else False


def prospect_has_permission(doc, ptype=None, user=None, debug=False):
	user = user or frappe.session.user
	if _sees_all_campaigns(user):
		return None
	if not doc.get("campaign"):
		return None
	return None if _is_member(doc.campaign, user) else False


def follow_up_has_permission(doc, ptype=None, user=None, debug=False):
	user = user or frappe.session.user
	if _sees_all_campaigns(user):
		return None
	return None if doc.get("user") == user else False
