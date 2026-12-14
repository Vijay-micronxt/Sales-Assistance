"""Lead Discovery, without Frappe: what the AI is asked, what is accepted, and dedupe.

The research model lists businesses through ``record_businesses``; code keeps only
rows whose source page was really returned by a web search, cleans contact details
(general company mailboxes only, no names of people), drops repeats and matches
against existing records. The judge model then decides per business through
``judge_businesses``. Nothing here knows any industry: the target comes from records.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import asdict, dataclass, field

from mxt_ai_sales.engine.duplicates import name_similarity, normalize_name, normalize_phone
from mxt_ai_sales.engine.research import (
	JUDGE_ESTIMATE,
	VERDICTS,
	WEB_SEARCH_PRICE,
	_clean_value,
	_nullable,
	host_of,
	normalize_url,
)

PROMPT_VERSION = "lead-discovery-v1"
TOOL_NAME = "record_businesses"
JUDGE_TOOL_NAME = "judge_businesses"
REAL_BUSINESS = ("yes", "no", "unsure")
MIN_RESULTS, MAX_RESULTS = 5, 50

# Hosts that list many businesses. A page there can be a source, but it is not a
# business's own website, and it must never make two businesses look the same.
SHARED_HOSTS = frozenset(
	{
		"justdial.com", "indiamart.com", "dir.indiamart.com", "tradeindia.com", "sulekha.com",
		"facebook.com", "m.facebook.com", "instagram.com", "linkedin.com", "in.linkedin.com",
		"twitter.com", "x.com", "youtube.com", "google.com", "maps.google.com", "goo.gl",
		"g.co", "business.site", "wa.me", "api.whatsapp.com", "yellowpages.com", "yelp.com",
		"tripadvisor.com", "tripadvisor.in", "zomato.com", "swiggy.com", "magicpin.in",
		"wikipedia.org", "en.wikipedia.org", "linktr.ee", "blogspot.com", "wordpress.com",
	}
)

# First labels of brand dealer-locator and store-finder sites (dealers.brand.com).
# Such a site lists many dealers of one brand; it is never one dealer's own website.
LOCATOR_LABELS = frozenset(
	{
		"dealers", "dealer", "dealerlocator", "dealer-locator", "storelocator", "store-locator",
		"locator", "stores", "outlets", "branches", "find", "where-to-buy", "wheretobuy",
	}
)

# Rough cost of one run before tokens are known, in US$. The search model reads
# search results (mostly input tokens); the judge reads the whole batch once.
RUN_ESTIMATE = {"claude-haiku-5-5": 0.02, "claude-sonnet-5-5": 0.35, "claude-opus-5-5": 0.70}
JUDGE_PER_BUSINESS = {"claude-opus-5-5": 0.004, "claude-sonnet-5-5": 0.002, "claude-haiku-5-5": 0.0003}


def estimate_run(model: str, judge: str | None, searches: int, businesses: int) -> float:
	"""Expected US$ for one discovery run of ``businesses`` results."""
	cost = RUN_ESTIMATE.get(model, max(RUN_ESTIMATE.values())) + searches * WEB_SEARCH_PRICE
	if judge:
		per = JUDGE_PER_BUSINESS.get(judge, max(JUDGE_PER_BUSINESS.values()))
		cost += JUDGE_ESTIMATE.get(judge, 0.06) / 3 + businesses * per
	return round(cost, 2)


# ----------------------------------------------------------------- tools
def businesses_tool() -> dict:
	"""The tool the research model calls once with every business it found."""
	text = {"type": "string"}
	return {
		"name": TOOL_NAME,
		"description": (
			"Record the businesses you found. Call this exactly once, at the end. "
			"Only businesses you saw on a page returned by your web searches."
		),
		"strict": True,
		"input_schema": {
			"type": "object",
			"additionalProperties": False,
			"required": ["businesses", "notes"],
			"properties": {
				"businesses": {
					"type": "array",
					"items": {
						"type": "object",
						"additionalProperties": False,
						"required": [
							"name", "city", "state", "country", "website", "phone", "email",
							"description", "category", "source_url", "evidence",
						],
						"properties": {
							"name": {"type": "string", "description": "The business's trading name. Never a person's name alone."},
							"city": _nullable(text),
							"state": _nullable(text),
							"country": _nullable(text),
							"website": _nullable({"type": "string", "description": "The business's own website, not a directory page."}),
							"phone": _nullable({"type": "string", "description": "A business phone number shown publicly."}),
							"email": _nullable({"type": "string", "description": "Only a general mailbox such as info@ or sales@."}),
							"description": {"type": "string", "description": "What the business does, in one or two sentences."},
							"category": _nullable({"type": "string", "description": "One of the target categories given, or null."}),
							"source_url": {"type": "string", "description": "The search result page where you saw this business."},
							"evidence": {"type": "string", "description": "A short quote or fact from that page."},
						},
					},
				},
				"notes": {"type": "string", "description": "Anything the reviewer should know about this search."},
			},
		},
	}


def judge_tool() -> dict:
	"""The tool the judge model calls once with a decision for every business."""
	return {
		"name": JUDGE_TOOL_NAME,
		"description": "Record your decision for every business in the list. Call this exactly once.",
		"strict": True,
		"input_schema": {
			"type": "object",
			"additionalProperties": False,
			"required": ["decisions"],
			"properties": {
				"decisions": {
					"type": "array",
					"items": {
						"type": "object",
						"additionalProperties": False,
						"required": ["ref", "real_business", "fit", "category", "reason"],
						"properties": {
							"ref": {"type": "integer", "description": "The business's ref number from the list."},
							"real_business": {
								"type": "string",
								"enum": list(REAL_BUSINESS),
								"description": "Is this an operating business, not a directory, brand page, person or closed shop?",
							},
							"fit": {"type": "string", "enum": list(VERDICTS)},
							"category": _nullable({"type": "string", "description": "One of the target categories given, or null."}),
							"reason": {"type": "string"},
						},
					},
				},
			},
		},
	}


# ------------------------------------------------------------- prompts
SYSTEM_PROMPT = """You find businesses that could become sales prospects for a software company.
Use web search to find real, operating businesses that match the target and the places given.
Rules:
- Only list a business you saw on a page returned by your searches, and give that page as source_url.
- Prefer the business's own website, a business directory listing or a map listing as the source.
- Never list people. Do not give the names of owners or staff, and only give general mailboxes such as info@ or sales@.
- Skip brands' head offices, marketplaces, directories themselves, and businesses that look closed.
- Skip every business named in already_found.
- Quality matters more than quantity: list fewer businesses rather than guess.
When you are done, call record_businesses exactly once."""

JUDGE_PROMPT = """You check a list of businesses another model found on the web, for a software company's sales team.
For every business decide:
- real_business: yes if it is an operating business of its own; no if it is a directory, marketplace, brand head office, person, or closed; unsure if the evidence does not show it.
- fit: Strong, Possible, Weak or Unknown against the target described.
- category: one of the target categories, or null.
- reason: one short sentence a sales manager can read.
Judge only from the evidence given. Call judge_businesses exactly once with a decision for every ref."""


def search_prompt(target: dict, places: dict, keywords: str | None, count: int, already_found: Iterable[str] = ()) -> dict:
	"""The user message for the research model, as a JSON-ready dict."""
	return {
		"task": f"Find up to {count} businesses that match the target, in the places given.",
		"target": target,
		"places": {k: v for k, v in places.items() if v},
		"keywords": keywords or None,
		"already_found": list(already_found)[:100],
	}


def judge_prompt(target: dict, businesses: list[Business]) -> dict:
	return {
		"target": target,
		"businesses": [
			{
				"ref": i,
				"name": b.business_name,
				"city": b.city,
				"state": b.state,
				"website": b.website,
				"description": b.description,
				"category_suggested": b.category,
				"source_url": b.source_url,
				"evidence": b.evidence,
			}
			for i, b in enumerate(businesses, 1)
		],
	}


# ---------------------------------------------------------- validation
@dataclass
class Business:
	business_name: str
	city: str = ""
	state: str = ""
	country: str = ""
	website: str = ""
	phone: str = ""
	email: str = ""
	description: str = ""
	category: str = ""
	source_url: str = ""
	evidence: str = ""
	notes: list[str] = field(default_factory=list)
	real_business: str = ""
	fit_verdict: str = ""
	judge_reason: str = ""

	@property
	def fingerprints(self) -> list[str]:
		return fingerprints(self.business_name, self.city, self.website, self.phone)

	def as_dict(self) -> dict:
		out = asdict(self)
		out["notes"] = "\n".join(self.notes)
		return out


@dataclass
class Checked:
	kept: list[Business] = field(default_factory=list)
	dropped: list[str] = field(default_factory=list)


def _text(value, limit: int) -> str:
	return " ".join(str(value or "").split())[:limit]


def _norm_city(value: str | None) -> str:
	return " ".join((value or "").lower().split())


def own_website(url: str | None) -> str:
	"""A host that can be a business's own website: not a directory or social network."""
	host = host_of(url)
	if not host or "." not in host:
		return ""
	if host in SHARED_HOSTS or any(host.endswith("." + h) for h in SHARED_HOSTS):
		return ""
	if host.count(".") >= 2 and host.split(".", 1)[0] in LOCATOR_LABELS:
		return ""
	return host


