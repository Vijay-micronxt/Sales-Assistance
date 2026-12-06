"""Communication policy merge: layers can only tighten, never loosen.

A policy is a plain dict::

	{
		"timezone": "Asia/Kolkata",
		"send_window": {"start": "09:00:00", "end": "18:00:00"},   # or None = inherit
		"send_days": ["Mon", "Tue", ...],                            # or None = inherit
		"approval_mode": "Every Message",                            # or None = inherit
		"channels": {                                                # or None/{} = inherit
			"Email": {"daily_cap": 40, "cooldown_hours": 72, "consent_basis": "Legitimate Interest"},
		},
		"disclosures": ["..."],
		"banned_claims": ["..."],
	}

``merge(base, overlay)`` returns the effective policy, or raises
:class:`PolicyLoosening` listing every way the overlay would relax the base.
Disclosures and banned claims are unions, so a layer can add but never remove.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from typing import Any

# Order matters: index 0 is the strictest.
APPROVAL_MODES: tuple[str, ...] = ("Every Message", "First Touch", "Auto Within Policy")
CONSENT_BASES: tuple[str, ...] = ("Explicit Opt-in", "Existing Customer", "Legitimate Interest")
WEEKDAYS: tuple[str, ...] = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")


class PolicyError(ValueError):
	def __init__(self, message: str, violations: Iterable[str] = ()):
		self.violations = list(violations) or [message]
		super().__init__(message if not violations else "; ".join(self.violations))


class PolicyLoosening(PolicyError):
	"""The overlay tries to relax something the base restricts."""


class InvalidPolicy(PolicyError):
	"""The policy itself is malformed (unknown mode, bad window, ...)."""


def _strictness(value: str, order: tuple[str, ...], label: str) -> int:
	if value not in order:
		raise InvalidPolicy(f"Unknown {label} '{value}'")
	return order.index(value)


def _seconds(value: Any) -> int:
	"""Parse 'HH:MM' or 'HH:MM:SS' into seconds since midnight."""
	parts = str(value).strip().split(":")
	if len(parts) not in (2, 3) or not all(p.isdigit() for p in parts):
		raise InvalidPolicy(f"Invalid time '{value}'")
	h, m = int(parts[0]), int(parts[1])
	s = int(parts[2]) if len(parts) == 3 else 0
	if not (0 <= h <= 24 and 0 <= m < 60 and 0 <= s < 60) or (h == 24 and (m or s)):
		raise InvalidPolicy(f"Invalid time '{value}'")
	return h * 3600 + m * 60 + s


def format_time(value: Any) -> str:
	"""Normalise 'H:MM', 'HH:MM' or 'HH:MM:SS' to 'HH:MM:SS'. Raises InvalidPolicy."""
	seconds = _seconds(value)
	return f"{seconds // 3600:02d}:{seconds % 3600 // 60:02d}:{seconds % 60:02d}"


def validate_policy(policy: Mapping[str, Any]) -> None:
	"""Check a single policy layer for internal consistency."""
	errors: list[str] = []
	window = policy.get("send_window")
	if window:
		try:
			if _seconds(window["start"]) >= _seconds(window["end"]):
				errors.append("Send window start must be before end (overnight windows are not supported)")
		except (InvalidPolicy, KeyError) as e:
			errors.append(str(e) if isinstance(e, InvalidPolicy) else "Send window needs start and end")
	for day in policy.get("send_days") or ():
		if day not in WEEKDAYS:
			errors.append(f"Unknown weekday '{day}'")
	mode = policy.get("approval_mode")
	if mode and mode not in APPROVAL_MODES:
		errors.append(f"Unknown approval mode '{mode}'")
	for channel, rule in (policy.get("channels") or {}).items():
		cap = rule.get("daily_cap")
		if cap is not None and (not isinstance(cap, int) or cap < 0):
			errors.append(f"{channel}: daily cap must be a whole number of 0 or more")
		cooldown = rule.get("cooldown_hours")
		if cooldown is not None and (not isinstance(cooldown, (int, float)) or cooldown < 0):
			errors.append(f"{channel}: cooldown must be 0 or more hours")
		basis = rule.get("consent_basis")
		if basis is not None and basis not in CONSENT_BASES:
			errors.append(f"{channel}: unknown consent basis '{basis}'")
	if errors:
		raise InvalidPolicy("Invalid policy", errors)


def _union(a: Iterable[str] | None, b: Iterable[str] | None) -> list[str]:
	out: list[str] = []
	seen: set[str] = set()
	for item in list(a or ()) + list(b or ()):
		text = str(item).strip()
		key = text.casefold()
		if text and key not in seen:
			seen.add(key)
			out.append(text)
	return out


def merge(base: Mapping[str, Any], overlay: Mapping[str, Any]) -> dict:
	"""Apply ``overlay`` on top of ``base``. Raise if anything loosens."""
	validate_policy(base)
	validate_policy(overlay)
	violations: list[str] = []
	result: dict[str, Any] = {}

	# Timezone: comparing windows across zones is ambiguous, so it must match.
	base_tz, over_tz = base.get("timezone"), overlay.get("timezone")
	if base_tz and over_tz and base_tz != over_tz:
		violations.append(f"Timezone '{over_tz}' differs from base timezone '{base_tz}'")
	result["timezone"] = base_tz or over_tz

	# Send window: overlay must sit inside the base window.
	bw, ow = base.get("send_window"), overlay.get("send_window")
	if ow and bw:
		if _seconds(ow["start"]) < _seconds(bw["start"]) or _seconds(ow["end"]) > _seconds(bw["end"]):
			violations.append(
				f"Send window {ow['start']}-{ow['end']} is wider than base {bw['start']}-{bw['end']}"
			)
	result["send_window"] = dict(ow or bw) if (ow or bw) else None

	# Send days: subset only.
	bd, od = base.get("send_days"), overlay.get("send_days")
	if od and bd:
		extra = [d for d in od if d not in bd]
		if extra:
			violations.append(f"Send days add {', '.join(extra)}, not allowed by base")
	days = od or bd
	result["send_days"] = [d for d in WEEKDAYS if d in days] if days else None

	# Approval mode: equal or stricter.
	bm, om = base.get("approval_mode"), overlay.get("approval_mode")
	if bm and om and _strictness(om, APPROVAL_MODES, "approval mode") > _strictness(
		bm, APPROVAL_MODES, "approval mode"
	):
		violations.append(f"Approval mode '{om}' is looser than base '{bm}'")
	result["approval_mode"] = om or bm

	# Channels: subset; each limit equal or tighter.
	bc = base.get("channels") or {}
	oc = overlay.get("channels") or {}
	if not oc:
		result["channels"] = {k: dict(v) for k, v in bc.items()}
	else:
		channels: dict[str, dict] = {}
		for name, orule in oc.items():
			if name not in bc:
				violations.append(f"Channel '{name}' is not allowed by base")
				continue
			brule = bc[name]
			eff = dict(brule)
			cap_b, cap_o = brule.get("daily_cap"), orule.get("daily_cap")
			if cap_o is not None:
				if cap_b is not None and cap_o > cap_b:
					violations.append(f"{name}: daily cap {cap_o} is above base cap {cap_b}")
				eff["daily_cap"] = cap_o
			cd_b, cd_o = brule.get("cooldown_hours"), orule.get("cooldown_hours")
			if cd_o is not None:
				if cd_b is not None and cd_o < cd_b:
					violations.append(f"{name}: cooldown {cd_o}h is shorter than base {cd_b}h")
				eff["cooldown_hours"] = cd_o
			cb_b, cb_o = brule.get("consent_basis"), orule.get("consent_basis")
			if cb_o is not None:
				if cb_b is not None and _strictness(cb_o, CONSENT_BASES, "consent basis") > _strictness(
					cb_b, CONSENT_BASES, "consent basis"
				):
					violations.append(f"{name}: consent basis '{cb_o}' is weaker than base '{cb_b}'")
				eff["consent_basis"] = cb_o
			channels[name] = eff
		result["channels"] = channels

	result["disclosures"] = _union(base.get("disclosures"), overlay.get("disclosures"))
	result["banned_claims"] = _union(base.get("banned_claims"), overlay.get("banned_claims"))

	if violations:
		raise PolicyLoosening("Policy layer loosens its base", violations)
	return result


def normalize(policy: Mapping[str, Any]) -> dict:
	"""Return a root policy in the same shape ``merge`` produces."""
	validate_policy(policy)
	days = policy.get("send_days")
	window = policy.get("send_window")
	return {
		"timezone": policy.get("timezone"),
		"send_window": dict(window) if window else None,
		"send_days": [d for d in WEEKDAYS if d in days] if days else None,
		"approval_mode": policy.get("approval_mode"),
		"channels": {k: dict(v) for k, v in (policy.get("channels") or {}).items()},
		"disclosures": _union(policy.get("disclosures"), ()),
		"banned_claims": _union(policy.get("banned_claims"), ()),
	}


def merge_chain(layers: Iterable[Mapping[str, Any]]) -> dict:
	"""Merge layers from broadest (first) to narrowest (last)."""
	layers = list(layers)
	if not layers:
		return {}
	effective = normalize(layers[0])
	for layer in layers[1:]:
		effective = merge(effective, layer)
	return effective
