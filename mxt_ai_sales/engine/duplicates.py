"""Find groups of records that probably describe the same prospect.

Matching is deterministic: exact email, the last 10 digits of a phone number,
or names that are equal or similar after normalisation. Every group carries
the reasons it was formed, so a person can judge it.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from difflib import SequenceMatcher

LEGAL_WORDS = frozenset(
	{"pvt", "private", "ltd", "limited", "llp", "inc", "co", "company", "corp", "corporation", "the", "and", "m/s", "ms"}
)


def normalize_email(value: str | None) -> str | None:
	value = (value or "").strip().lower()
	return value if "@" in value else None


def normalize_phone(value: str | None) -> str | None:
	digits = re.sub(r"\D", "", value or "")
	if len(digits) < 10:
		return None
	tail = digits[-10:]
	# Placeholders such as 9999999999 or 0000000000 identify nobody.
	if len(set(tail)) <= 2:
		return None
	return tail


def normalize_name(value: str | None) -> str | None:
	text = (value or "").lower()
	text = re.sub(r"[^a-z0-9]+", " ", text)
	words = [w for w in text.split() if w not in LEGAL_WORDS]
	# Trailing copy markers: "acme 1", "acme 2" are the same name.
	while words and words[-1].isdigit() and len(words[-1]) <= 2:
		words.pop()
	name = " ".join(words)
	return name if len(name) >= 3 else None


def name_similarity(a: str, b: str) -> float:
	return SequenceMatcher(None, a, b).ratio()


@dataclass
class Record:
	key: str
	names: tuple[str, ...] = ()
	emails: tuple[str, ...] = ()
	phones: tuple[str, ...] = ()


@dataclass
class Group:
	members: list[str]
	reasons: list[str] = field(default_factory=list)


def make_record(key: str, names: Iterable[str | None], emails: Iterable[str | None], phones: Iterable[str | None]) -> Record:
	return Record(
		key=key,
		names=tuple(dict.fromkeys(n for n in map(normalize_name, names) if n)),
		emails=tuple(dict.fromkeys(e for e in map(normalize_email, emails) if e)),
		phones=tuple(dict.fromkeys(p for p in map(normalize_phone, phones) if p)),
	)


class _UnionFind:
	def __init__(self, keys):
		self.parent = {k: k for k in keys}

	def find(self, k):
		while self.parent[k] != k:
			self.parent[k] = self.parent[self.parent[k]]
			k = self.parent[k]
		return k

	def union(self, a, b):
		ra, rb = self.find(a), self.find(b)
		if ra != rb:
			self.parent[max(ra, rb)] = min(ra, rb)


def find_groups(records: Iterable[Record], name_threshold: float = 0.85, ignore_emails: Iterable[str] = ()) -> list[Group]:
	"""Group records sharing an email, a phone, or a similar name.

	``ignore_emails`` lists addresses that must never link records, such as a
	shared inbox or a salesperson's own address.
	"""
	if not 0.5 <= name_threshold <= 1:
		raise ValueError("Name similarity threshold must be between 0.5 and 1")
	records = list(records)
	ignored = {e.lower() for e in ignore_emails}
	uf = _UnionFind([r.key for r in records])
	reasons: dict[tuple[str, str], str] = {}

	def link(a, b, why):
		uf.union(a, b)
		reasons.setdefault(tuple(sorted((a, b))), why)

	by_value: dict[tuple[str, str], list[str]] = {}
	for r in records:
		for e in r.emails:
			if e not in ignored:
				by_value.setdefault(("email", e), []).append(r.key)
		for p in r.phones:
			by_value.setdefault(("phone", p), []).append(r.key)
	for (kind, value), keys in by_value.items():
		for other in keys[1:]:
			link(keys[0], other, f"Same {kind}: {value}")

	for i, a in enumerate(records):
		for b in records[i + 1 :]:
			best = 0.0
			pair = ("", "")
			for na in a.names:
				for nb in b.names:
					score = 1.0 if na == nb else name_similarity(na, nb)
					if score > best:
						best, pair = score, (na, nb)
			if best >= name_threshold:
				why = (
					f"Same name: {pair[0]}"
					if best == 1.0
					else f"Similar names ({best:.0%}): {pair[0]} / {pair[1]}"
				)
				link(a.key, b.key, why)

	clusters: dict[str, list[str]] = {}
	for r in records:
		clusters.setdefault(uf.find(r.key), []).append(r.key)
	groups = []
	for members in clusters.values():
		if len(members) < 2:
			continue
		member_set = set(members)
		why = [w for (a, b), w in sorted(reasons.items()) if a in member_set and b in member_set]
		groups.append(Group(members=sorted(members), reasons=list(dict.fromkeys(why))))
	return sorted(groups, key=lambda g: g.members[0])


def pick_keeper(candidates: Mapping[str, Mapping]) -> str:
	"""Suggest the record to keep: furthest along, then most complete, then oldest.

	Each candidate maps to {"progress": int, "filled": int, "created": sortable}.
	"""
	return sorted(
		candidates,
		key=lambda k: (-candidates[k]["progress"], -candidates[k]["filled"], str(candidates[k]["created"]), k),
	)[0]
