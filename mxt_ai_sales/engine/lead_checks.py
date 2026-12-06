"""Deterministic data-quality checks for a single lead."""

from __future__ import annotations

import re
from collections.abc import Iterable

TEST_WORDS = re.compile(r"\b(test|testing|dummy|sample|demo lead|asdf|qwerty)\b", re.IGNORECASE)


def email_domain(email: str | None) -> str | None:
	email = (email or "").strip().lower()
	return email.rsplit("@", 1)[1] if "@" in email else None


def looks_random(text: str | None) -> bool:
	"""A long single token mixing upper and lower case, like generated spam names."""
	text = (text or "").strip()
	if " " in text or len(text) < 15 or not text.isalpha():
		return False
	upper = sum(c.isupper() for c in text)
	return upper >= 4 and upper < len(text) - 4


def placeholder_phone(phone: str | None) -> bool:
	digits = re.sub(r"\D", "", phone or "")
	return len(digits) >= 7 and len(set(digits[-10:])) <= 2


def spam_signals(names: Iterable[str | None], phones: Iterable[str | None]) -> list[str]:
	"""Reasons a record looks like a test or spam entry. Empty when it looks real."""
	reasons = []
	for name in names:
		if not name:
			continue
		if TEST_WORDS.search(name):
			reasons.append(f"Name contains a test word: {name}")
		if looks_random(name):
			reasons.append(f"Name looks randomly generated: {name}")
	for phone in phones:
		if placeholder_phone(phone):
			reasons.append(f"Placeholder phone number: {phone}")
	return list(dict.fromkeys(reasons))


def suggest_owner(candidates: Iterable[str | None], not_people: Iterable[str], default: str | None) -> str | None:
	"""First candidate who is a real person, else the default owner."""
	excluded = {u.strip().lower() for u in not_people if u}
	for user in candidates:
		if user and user.strip().lower() not in excluded:
			return user
	return default
