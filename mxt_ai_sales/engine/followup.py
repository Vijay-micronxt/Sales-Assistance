"""Rank and cap follow-up items so each person gets a short, ordered list."""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass

# Fixed reason codes. Their wording and priority live in configuration.
REASONS: tuple[str, ...] = (
	"next_action_due",
	"overdue_todo",
	"new_lead_uncontacted",
	"stale_lead",
	"qualified_no_opportunity",
	"opportunity_overdue",
	"quotation_no_followup",
	"lead_unassigned",
)


@dataclass(frozen=True)
class Candidate:
	user: str
	reason: str
	reference_doctype: str
	reference_name: str
	detail: str
	age_days: int = 0

	@property
	def key(self) -> tuple[str, str, str, str]:
		return (self.user, self.reason, self.reference_doctype, self.reference_name)


def build_lists(
	candidates: Iterable[Candidate],
	priorities: Mapping[str, int],
	max_per_user: int,
	suppressed: Iterable[tuple[str, str, str, str]] = (),
) -> dict[str, list[tuple[Candidate, int]]]:
	"""Return {user: [(candidate, priority), ...]} ordered and capped.

	Reasons missing from ``priorities`` are disabled. One record appears once
	per user, under its highest-priority reason. ``suppressed`` holds keys a
	person snoozed or dismissed.
	"""
	if max_per_user < 1:
		raise ValueError("Each person needs room for at least one item")
	blocked = set(suppressed)
	best: dict[tuple[str, str, str], tuple[Candidate, int]] = {}
	for c in candidates:
		if c.reason not in REASONS:
			raise ValueError(f"Unknown follow-up reason '{c.reason}'")
		if c.reason not in priorities or c.key in blocked:
			continue
		priority = int(priorities[c.reason])
		slot = (c.user, c.reference_doctype, c.reference_name)
		current = best.get(slot)
		if current is None or (priority, c.age_days) > (current[1], current[0].age_days):
			best[slot] = (c, priority)

	lists: dict[str, list[tuple[Candidate, int]]] = {}
	for c, priority in best.values():
		lists.setdefault(c.user, []).append((c, priority))
	for user, items in lists.items():
		items.sort(key=lambda item: (-item[1], -item[0].age_days, item[0].reference_name))
		lists[user] = items[:max_per_user]
	return lists
