"""Canonical snapshots and content hashes for published configuration."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Iterable, Mapping
from typing import Any

# Bookkeeping fields that are not part of a record's content.
SYSTEM_FIELDS = frozenset(
	{
		"owner",
		"creation",
		"modified",
		"modified_by",
		"docstatus",
		"idx",
		"parent",
		"parentfield",
		"parenttype",
		"doctype",
		"name",
		"_user_tags",
		"_comments",
		"_assign",
		"_liked_by",
		"_seen",
		"lft",
		"rgt",
		"old_parent",
		"amended_from",
		"__islocal",
		"__unsaved",
		"__last_sync_on",
	}
)


def clean(data: Any, exclude: Iterable[str] = (), keep_names: bool = False) -> Any:
	"""Drop system and excluded keys recursively; keep list order."""
	exclude = frozenset(exclude)
	if isinstance(data, Mapping):
		out = {}
		for key, value in data.items():
			if key in exclude:
				continue
			if key in SYSTEM_FIELDS and not (keep_names and key == "name"):
				continue
			out[key] = clean(value, exclude, keep_names)
		return out
	if isinstance(data, (list, tuple)):
		return [clean(v, exclude, keep_names) for v in data]
	return data


def canonical_json(data: Any) -> str:
	return json.dumps(data, sort_keys=True, separators=(",", ":"), ensure_ascii=False, default=str)


def content_hash(data: Any) -> str:
	return hashlib.sha256(canonical_json(data).encode("utf-8")).hexdigest()
