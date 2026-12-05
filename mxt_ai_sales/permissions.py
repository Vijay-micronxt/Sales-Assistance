"""Row-level visibility: Sales Users see only Published configuration."""

import frappe

from mxt_ai_sales.constants import FULL_VIEW_ROLES, PUBLISHED, ROLE_SALES, STATUS_FIELD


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