def fingerprints(name: str | None, city: str | None, website: str | None, phone: str | None) -> list[str]:
	"""Keys that identify one business: name in a city, own website, phone."""
	out = []
	norm = normalize_name(name)
	if norm:
		out.append(f"name:{norm}|{_norm_city(city)}")
	host = own_website(website)
	if host:
		out.append(f"web:{host}")
	tail = normalize_phone(phone)
	if tail:
		out.append(f"phone:{tail}")
	return out


def check_businesses(rows: Iterable[dict], seen_urls: set[str], limit: int) -> Checked:
	"""Keep sourced, named, distinct businesses; clean or drop each contact detail."""
	checked = Checked()
	seen_hosts = {u.split("/", 1)[0] for u in seen_urls if u}
	taken: set[str] = set()
	for row in rows or []:
		name = _text(row.get("name"), 140)
		if not normalize_name(name):
			checked.dropped.append(f"{name or '(no name)'}: no usable business name")
			continue
		source = normalize_url(row.get("source_url"))
		if not source or source not in seen_urls:
			checked.dropped.append(f"{name}: source was not among the pages the AI actually saw")
			continue
		b = Business(
			business_name=name,
			city=_text(row.get("city"), 80),
			state=_text(row.get("state"), 80),
			country=_text(row.get("country"), 80),
			description=_text(row.get("description"), 500),
			category=_text(row.get("category"), 140),
			source_url=_text(row.get("source_url"), 500),
			evidence=_text(row.get("evidence"), 500),
		)
		for key, fieldname in (("website", "website"), ("phone", "phone"), ("email", "email_id")):
			raw = row.get(key)
			if not raw:
				continue
			if key == "website" and not own_website(raw):
				b.notes.append(f"Website {_text(raw, 100)} is a directory or social page, not the business's own site.")
				continue
			value, reason = _clean_value(fieldname, raw, seen_hosts)
			if reason:
				b.notes.append(f"{key.capitalize()} left out: {reason}.")
				continue
			setattr(b, key, value)
		keys = b.fingerprints
		if taken & set(keys):
			checked.dropped.append(f"{name}: listed twice")
			continue
		if len(checked.kept) >= limit:
			checked.dropped.append(f"{name}: more than the {limit} businesses asked for")
			continue
		taken.update(keys)
		checked.kept.append(b)
	return checked


