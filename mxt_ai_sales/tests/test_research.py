"""AI Lead Research on a site, with the Claude call replaced by a fake."""

from unittest.mock import patch

import frappe
from frappe.tests.utils import FrappeTestCase

from mxt_ai_sales import research
from mxt_ai_sales.tests.phase2_fixtures import lead as make_lead
from mxt_ai_sales.tests.phase2_fixtures import setup_users
from mxt_ai_sales.tests.utils import as_user, user

KEY1 = "sk-ant-test-first-key-0001"
KEY2 = "sk-ant-test-second-key-0002"
SOURCE = "https://www.res-example-co.in/contact"
PRIVATE = f"res-person-{frappe.generate_hash(length=6)}@private.example"


def lead(**fields):
	# Owned by someone, so these Leads do not fill the follow-up lists of other tests.
	fields.setdefault("lead_owner", user("reviewer"))
	return make_lead(**fields)


class Obj:
	def __init__(self, **kw):
		self.__dict__.update(kw)
		self._kw = kw

	def to_dict(self):
		def plain(v):
			if isinstance(v, Obj):
				return v.to_dict()
			return [plain(i) for i in v] if isinstance(v, list) else v

		return {k: plain(v) for k, v in self._kw.items()}


class APIError(Exception):
	def __init__(self, message, status_code):
		super().__init__(message)
		self.status_code = status_code


def response(blocks, stop="end_turn", searches=0, model="claude-opus-5-5"):
	usage = Obj(
		input_tokens=20_000,
		output_tokens=2_000,
		cache_creation_input_tokens=0,
		cache_read_input_tokens=0,
		server_tool_use=Obj(web_search_requests=searches),
	)
	return Obj(content=blocks, stop_reason=stop, usage=usage, model=model)


def search_block():
	return Obj(
		type="web_search_tool_result",
		tool_use_id="srv_1",
		content=[Obj(type="web_search_result", url=SOURCE, title="Contact us")],
	)


def findings(**overrides):
	data = {
		"match": "found",
		"matched_company": "Res Example Co Pvt Ltd",
		"summary": "Makes things.",
		"fields": [
			{"field": "website", "value": "res-example-co.in", "confidence": "High", "source_url": SOURCE, "evidence": "site"},
			{"field": "email_id", "value": "info@res-example-co.in", "confidence": "High", "source_url": SOURCE, "evidence": "mail"},
			{"field": "email_id", "value": "ravi.k@res-example-co.in", "confidence": "High", "source_url": SOURCE, "evidence": "x"},
			{"field": "city", "value": "Pune", "confidence": "Medium", "source_url": SOURCE, "evidence": "Pune office"},
			{"field": "state", "value": "Goa", "confidence": "High", "source_url": "https://invented.example/x", "evidence": "?"},
			{"field": "industry", "value": "No Such Industry Type", "confidence": "Low", "source_url": SOURCE, "evidence": "?"},
		],
		"candidates": [],
		"fit": {"industry": "Not a published industry", "category": None, "verdict": "Possible", "reasons": "Sizeable."},
	}
	data.update(overrides)
	return data


def tool_block(data):
	return Obj(type="tool_use", id="tu_1", name=research.TOOL_NAME, input=data)


def judgement(**overrides):
	data = {
		"same_company": "yes",
		"reason": "Name and city agree.",
		"fields": [],
		"fit": {"industry": None, "category": None, "verdict": "Possible", "reasons": "Sizeable."},
	}
	data.update(overrides)
	return data


def routed(research_fake, judge=None):
	"""Send research calls to ``research_fake`` and judge calls to a fake judge."""
	judged = []

	def call(key, **kwargs):
		if any(t.get("name") == research.JUDGE_TOOL_NAME for t in kwargs["tools"]):
			judged.append(kwargs)
			if isinstance(judge, Exception):
				raise judge
			block = Obj(type="tool_use", id="tu_j", name=research.JUDGE_TOOL_NAME, input=judge or judgement())
			return response([block], model=kwargs["model"])
		return research_fake(key, **kwargs)

	call.judged = judged
	return call


def set_models(
	research_model="Claude Haiku 5.5 (lowest cost)",
	judge="Claude Opus 5.5 (most accurate)",
	retry="No retry",
	when="Ask me first",
):
	settings = frappe.get_single(research.SETTINGS)
	settings.model, settings.judge_model, settings.retry_model = research_model, judge, retry
	settings.retry_when = when
	settings.save(ignore_permissions=True)


