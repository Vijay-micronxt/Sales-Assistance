"""Base controller for versioned, workflow-controlled configuration."""

from __future__ import annotations

import re

import frappe
from frappe import _
from frappe.model.document import Document

from mxt_ai_sales import versioning
from mxt_ai_sales.constants import (
	DRAFT,
	EDITOR_ROLES,
	IN_REVIEW,
	PUBLISHED,
	RETIRED,
	REVIEW_ROLES,
	STATUS_FIELD,
)
from mxt_ai_sales.engine.snapshot import content_hash

KEY_PATTERN = re.compile(r"^[a-z][a-z0-9_]{0,59}$")


def has_any_role(roles) -> bool:
	user = frappe.session.user
	return user == "Administrator" or bool(set(frappe.get_roles(user)) & set(roles))


def validate_key(value: str, label: str) -> str:
	value = (value or "").strip()
	if not KEY_PATTERN.match(value):
		frappe.throw(
			_("{0} '{1}' must start with a lowercase letter and use only a-z, 0-9 and _").format(label, value)
		)
	return value


class AISConfigDocument(Document):
	# Child fields only reviewers may change: {table_field: (child fields...)}.
	review_fields: dict[str, tuple[str, ...]] = {}
	# Link fields recorded in snapshots but not required to be published first.
	publish_exempt_links: tuple[str, ...] = ()

	def before_insert(self):
		# Every record starts as a Draft, whatever the caller sent.
		self.set(STATUS_FIELD, DRAFT)
		self.published_version = None

	def validate(self):
		self.guard_changes()
		self.validate_config()
		if self.is_leaving_draft():
			# Completeness is checked at Submit for Review and again at publish.
			missing = self.publish_requirements()
			if missing:
				frappe.throw(
					_("Complete these before review or publish:") + "<br>" + "<br>".join(missing),
					title=_("Not ready to publish"),
				)
		if self.is_being_published():
			# Fail before saving if anything this record points to is unpublished.
			versioning.collect_references(self, self.publish_exempt_links)

	def is_being_published(self) -> bool:
		before = None if self.is_new() else self.get_doc_before_save()
		return self.get(STATUS_FIELD) == PUBLISHED and (not before or before.get(STATUS_FIELD) != PUBLISHED)

	def is_leaving_draft(self) -> bool:
		status = self.get(STATUS_FIELD)
		if status not in (IN_REVIEW, PUBLISHED):
			return False
		before = None if self.is_new() else self.get_doc_before_save()
		return not before or before.get(STATUS_FIELD) in (None, "", DRAFT)

	def validate_config(self):
		"""Record-specific validation; override in subclasses."""

	def publish_requirements(self) -> list[str]:
		"""What must be filled in before review or publish; override in subclasses."""
		return []

	def reviewer_changes(self, before) -> list[str]:
		"""Describe changes that need a reviewer; override in subclasses."""
		return []

	# ------------------------------------------------------------------ guards
	def guard_changes(self):
		before = None if self.is_new() else self.get_doc_before_save()
		review_changes = self.reviewer_changes(before)
		if review_changes and not has_any_role(REVIEW_ROLES):
			frappe.throw(
				_("Only an AIS Reviewer or Administrator can make these changes:") + "<br>" + "<br>".join(review_changes),
				frappe.PermissionError,
			)
		if before is None:
			return

		old_status = before.get(STATUS_FIELD)
		if old_status in (PUBLISHED, RETIRED):
			if content_hash(versioning.doc_content(before)) != content_hash(versioning.doc_content(self)):
				frappe.throw(
					_("{0} records cannot be edited. Use the Revise action to create a new draft.").format(
						_(old_status)
					),
					title=_("Read-only"),
				)
			return

		editor_changed = content_hash(versioning.doc_content(before, self.review_fields)) != content_hash(
			versioning.doc_content(self, self.review_fields)
		)
		if editor_changed:
			if old_status != DRAFT:
				frappe.throw(_("Records in review cannot be edited. Reject it back to Draft first."))
			if not has_any_role(EDITOR_ROLES):
				frappe.throw(
					_("Only an AIS Campaign Manager or Administrator can edit configuration."),
					frappe.PermissionError,
				)
		if review_changes and old_status not in (DRAFT, IN_REVIEW):
			frappe.throw(_("Approvals can only change while the record is in Draft or In Review."))

	# ---------------------------------------------------------------- publish
	def on_update(self):
		before = self.get_doc_before_save()
		old = before.get(STATUS_FIELD) if before else None
		new = self.get(STATUS_FIELD)
		if new == PUBLISHED and old != PUBLISHED:
			versioning.publish(self, self.publish_exempt_links)
		elif new == RETIRED and old != RETIRED:
			versioning.retire(self)

	def on_trash(self):
		if self.published_version:
			frappe.throw(_("Published configuration cannot be deleted. Retire it instead."))