# --------------------------------------------------------------- dedupe
@dataclass
class Known:
	doctype: str
	name: str
	label: str
	city: str


class KnownIndex:
	"""Existing Leads, Customers and discovered businesses, keyed for matching."""

	def __init__(self, name_threshold: float = 0.9):
		self.by_key: dict[str, Known] = {}
		self.by_city: dict[str, list[tuple[str, Known]]] = {}
		self.name_threshold = name_threshold

	def add(self, doctype: str, name: str, label: str | None, city: str | None = None,
			websites: Iterable[str | None] = (), phones: Iterable[str | None] = ()) -> None:
		known = Known(doctype, name, label or name, city or "")
		keys = fingerprints(label, city, None, None)
		keys += [f"web:{h}" for h in map(own_website, websites) if h]
		keys += [f"phone:{p}" for p in map(normalize_phone, phones) if p]
		for key in keys:
			self.by_key.setdefault(key, known)
		norm = normalize_name(label)
		if norm:
			self.by_city.setdefault(_norm_city(city), []).append((norm, known))

	def match(self, business: Business) -> tuple[Known, str] | None:
		"""The existing record this business probably is, and why."""
		reasons = {"name": "same name and city", "web": "same website", "phone": "same phone number"}
		for key in business.fingerprints:
			known = self.by_key.get(key)
			if known:
				return known, reasons[key.split(":", 1)[0]]
		norm = normalize_name(business.business_name)
		city = _norm_city(business.city)
		if norm and city:
			for other, known in self.by_city.get(city, []):
				if name_similarity(norm, other) >= self.name_threshold:
					return known, "similar name in the same city"
		return None


# --------------------------------------------------------------- judge
def apply_decisions(businesses: list[Business], judgement: dict, categories: Iterable[str] = ()) -> None:
	"""Copy the judge's decisions onto the businesses. A business without one stays unsure."""
	# The judge may change the case or spacing of a category name; match on a folded form.
	allowed = {" ".join(c.split()).casefold(): c for c in categories}

	def canonical(value) -> str:
		return allowed.get(" ".join(str(value or "").split()).casefold(), "")

	by_ref = {d.get("ref"): d for d in (judgement or {}).get("decisions") or []}
	for i, b in enumerate(businesses, 1):
		d = by_ref.get(i)
		if not d:
			b.real_business, b.fit_verdict = "unsure", "Unknown"
			b.judge_reason = "The judge gave no decision for this business."
			continue
		b.real_business = d.get("real_business") if d.get("real_business") in REAL_BUSINESS else "unsure"
		b.fit_verdict = d.get("fit") if d.get("fit") in VERDICTS else "Unknown"
		b.judge_reason = _text(d.get("reason"), 500)
		b.category = canonical(d.get("category")) or canonical(b.category)


def recommended(b: Business) -> bool:
	"""Whether the review screen pre-ticks this business."""
	return b.real_business == "yes" and b.fit_verdict in ("Strong", "Possible")
