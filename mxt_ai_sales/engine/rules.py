"""Scoring rule evaluator.

Rules come from configuration records, so they are data, never code: each rule
names an attribute, one operator from the fixed list below, a value and a
weight. Nothing here evaluates Python, Jinja or regular expressions.

Missing attributes never raise. A rule on a missing attribute does not match
(except ``not_exists``) and the attribute is reported in ``missing``.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from typing import Any

OPERATORS: tuple[str, ...] = (
	"eq",
	"ne",
	"gt",
	"gte",
	"lt",
	"lte",
	"in",
	"not_in",
	"contains",
	"not_contains",
	"exists",
	"not_exists",
	"between",
)

NUMERIC_OPERATORS = frozenset({"gt", "gte", "lt", "lte", "between"})
LIST_OPERATORS = frozenset({"in", "not_in"})
PRESENCE_OPERATORS = frozenset({"exists", "not_exists"})


class RuleError(ValueError):
	"""Base class for invalid rule definitions."""


class UnknownOperator(RuleError):
	pass


class InvalidRuleValue(RuleError):
	pass


@dataclass(frozen=True)
class Rule:
	attribute_key: str
	operator: str
	value: Any
	weight: float


@dataclass
class Evaluation:
	score: float = 0.0
	max_score: float = 0.0
	matched: list[str] = field(default_factory=list)
	missing: list[str] = field(default_factory=list)
	invalid: list[str] = field(default_factory=list)

	def as_dict(self) -> dict:
		return {
			"score": self.score,
			"max_score": self.max_score,
			"matched": list(self.matched),
			"missing": list(self.missing),
			"invalid": list(self.invalid),
		}


def _to_number(value: Any) -> float | None:
	if isinstance(value, bool):
		return float(value)
	if isinstance(value, (int, float)):
		return float(value)
	if isinstance(value, str):
		try:
			return float(value.strip().replace(",", ""))
		except ValueError:
			return None
	return None


def _split_list(value: Any) -> tuple[str, ...]:
	if isinstance(value, (list, tuple, set)):
		items = [str(v).strip() for v in value]
	elif value is None:
		items = []
	else:
		items = [part.strip() for part in str(value).split(",")]
	return tuple(i for i in items if i)


def parse_rule(data: Mapping[str, Any]) -> Rule:
	"""Validate one rule definition and return a typed :class:`Rule`.

	Raises :class:`UnknownOperator` or :class:`InvalidRuleValue`.
	"""
	key = str(data.get("attribute_key") or "").strip()
	if not key:
		raise InvalidRuleValue("Rule has no attribute_key")

	operator = str(data.get("operator") or "").strip()
	if operator not in OPERATORS:
		raise UnknownOperator(f"Unknown operator '{operator}' for attribute '{key}'")

	weight = _to_number(data.get("weight", 0))
	if weight is None:
		raise InvalidRuleValue(f"Weight for '{key}' must be a number")

	raw = data.get("value")
	if operator in PRESENCE_OPERATORS:
		value: Any = None
	elif operator == "between":
		parts = _split_list(raw)
		nums = [_to_number(p) for p in parts]
		if len(nums) != 2 or any(n is None for n in nums):
			raise InvalidRuleValue(f"'between' on '{key}' needs two numbers, e.g. '10,50'")
		low, high = nums
		if low > high:
			raise InvalidRuleValue(f"'between' on '{key}': lower bound is above upper bound")
		value = (low, high)
	elif operator in NUMERIC_OPERATORS:
		num = _to_number(raw)
		if num is None:
			raise InvalidRuleValue(f"Operator '{operator}' on '{key}' needs a numeric value")
		value = num
	elif operator in LIST_OPERATORS:
		value = _split_list(raw)
		if not value:
			raise InvalidRuleValue(f"Operator '{operator}' on '{key}' needs a comma-separated list")
	else:
		if raw is None or str(raw).strip() == "":
			raise InvalidRuleValue(f"Operator '{operator}' on '{key}' needs a value")
		value = str(raw).strip()

	return Rule(attribute_key=key, operator=operator, value=value, weight=weight)


def _is_missing(value: Any) -> bool:
	if value is None:
		return True
	if isinstance(value, str) and value.strip() == "":
		return True
	if isinstance(value, (list, tuple, set, dict)) and len(value) == 0:
		return True
	return False


def _equal(attr: Any, expected: str) -> bool:
	a, b = _to_number(attr), _to_number(expected)
	if a is not None and b is not None:
		return a == b
	return str(attr).strip().casefold() == expected.casefold()


def _as_items(attr: Any) -> list[Any]:
	if isinstance(attr, (list, tuple, set)):
		return list(attr)
	return [attr]


class _NotComparable(Exception):
	pass


def _match(rule: Rule, attr: Any) -> bool:
	op = rule.operator
	if op == "exists":
		return True
	if op == "eq":
		return any(_equal(a, rule.value) for a in _as_items(attr))
	if op == "ne":
		return not any(_equal(a, rule.value) for a in _as_items(attr))
	if op in ("in", "not_in"):
		hit = any(_equal(a, opt) for a in _as_items(attr) for opt in rule.value)
		return hit if op == "in" else not hit
	if op in ("contains", "not_contains"):
		needle = rule.value.casefold()
		if isinstance(attr, (list, tuple, set)):
			hit = any(str(a).strip().casefold() == needle for a in attr)
		else:
			hit = needle in str(attr).casefold()
		return hit if op == "contains" else not hit

	num = _to_number(attr)
	if num is None:
		raise _NotComparable
	if op == "gt":
		return num > rule.value
	if op == "gte":
		return num >= rule.value
	if op == "lt":
		return num < rule.value
	if op == "lte":
		return num <= rule.value
	if op == "between":
		low, high = rule.value
		return low <= num <= high
	raise UnknownOperator(op)  # unreachable: parse_rule guards the list


def evaluate(rules: Iterable[Mapping[str, Any] | Rule], attributes: Mapping[str, Any]) -> Evaluation:
	"""Score ``attributes`` against ``rules``.

	Every rule is validated first; an unknown operator raises before any
	scoring happens, so a bad rule can never be silently skipped.
	"""
	parsed = [r if isinstance(r, Rule) else parse_rule(r) for r in rules]
	result = Evaluation()
	for rule in parsed:
		if rule.weight > 0:
			result.max_score += rule.weight
		attr = attributes.get(rule.attribute_key)
		if _is_missing(attr):
			if rule.attribute_key not in result.missing:
				result.missing.append(rule.attribute_key)
			if rule.operator == "not_exists":
				result.score += rule.weight
				result.matched.append(rule.attribute_key)
			continue
		if rule.operator == "not_exists":
			continue
		try:
			ok = _match(rule, attr)
		except _NotComparable:
			result.invalid.append(rule.attribute_key)
			continue
		if ok:
			result.score += rule.weight
			result.matched.append(rule.attribute_key)
	return result


def classify(score: float, qualify_threshold: float, nurture_threshold: float) -> str:
	"""Map a score to a band using the model's thresholds."""
	if nurture_threshold > qualify_threshold:
		raise InvalidRuleValue("Nurture threshold cannot be above qualify threshold")
	if score >= qualify_threshold:
		return "Qualified"
	if score >= nurture_threshold:
		return "Nurture"
	return "Not Qualified"