class TestResearch(FrappeTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		setup_users()
		settings = frappe.get_single(research.SETTINGS)
		settings.enabled = 1
		settings.daily_lead_limit = 1000
		settings.save(ignore_permissions=True)
		set_models()

	def test_model_names(self):
		# The settings page stores the model's name; the API gets its id.
		self.assertEqual(research.settings().model, "claude-haiku-5-5")
		self.assertEqual(research.settings().judge, "claude-opus-5-5")
		self.assertIsNone(research.settings().retry)
		self.assertEqual(research.model_id("Claude Sonnet 5.5 (balanced)"), "claude-sonnet-5-5")
		self.assertEqual(research.model_id("claude-sonnet-5-5"), "claude-sonnet-5-5")

	def test_haiku_and_free_skips(self):
		row = lead(lead_name="Res Haiku", company_name="Res Haiku Co")
		calls = []

		def fake(key, **kwargs):
			calls.append(kwargs)
			return response([search_block(), tool_block(findings(fields=[]))], searches=3, model="claude-haiku-5-5")

		name = self.queue(row)["queued"][0]
		with patch.object(research, "_create_message", side_effect=routed(fake)):
			research.process_queue()
		# Haiku has no server-side fallback, so none is asked for.
		self.assertEqual(calls[0]["model"], "claude-haiku-5-5")
		self.assertNotIn("betas", calls[0])
		self.assertNotIn("extra_body", calls[0])
		doc = frappe.get_doc(research.RESEARCH, name)
		# 20K in and 2K out at Haiku prices, plus 3 searches.
		self.assertAlmostEqual(doc.research_cost_usd, 0.002 + 0.001 + 0.03, places=4)
		self.assertGreater(doc.judge_cost_usd, 0)
		self.assertAlmostEqual(doc.cost_usd, doc.research_cost_usd + doc.judge_cost_usd, places=4)
		with as_user("manager"):
			research.reject_research(name)
		# Researched and closed recently: skipped without cost.
		self.assertEqual(self.queue(row), {"queued": [], "skipped": [row.name]})

		spam = lead(lead_name="Res Spam", company_name="Res Spam Co")
		frappe.get_doc(
			{
				"doctype": "AIS Lead Finding",
				"lead": spam.name,
				"finding_type": "Possible Test or Spam",
				"status": "Open",
				"detail": "test",
			}
		).insert(ignore_permissions=True)
		self.assertEqual(self.queue(spam), {"queued": [], "skipped": [spam.name]})

		# Nothing to search for: no company name and no website.
		nameless = lead(lead_name="Res Only A Person")
		self.assertEqual(self.queue(nameless), {"queued": [], "skipped": [nameless.name]})
		with as_user("manager"):
			panel = research.get_lead_ai(nameless.name)
		self.assertTrue(panel["needs_company"])
		self.assertFalse(panel["can_research"])
		site_only = lead(lead_name="Res Site Only", website="https://res-site-only.example")
		queued = self.queue(site_only)["queued"]
		self.assertEqual(len(queued), 1)
		with as_user("manager"):
			research.reject_research(queued[0])

	def test_judge_decides(self):
		rows = [lead(lead_name=f"Res Judge {i}", company_name=f"Res Judge Co {i}", phone="9999922222") for i in range(3)]
		verdicts = [
			judgement(fields=[{"field": "city", "decision": "reject", "reason": "Quote names another city."}]),
			judgement(same_company="no", reason="Different city and website."),
			judgement(same_company="unsure"),
		]
		names = self.queue(*rows)["queued"]
		for name, verdict in zip(names, verdicts):
			api = routed(lambda key, **kw: response([search_block(), tool_block(findings())], model="claude-haiku-5-5"), verdict)
			with patch.object(research, "_create_message", side_effect=api):
				research.process_queue(limit=1)
			# The judge never searches and never sees the Lead's phone.
			judge_call = api.judged[0]
			self.assertEqual(judge_call["model"], "claude-opus-5-5")
			self.assertEqual([t["name"] for t in judge_call["tools"]], [research.JUDGE_TOOL_NAME])
			self.assertNotIn("9999922222", judge_call["messages"][0]["content"])
			self.assertIn("other_businesses_with_similar_names", judge_call["messages"][0]["content"])

		kept = frappe.get_doc(research.RESEARCH, names[0])
		self.assertEqual(kept.same_company, "Yes")
		self.assertNotIn("city", [p.field for p in kept.proposals])
		self.assertIn("rejected by the judge", kept.dropped)
		self.assertGreater(kept.judge_cost_usd, 0)

		wrong = frappe.get_doc(research.RESEARCH, names[1])
		self.assertEqual((wrong.status, wrong.same_company, len(wrong.proposals)), ("No Match", "No", 0))

		unsure = frappe.get_doc(research.RESEARCH, names[2])
		self.assertEqual(unsure.status, "Ready for Review")
		self.assertEqual({p.confidence for p in unsure.proposals}, {"Low"})

	def test_retry_runs_once(self):
		set_models(retry="Claude Sonnet 5.5 (balanced)", when="Retry automatically")
		try:
			stuck = lead(lead_name="Res Stuck", company_name="Res Stuck Co")
			models = []

			def ambiguous(key, **kw):
				models.append(kw["model"])
				return response([search_block(), tool_block(findings(match="ambiguous", fields=[]))], model=kw["model"])

			name = self.queue(stuck)["queued"][0]
			api = routed(ambiguous)
			with patch.object(research, "_create_message", side_effect=api):
				research.process_queue()
			doc = frappe.get_doc(research.RESEARCH, name)
			# Research once with Haiku, retry once with Sonnet, then stop. No judge without a match.
			self.assertEqual(models, ["claude-haiku-5-5", "claude-sonnet-5-5"])
			self.assertEqual((doc.retried, doc.status, doc.judge_cost_usd), (1, "Ready for Review", 0))
			self.assertEqual(api.judged, [])

			found_on_retry = lead(lead_name="Res Retry", company_name="Res Retry Co")
			answers = iter([findings(match="not_found", fields=[]), findings()])
			name = self.queue(found_on_retry)["queued"][0]
			api = routed(lambda key, **kw: response([search_block(), tool_block(next(answers))], model=kw["model"]))
			with patch.object(research, "_create_message", side_effect=api):
				research.process_queue()
			doc = frappe.get_doc(research.RESEARCH, name)
			self.assertEqual((doc.retried, doc.status, doc.same_company), (1, "Ready for Review", "Yes"))
			self.assertTrue(doc.proposals)
			self.assertEqual(len(api.judged), 1)
		finally:
			set_models()

	def test_manager_decides_retry(self):
		set_models(retry="Claude Sonnet 5.5 (balanced)")
		try:
			row = lead(lead_name="Res Ask", company_name="Res Ask Co")
			models = []
			answers = iter([findings(match="not_found", fields=[]), findings()])

			def fake(key, **kw):
				models.append(kw["model"])
				return response([search_block(), tool_block(next(answers))], model=kw["model"])

			name = self.queue(row)["queued"][0]
			with patch.object(research, "_create_message", side_effect=routed(fake)):
				research.process_queue()
			# Nothing is retried on its own; the manager is offered the retry with its cost.
			self.assertEqual(models, ["claude-haiku-5-5"])
			doc = frappe.get_doc(research.RESEARCH, name)
			self.assertEqual((doc.status, doc.retried), ("No Match", 0))
			first_cost = doc.cost_usd
			with as_user("manager"):
				offer = research.get_lead_ai(row.name)["research"]["retry"]
			self.assertIn("Sonnet", offer["label"])
			self.assertGreater(offer["cost"], 0)
			with as_user("sales"), self.assertRaises(frappe.PermissionError):
				research.retry_research(name)

			with as_user("manager"):
				research.retry_research(name)
			with patch.object(research, "_create_message", side_effect=routed(fake)):
				research.process_queue()
			self.assertEqual(models, ["claude-haiku-5-5", "claude-sonnet-5-5"])
			doc = frappe.get_doc(research.RESEARCH, name)
			self.assertEqual((doc.status, doc.retried, doc.retry_requested), ("Ready for Review", 1, 0))
			self.assertTrue(doc.proposals)
			# The retry's cost adds to the first run's, so the monthly total stays right.
			self.assertGreater(doc.research_cost_usd, first_cost)
			# Only once.
			with as_user("manager"):
				self.assertIsNone(research.get_lead_ai(row.name)["research"]["retry"])
				with self.assertRaises(frappe.ValidationError):
					research.retry_research(name)
		finally:
			set_models()

	def test_judge_failure_keeps_research(self):
		row = lead(lead_name="Res Judge Down", company_name="Res Judge Down Co")
		name = self.queue(row)["queued"][0]
		api = routed(lambda key, **kw: response([search_block(), tool_block(findings())]), APIError("overloaded", 529))
		with patch.object(research, "_create_message", side_effect=api):
			research.process_queue()
		doc = frappe.get_doc(research.RESEARCH, name)
		self.assertEqual(doc.status, "Ready for Review")
		self.assertIn("could not check", doc.judge_notes)
		self.assertTrue(doc.proposals)

	def test_results_on_lead_and_review(self):
		from mxt_ai_sales import lead_review

		row = lead(lead_name="Res Panel", company_name="Res Panel Co", phone="9999933333")
		frappe.get_doc(
			{"doctype": "AIS Lead Finding", "lead": row.name, "finding_type": "Missing Contact", "status": "Open", "detail": "d"}
		).insert(ignore_permissions=True)
		with as_user("manager"):
			before = lead_review.get_lead_review(search="Res Panel")["rows"][0]
		self.assertIsNone(before["ai"])
		self.assertTrue(before["can_research"])

		name = self.queue(row)["queued"][0]
		with patch.object(research, "_create_message", side_effect=routed(lambda key, **kw: response([search_block(), tool_block(findings())]))):
			research.process_queue()

		with as_user("manager"):
			panel = research.get_lead_ai(row.name)
			after = lead_review.get_lead_review(search="Res Panel")["rows"][0]
		self.assertTrue(panel["visible"] and panel["can_act"])
		self.assertEqual(panel["research"]["name"], name)
		self.assertEqual(panel["research"]["same_company"], "Yes")
		self.assertTrue(panel["research"]["proposals"])
		self.assertEqual([f.finding_type for f in panel["findings"]], ["Missing Contact"])
		self.assertFalse(panel["can_research"])  # waiting for review
		self.assertEqual((after["ai"]["status"], after["can_research"]), ("Ready for Review", False))
		self.assertGreater(after["ai"]["proposals"], 0)

		# Someone who cannot read the Lead gets nothing.
		with as_user("auditor"), self.assertRaises(frappe.PermissionError):
			research.get_lead_ai(row.name)
		# A salesperson sees neither research nor audit details, and no actions.
		with as_user("sales"):
			panel = research.get_lead_ai(row.name)
		self.assertEqual((panel["visible"], panel["research"], panel["findings"]), (False, None, []))

	def setUp(self):
		frappe.local.conf["claude_api_keys_ai_sales"] = [KEY1, KEY2]
		frappe.local.conf["ai_sales_monthly_cap_usd"] = 100000

	def tearDown(self):
		for key in ("claude_api_keys_ai_sales", "ai_sales_monthly_cap_usd"):
			frappe.local.conf.pop(key, None)
		frappe.set_user("Administrator")

	def queue(self, *leads):
		with as_user("manager"):
			return research.request_research([l.name for l in leads])

	def test_research_review_and_apply(self):
		row = lead(lead_name="Res Person", company_name="Res Example Co", phone="9999911111", email_id=PRIVATE)
		calls = []

		def fake(key, **kwargs):
			calls.append((key, kwargs))
			if len(calls) == 1:
				return response([search_block()], stop="pause_turn", searches=2)
			return response([tool_block(findings())])

		queued = self.queue(row)["queued"]
		with patch.object(research, "_create_message", side_effect=routed(fake)):
			research.process_queue()
		doc = frappe.get_doc(research.RESEARCH, queued[0])

		self.assertEqual(doc.status, "Ready for Review")
		# The prompt carries the company, not the Lead's phone, email or the keys.
		sent = calls[0][1]["messages"][0]["content"] + calls[0][1]["system"]
		# Namesakes are told apart by the Lead's other details, such as the contact person.
		self.assertIn("contact person", calls[0][1]["system"])
		self.assertIn("Res Example Co", sent)
		for secret in ("9999911111", PRIVATE, KEY1, KEY2):
			self.assertNotIn(secret, sent)
		# pause_turn continues the same conversation, without a new user message.
		self.assertEqual([m["role"] for m in calls[1][1]["messages"]], ["user", "assistant"])

		proposed = {p.field: p.proposed_value for p in doc.proposals}
		self.assertEqual(proposed.get("website"), "https://res-example-co.in")
		self.assertEqual(proposed.get("email_id"), "info@res-example-co.in")
		self.assertNotIn("state", proposed)  # its source was never seen
		self.assertIn("personal", doc.dropped)
		self.assertIsNone(doc.fit_industry)  # not a published industry
		self.assertEqual(doc.web_searches, 2)
		self.assertGreater(doc.cost_usd, 0)

		with as_user("sales"):
			with self.assertRaises(frappe.PermissionError):
				research.apply_research(doc.name, [p.name for p in doc.proposals])
		# ERPNext Lead emails are unique: one already in use is skipped, not an error.
		if not frappe.db.exists("Lead", {"email_id": "info@res-example-co.in"}):
			lead(lead_name="Res Holder", email_id="info@res-example-co.in")
		with as_user("manager"):
			result = research.apply_research(doc.name, [p.name for p in doc.proposals])
		skipped = " ".join(result["skipped"])
		self.assertIn("No Such Industry Type", skipped)
		self.assertIn("already uses", skipped)
		updated = frappe.get_doc("Lead", row.name)
		self.assertEqual(updated.website, "https://res-example-co.in")
		self.assertEqual(updated.city, "Pune")
		self.assertEqual(updated.phone, "9999911111")
		self.assertTrue(frappe.db.exists("Comment", {"reference_name": row.name, "content": ["like", f"%{doc.name}%"]}))
		self.assertEqual(frappe.db.get_value(research.RESEARCH, doc.name, "status"), "Applied")
		with as_user("manager"), self.assertRaises(frappe.ValidationError):
			research.apply_research(doc.name, [])

	def test_ambiguous_and_not_found_propose_nothing(self):
		a = lead(lead_name="Res Ambiguous", company_name="Res Common Name")
		b = lead(lead_name="Res Nowhere", company_name="Res Nowhere Co")
		answers = [
			findings(match="ambiguous", candidates=[{"name": "Res One", "city": "Pune", "website": None, "note": "n"}]),
			findings(match="not_found", fields=[]),
		]
		self.queue(a, b)
		with patch.object(research, "_create_message", side_effect=routed(lambda key, **kw: response([search_block(), tool_block(answers.pop(0))]))):
			research.process_queue()
		ra = frappe.get_last_doc(research.RESEARCH, {"lead": a.name})
		rb = frappe.get_last_doc(research.RESEARCH, {"lead": b.name})
		self.assertEqual((ra.status, len(ra.proposals)), ("Ready for Review", 0))
		self.assertIn("Res One", ra.candidates)
		self.assertEqual(rb.status, "No Match")

	def test_key_failover_and_errors_hide_keys(self):
		row = lead(lead_name="Res Keys", company_name="Res Keys Co")
		used = []

		def fake(key, **kwargs):
			used.append(key)
			if key == KEY1:
				raise APIError(f"invalid x-api-key {KEY1}", 401)
			raise APIError(f"server error for {KEY2} and sk-ant-other-secret", 500)

		self.queue(row)
		with patch.object(research, "_create_message", side_effect=routed(fake)):
			research.process_queue()
		doc = frappe.get_last_doc(research.RESEARCH, {"lead": row.name})
		self.assertEqual(used, [KEY1, KEY2])
		self.assertEqual(doc.status, "Failed")
		for secret in (KEY1, KEY2, "sk-ant-other-secret"):
			self.assertNotIn(secret, doc.error)
		self.assertNotIn(KEY1, frappe.as_json(research.get_status()))

	def test_refusal_and_missing_findings_fail(self):
		row = lead(lead_name="Res Refuse", company_name="Res Refuse Co")
		self.queue(row)
		with patch.object(research, "_create_message", side_effect=routed(lambda key, **kw: response([], stop="refusal"))):
			research.process_queue()
		self.assertEqual(frappe.get_last_doc(research.RESEARCH, {"lead": row.name}).status, "Failed")

		other = lead(lead_name="Res Silent", company_name="Res Silent Co")
		self.queue(other)
		with patch.object(research, "_create_message", side_effect=routed(lambda key, **kw: response([Obj(type="text", text="hm")]))):
			research.process_queue()
		doc = frappe.get_last_doc(research.RESEARCH, {"lead": other.name})
		self.assertEqual(doc.status, "Failed")
		self.assertGreater(doc.cost_usd, 0)  # spend is recorded even when the run fails

	def test_cap_and_limits(self):
		row = lead(lead_name="Res Cap", company_name="Res Cap Co")
		spent = research.spent_this_month()
		frappe.local.conf["ai_sales_monthly_cap_usd"] = spent + 0.05
		with as_user("manager"), self.assertRaises(frappe.ValidationError):
			research.request_research([row.name])

		# Queued while there was budget, then the cap is lowered: the job holds the rest.
		frappe.local.conf["ai_sales_monthly_cap_usd"] = spent + 100
		name = self.queue(row)["queued"][0]
		frappe.local.conf["ai_sales_monthly_cap_usd"] = spent + 0.05
		with patch.object(research, "_create_message", side_effect=AssertionError("must not call")):
			research.process_queue()
		self.assertEqual(frappe.db.get_value(research.RESEARCH, name, "status"), "On Hold")

		# Requesting again re-queues the held record instead of adding another.
		frappe.local.conf["ai_sales_monthly_cap_usd"] = spent + 100
		self.assertEqual(self.queue(row)["queued"], [name])
		# A Lead with open research is skipped.
		self.assertEqual(self.queue(row)["skipped"], [row.name])
		with as_user("manager"):
			research.reject_research(name)

		settings = frappe.get_single(research.SETTINGS)
		settings.daily_lead_limit = 1
		settings.save(ignore_permissions=True)
		try:
			extra = lead(lead_name="Res Limit", company_name="Res Limit Co")
			with as_user("manager"), self.assertRaises(frappe.ValidationError):
				research.request_research([extra.name])
		finally:
			settings.daily_lead_limit = 1000
			settings.save(ignore_permissions=True)

	def test_discovery_settings(self):
		# Discovery shares the settings page and the monthly budget with research.
		conf = research.settings()
		self.assertEqual((conf.businesses_per_run, conf.discovery_searches, conf.discovery_runs_per_day), (20, 5, 5))
		self.assertIn(research.RESEARCH, research.COST_DOCTYPES)
		self.assertIn(research.DISCOVERY, research.COST_DOCTYPES)
		settings = frappe.get_single(research.SETTINGS)
		for field, bad in (("businesses_per_run", 60), ("businesses_per_run", 2), ("discovery_searches", 0), ("discovery_runs_per_day", 0)):
			doc = frappe.get_single(research.SETTINGS)
			doc.set(field, bad)
			with self.assertRaises(frappe.ValidationError, msg=field):
				doc.save(ignore_permissions=True)
		self.assertEqual(frappe.get_single(research.SETTINGS).businesses_per_run, settings.businesses_per_run)

	def test_permissions_and_switches(self):
		row = lead(lead_name="Res Perm", company_name="Res Perm Co")
		for key in ("sales", "auditor", "reviewer"):
			with as_user(key), self.assertRaises(frappe.PermissionError):
				research.request_research([row.name])
		with as_user("auditor"):
			self.assertTrue(frappe.has_permission(research.RESEARCH, "read"))
			self.assertFalse(frappe.has_permission(research.RESEARCH, "write"))
		with as_user("sales"):
			self.assertFalse(frappe.has_permission(research.RESEARCH, "read"))

		frappe.local.conf.pop("claude_api_keys_ai_sales")
		frappe.local.conf["claude_api_keys"] = "sk-ant-shared-a, sk-ant-shared-b"
		try:
			keys, source = research.api_keys()
			self.assertEqual(keys, ["sk-ant-shared-a", "sk-ant-shared-b"])
			self.assertEqual(source, "site")
		finally:
			frappe.local.conf.pop("claude_api_keys")
		# The settings page lists every provider with keys, without the keys.
		frappe.local.conf["enable_ai_assistant"] = {"deepseek_api_keys": ["sk-deepseek-secret"]}
		try:
			providers = {p["code"]: p for p in research._providers()}
			self.assertTrue(providers["deepseek"]["has_keys"])
			self.assertFalse(providers["deepseek"]["used_for_research"])
			self.assertFalse(providers["gemini"]["has_keys"])
			self.assertTrue(providers["claude"]["used_for_research"])
			self.assertNotIn("sk-deepseek-secret", frappe.as_json(research._providers()))
		finally:
			frappe.local.conf.pop("enable_ai_assistant")
		# The ERPNext AI assistant app nests its keys.
		frappe.local.conf["enable_ai_assistant"] = {"ai_provider_chat": "x", "claude_api_keys": ["sk-ant-nested-a"]}
		try:
			keys, source = research.api_keys()
			self.assertEqual(keys, ["sk-ant-nested-a"])
			self.assertEqual(source, "assistant")
		finally:
			frappe.local.conf.pop("enable_ai_assistant")
		if not research.api_keys()[0]:
			with as_user("manager"), self.assertRaises(frappe.ValidationError):
				research.request_research([row.name])

		frappe.db.set_single_value(research.SETTINGS, "enabled", 0)
		frappe.local.conf["claude_api_keys_ai_sales"] = [KEY1]
		try:
			with as_user("manager"), self.assertRaises(frappe.ValidationError):
				research.request_research([row.name])
		finally:
			frappe.db.set_single_value(research.SETTINGS, "enabled", 1)
