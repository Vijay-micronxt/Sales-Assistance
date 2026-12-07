"""Lead research: the answer format, validation of what the AI proposes, and cost.

Pure Python (no frappe), so it is tested without a site. The AI's answer is
treated as untrusted input: every value needs a source the AI actually saw,
personal email addresses are refused, and select values must be valid.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from urllib.parse import urlsplit

PROMPT_VERSION = "lead-research-v1"

MODELS = {
	# The names are the options of AIS AI Settings' model field; keep them in step.
	"claude-haiku-5-5": "Claude Haiku 5.5 (lowest cost)",
	"claude-sonnet-5-5": "Claude Sonnet 5.5 (balanced)",
	"claude-opus-5-5": "Claude Opus 5.5 (most accurate)",
}
DEFAULT_MODEL = "claude-haiku-5-5"
# Models that can hand a refused request to another model on Anthropic's side.
FALLBACK_MODELS = ("claude-opus-5-5", "claude-sonnet-5-5")

# US$ per million tokens, and per web search. List prices; a site can override
# them with "ai_sales_prices" in site config if Anthropic's prices change.
# Haiku charges more for a request whose prompt is over 100K tokens.
PRICES = {
	"claude-opus-5-5": {"input": 4.0, "output": 20.0, "cache_write": 5.0, "cache_read": 0.20},
	"claude-sonnet-5-5": {"input": 2.0, "output": 10.0, "cache_write": 2.5, "cache_read": 0.10},
	"claude-haiku-5-5": {
		"input": 0.10,
		"output": 0.50,
		"cache_write": 0.125,
		"cache_read": 0.01,
		"long_prompt": 100_000,
		"long": {"input": 0.50, "output": 2.50, "cache_write": 0.625, "cache_read": 0.05},
	},
}
WEB_SEARCH_PRICE = 0.01  # US$10 per 1,000 searches
# Held back from the budget before each Lead, so one call cannot overshoot the cap by much.
ESTIMATE_PER_LEAD = {"claude-opus-5-5": 0.30, "claude-sonnet-5-5": 0.15, "claude-haiku-5-5": 0.06}
# The judge reads a few thousand tokens and never searches, so it costs far less per Lead.
JUDGE_ESTIMATE = {"claude-opus-5-5": 0.06, "claude-sonnet-5-5": 0.03, "claude-haiku-5-5": 0.005}
# Share of Leads expected to need the one retry, for the cost estimate shown before queuing.
RETRY_SHARE = 0.25
DEFAULT_JUDGE = "claude-opus-5-5"
DEFAULT_RETRY = "claude-sonnet-5-5"

# Lead fields the AI may propose, with their labels.
PROPOSABLE = {
	"company_name": "Organization Name",
	"website": "Website",
	"phone": "Company Phone",
	"email_id": "Company Email",
	"city": "City",
	"state": "State",
	"country": "Country",
	"industry": "Industry",
	"no_of_employees": "No. of Employees",
}
EMPLOYEE_BANDS = ("1-10", "11-50", "51-200", "201-500", "501-1000", "1000+")
# Only general company mailboxes; never a person's address.
GENERIC_MAILBOXES = (
	"info", "sales", "contact", "contactus", "enquiry", "enquiries", "inquiry", "hello",
	"office", "support", "admin", "mail", "care", "customercare", "marketing", "business",
)
CONFIDENCE = ("High", "Medium", "Low")
CONFIDENCE_RANK = {c: i for i, c in enumerate(CONFIDENCE)}
VERDICTS = ("Strong", "Possible", "Weak", "Unknown")
TOOL_NAME = "record_findings"
JUDGE_TOOL_NAME = "record_judgement"
SAME_COMPANY = ("yes", "no", "unsure")


def _nullable(schema: dict) -> dict:
	return {"anyOf": [schema, {"type": "null"}]}


def findings_tool() -> dict:
	"""The tool the AI calls once with its findings. ``strict`` keeps the input schema-valid."""
	return {
		"name": TOOL_NAME,
		"description": (
			"Record what you found about the company. Call this exactly once, after searching. "
			"Every field value must come from a page you saw in your search results, and its "
			"source_url must be that page's URL."
		),
		"strict": True,
		"input_schema": {
			"type": "object",
			"additionalProperties": False,
			"required": ["match", "matched_company", "summary", "fields", "candidates", "fit"],
			"properties": {
				"match": {
					"type": "string",
					"enum": ["found", "ambiguous", "not_found"],
					"description": "found: one company clearly matches. ambiguous: several could. not_found: none.",
				},
				"matched_company": _nullable({"type": "string"}),
				"summary": _nullable({"type": "string", "description": "Two sentences on what the company does."}),
				"fields": {
					"type": "array",
					"items": {
						"type": "object",
						"additionalProperties": False,
						"required": ["field", "value", "confidence", "source_url", "evidence"],
						"properties": {
							"field": {"type": "string", "enum": list(PROPOSABLE)},
							"value": {"type": "string"},
							"confidence": {"type": "string", "enum": list(CONFIDENCE)},
							"source_url": {"type": "string"},
							"evidence": {"type": "string", "description": "A short quote from the source."},
						},
					},
				},
				"candidates": {
					"type": "array",
					"description": "When ambiguous: the companies that could match.",
					"items": {
						"type": "object",
						"additionalProperties": False,
						"required": ["name", "city", "website", "note"],
						"properties": {
							"name": {"type": "string"},
							"city": _nullable({"type": "string"}),
							"website": _nullable({"type": "string"}),
							"note": {"type": "string"},
						},
					},
				},
				"fit": _fit_schema(),
			},
		},
	}


def _fit_schema() -> dict:
	return {
		"type": "object",
		"additionalProperties": False,
		"required": ["industry", "category", "verdict", "reasons"],
		"properties": {
			"industry": _nullable({"type": "string", "description": "Exactly one of the target industry names given, or null."}),
			"category": _nullable({"type": "string"}),
			"verdict": {"type": "string", "enum": list(VERDICTS)},
			"reasons": {"type": "string"},
		},
	}


def judge_tool() -> dict:
	"""The tool the judge model calls once with its decisions."""
	return {
		"name": JUDGE_TOOL_NAME,
		"description": "Record your decisions about the research. Call this exactly once.",
		"strict": True,
		"input_schema": {
			"type": "object",
			"additionalProperties": False,
			"required": ["same_company", "reason", "fields", "fit"],
			"properties": {
				"same_company": {
					"type": "string",
					"enum": list(SAME_COMPANY),
					"description": "Is the researched company the one the Lead refers to?",
				},
				"reason": {"type": "string"},
				"fields": {
					"type": "array",
					"items": {
						"type": "object",
						"additionalProperties": False,
						"required": ["field", "decision", "reason"],
						"properties": {
							"field": {"type": "string", "enum": list(PROPOSABLE)},
							"decision": {"type": "string", "enum": ["keep", "reject"]},
							"reason": {"type": "string"},
						},
					},
				},
				"fit": _fit_schema(),
			},
		},
	}


def apply_judgement(kept: list, judgement: dict) -> tuple[list, list[str]]:
	"""(proposals still kept, notes on what the judge removed). Unclear means low confidence."""
	same = judgement.get("same_company")
	reason = judgement.get("reason") or ""
	if same == "no":
		return [], [f"Judge: not the same company as the Lead. {reason}".strip()]
	decisions = {d.get("field"): d for d in judgement.get("fields") or []}
	out, dropped = [], []
	for p in kept:
		decision = decisions.get(p.field) or {}
		if decision.get("decision") == "reject":
			dropped.append(f"{p.label}: rejected by the judge. {decision.get('reason') or ''}".strip())
			continue
		if same != "yes":
			p.confidence = "Low"
		out.append(p)
	return out, dropped


# ------------------------------------------------------------------ URLs
URL_PATTERN = re.compile(r"https?://[^\s\"'<>)\]]+")


def normalize_url(url: str | None) -> str:
	"""Host and path, lower case, without scheme, www, query, fragment or trailing slash."""
	if not url:
		return ""
	url = url.strip()
	if "://" not in url:
		url = "https://" + url
	parts = urlsplit(url)
	host = (parts.hostname or "").lower()
	if host.startswith("www."):
		host = host[4:]
	path = parts.path.rstrip("/")
	return f"{host}{path}"


def host_of(url: str | None) -> str:
	return normalize_url(url).split("/", 1)[0]


def collect_urls(value, out: set[str] | None = None) -> set[str]:
	"""Every URL anywhere in the response blocks (search results, filtered results, text)."""
	out = set() if out is None else out
	if isinstance(value, dict):
		for key, item in value.items():
			if key == "url" and isinstance(item, str):
				out.add(normalize_url(item))
			else:
				collect_urls(item, out)
	elif isinstance(value, (list, tuple)):
		for item in value:
			collect_urls(item, out)
	elif isinstance(value, str):
		for match in URL_PATTERN.findall(value):
			out.add(normalize_url(match.rstrip(".,;")))
	return out


# ------------------------------------------------------------ validation
@dataclass
class Proposal:
	field: str
	label: str
	current_value: str
	proposed_value: str
	confidence: str
	source_url: str
	evidence: str


@dataclass
class Review:
	kept: list[Proposal] = field(default_factory=list)
	dropped: list[str] = field(default_factory=list)


def _digits(value: str) -> str:
	return re.sub(r"\D", "", value or "")


def _clean_value(name: str, value: str, seen_hosts: set[str]) -> tuple[str | None, str | None]:
	"""Return (clean value, None) or (None, reason it was refused)."""
	value = " ".join((value or "").split())
	if not value:
		return None, "empty"
	if name == "website":
		host = host_of(value)
		if "." not in host:
			return None, "not a web address"
		if host not in seen_hosts:
			return None, "website not seen in the search results"
		return f"https://{host}", None
	if name == "email_id":
		if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[a-zA-Z]{2,}", value):
			return None, "not an email address"
		mailbox = value.split("@")[0].lower()
		if mailbox not in GENERIC_MAILBOXES:
			return None, "looks like a personal address; only general company mailboxes are allowed"
		return value.lower(), None
	if name == "phone":
		if not re.fullmatch(r"[+()\d\s.-]+", value) or len(_digits(value)) < 8:
			return None, "not a phone number"
		return value, None
	if name == "no_of_employees":
		if value not in EMPLOYEE_BANDS:
			return None, f"must be one of {', '.join(EMPLOYEE_BANDS)}"
		return value, None
	return value[:140], None


def _same(a: str | None, b: str | None, name: str) -> bool:
	if name == "phone":
		return bool(a) and _digits(a)[-10:] == _digits(b)[-10:]
	if name == "website":
		return bool(a) and host_of(a) == host_of(b)
	return (a or "").strip().lower() == (b or "").strip().lower()


def review_findings(findings: dict, seen_urls: set[str], current: dict) -> Review:
	"""Keep only sourced, valid, new values; one per field, the most confident."""
	review = Review()
	seen_hosts = {u.split("/", 1)[0] for u in seen_urls if u}
	best: dict[str, Proposal] = {}
	for item in findings.get("fields") or []:
		name = item.get("field")
		label = PROPOSABLE.get(name)
		if not label:
			review.dropped.append(f"{name}: not a field the AI may fill")
			continue
		source = normalize_url(item.get("source_url"))
		if not source or source not in seen_urls:
			review.dropped.append(f"{label}: source was not among the pages the AI actually saw")
			continue
		value, reason = _clean_value(name, item.get("value"), seen_hosts)
		if reason:
			review.dropped.append(f"{label}: {reason}")
			continue
		existing = current.get(name)
		if name == "company_name" and existing:
			continue  # never rename an organization that already has a name
		if _same(existing, value, name):
			continue
		confidence = item.get("confidence") if item.get("confidence") in CONFIDENCE else "Low"
		proposal = Proposal(
			name, label, existing or "", value, confidence, item.get("source_url") or "", (item.get("evidence") or "")[:500]
		)
		if name not in best or CONFIDENCE_RANK[confidence] < CONFIDENCE_RANK[best[name].confidence]:
			best[name] = proposal
	review.kept = [best[name] for name in PROPOSABLE if name in best]
	return review


# ------------------------------------------------------------------ cost
def usage_cost(model: str, usage: dict, prices: dict | None = None) -> float:
	"""US$ for one response's usage. Unknown models are priced as the dearest known one."""
	table = prices or PRICES
	price = table.get(model) or max(table.values(), key=lambda p: p["output"])
	prompt = (
		usage.get("input_tokens", 0) + usage.get("cache_creation_input_tokens", 0) + usage.get("cache_read_input_tokens", 0)
	)
	if price.get("long") and prompt > price.get("long_prompt", 0):
		price = {**price, **price["long"]}
	million = 1_000_000
	cost = (
		usage.get("input_tokens", 0) * price["input"]
		+ usage.get("output_tokens", 0) * price["output"]
		+ usage.get("cache_creation_input_tokens", 0) * price["cache_write"]
		+ usage.get("cache_read_input_tokens", 0) * price["cache_read"]
	) / million
	return round(cost + usage.get("web_search_requests", 0) * WEB_SEARCH_PRICE, 4)


def add_usage(total: dict, usage: dict) -> dict:
	for key, value in usage.items():
		total[key] = total.get(key, 0) + (value or 0)
	return total
