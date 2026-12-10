"""Lead Discovery on a site, with Claude faked: records, permissions, budget and the pipeline."""

import json
from unittest.mock import patch

import frappe
from frappe.tests.utils import FrappeTestCase

from mxt_ai_sales import discovery, research
from mxt_ai_sales.engine import discovery as engine
from mxt_ai_sales.tests.phase2_fixtures import setup_users
from mxt_ai_sales.tests.test_research import APIError, Obj, lead, response, set_models
from mxt_ai_sales.tests.utils import as_user, fixture_pain_point, make, publish, user

SEARCH = discovery.SEARCH
BUSINESS = discovery.BUSINESS
KEY1, KEY2 = "sk-ant-test-disc-one", "sk-ant-test-disc-two"
INDUSTRY_NAME = "Test Discovery Shops"
CATEGORY_NAME = "Test Corner Shop"


def published_target() -> tuple[str, str]:
	"""A published industry with one published category, made from records only."""
	if not frappe.db.exists("AIS Industry Profile", INDUSTRY_NAME):
		industry = make(
			{
				"doctype": "AIS Industry Profile",
				"industry_name": INDUSTRY_NAME,
				"description": "Owner-run shops.",
				"attributes": [{"attribute_key": "outlets", "label": "Outlets", "data_type": "Int"}],
				"pain_points": [{"pain_point": fixture_pain_point()}],
			}
		)
		publish(industry)
	category = frappe.db.get_value("AIS Business Category", {"category_name": CATEGORY_NAME}, "name")
	if not category:
		doc = make({"doctype": "AIS Business Category", "category_name": CATEGORY_NAME, "industry": INDUSTRY_NAME, "guidance": "One outlet."})
		publish(doc)
		category = doc.name
	return INDUSTRY_NAME, category


def draft_industry() -> str:
	name = "Test Discovery Draft"
	if not frappe.db.exists("AIS Industry Profile", name):
		make({"doctype": "AIS Industry Profile", "industry_name": name, "attributes": []})
	return name


def make_search(**fields):
	data = {"doctype": SEARCH, "industry": published_target()[0], "country": "India", "cities": "Bhubaneswar", "max_results": 10}
	data.update(fields)
	return frappe.get_doc(data).insert(ignore_permissions=True)


PAGES = ["https://kalinga-mart.in/contact", "https://www.justdial.com/bhubaneswar/shops", "https://known-shop.in"]


def search_results():
	return Obj(
		type="web_search_tool_result",
		tool_use_id="srv_1",
		content=[Obj(type="web_search_result", url=u, title="page") for u in PAGES],
	)


def biz(name, **kw):
	row = {
		"name": name, "city": "Bhubaneswar", "state": "Odisha", "country": "India", "website": None, "phone": None,
		"email": None, "description": "A shop.", "category": None, "source_url": PAGES[1], "evidence": "Listed.",
	}
	row.update(kw)
	return row


def answer(rows, notes="Searched two directories."):
	return Obj(type="tool_use", id="tu_1", name=engine.TOOL_NAME, input={"businesses": rows, "notes": notes})


def decisions(*rows):
	return {"decisions": [{"ref": r, "real_business": real, "fit": fit, "category": CATEGORY_NAME, "reason": "Seen."} for r, real, fit in rows]}


def fake_claude(rows, judgement=None, judge_error=None, search_error=None):
	calls = {"search": [], "judge": []}

	def call(key, **kwargs):
		names = {t.get("name") for t in kwargs["tools"]}
		if engine.JUDGE_TOOL_NAME in names:
			calls["judge"].append(kwargs)
			if judge_error:
				raise judge_error
			block = Obj(type="tool_use", id="tu_j", name=engine.JUDGE_TOOL_NAME, input=judgement or {"decisions": []})
			return response([block], model=kwargs["model"])
		calls["search"].append(kwargs)
		if search_error:
			raise search_error
		return response([search_results(), answer(rows)], searches=4, model=kwargs["model"])

	call.calls = calls
	return call


class TestDiscovery(FrappeTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		setup_users()
		settings = frappe.get_single(research.SETTINGS)
		settings.enabled = 1
		settings.discovery_runs_per_day = 1000
		settings.save(ignore_permissions=True)
		set_models()  # Haiku searches, Opus judges
		published_target()

	def setUp(self):
		frappe.local.conf["claude_api_keys_ai_sales"] = [KEY1, KEY2]
		frappe.local.conf["ai_sales_monthly_cap_usd"] = 100000
		# Searches left queued by another test would run first.
		frappe.db.set_value(SEARCH, {"status": "Queued"}, "status", "Failed")

	def tearDown(self):
		for key in ("claude_api_keys_ai_sales", "ai_sales_monthly_cap_usd"):
			frappe.local.conf.pop(key, None)

	def start(self, **kw):
		args = {"industry": INDUSTRY_NAME, "country": "India", "cities": "Bhubaneswar", "max_results": 10}
		args.update(kw)
		with as_user("manager"):
			return discovery.start_discovery(**args)

	def run_with(self, fake):
		with patch.object(research, "_create_message", side_effect=fake):
			discovery.process_queue()

	# ------------------------------------------------------------ records
	def test_records_and_names(self):
		search = make_search()
		self.assertTrue(search.name.startswith("AIS-DSC-"))
		self.assertEqual(search.status, "Queued")
		business = frappe.get_doc(
			{"doctype": BUSINESS, "search": search.name, "business_name": "Test Store", "city": "Bhubaneswar"}
		).insert(ignore_permissions=True)
		self.assertTrue(business.name.startswith("AIS-DSB-"))
		self.assertEqual(business.status, "New")
		search.db_set("status", "Failed")

	def test_permissions(self):
		for key in ("manager", "admin", "auditor"):
			with as_user(key):
				self.assertTrue(frappe.has_permission(SEARCH, "read"), key)
				self.assertTrue(frappe.has_permission(BUSINESS, "read"), key)
				# Records are written only through the app's own calls.
				self.assertFalse(frappe.has_permission(BUSINESS, "write"), key)
				self.assertFalse(frappe.has_permission(SEARCH, "create"), key)
		for key in ("sales", "reviewer", "auditor"):
			with as_user(key), self.assertRaises(frappe.PermissionError):
				discovery.start_discovery(INDUSTRY_NAME, cities="Puri")
		for key in ("sales", "reviewer"):
			with as_user(key):
				self.assertFalse(frappe.has_permission(SEARCH, "read"), key)
				self.assertFalse(frappe.has_permission(BUSINESS, "read"), key)

	def test_discovery_spends_from_the_same_budget(self):
		before = research.spent_this_month()
		make_search(cost_usd=0.1234, status="Failed")
		self.assertAlmostEqual(research.spent_this_month(), before + 0.1234, places=4)

	# ----------------------------------------------------------- requests
	def test_start_checks(self):
		with self.assertRaises(frappe.ValidationError):
			self.start(industry=draft_industry())  # not published
		with self.assertRaises(frappe.ValidationError):
			self.start(cities="", state="")  # nowhere to search
		with self.assertRaises(frappe.ValidationError):
			self.start(business_category="No Such Category")

		with as_user("manager"):
			estimate = discovery.estimate_discovery(10)
		self.assertTrue(0.05 < estimate["estimate"] < 0.3, estimate)
		frappe.local.conf["ai_sales_monthly_cap_usd"] = research.spent_this_month() + estimate["estimate"]
		with self.assertRaises(frappe.ValidationError):
			self.start()  # the hold-back is more than what is left
		frappe.local.conf["ai_sales_monthly_cap_usd"] = 100000

		settings = frappe.get_single(research.SETTINGS)
		settings.discovery_runs_per_day = 1
		settings.save(ignore_permissions=True)
		try:
			make_search(status="Failed")
			with self.assertRaises(frappe.ValidationError):
				self.start()
		finally:
			settings.discovery_runs_per_day = 1000
			settings.save(ignore_permissions=True)

		frappe.local.conf.pop("claude_api_keys_ai_sales")
		with patch.object(research, "api_keys", return_value=([], None)), self.assertRaises(frappe.ValidationError):
			self.start()

	def test_count_is_bounded_by_settings(self):
		name = self.start(max_results=500)
		self.assertEqual(frappe.db.get_value(SEARCH, name, "max_results"), research.settings().businesses_per_run)
		name = self.start(max_results=1)
		self.assertEqual(frappe.db.get_value(SEARCH, name, "max_results"), engine.MIN_RESULTS)
		frappe.db.set_value(SEARCH, {"status": "Queued"}, "status", "Failed")

	# ------------------------------------------------------------ pipeline
	def test_search_check_match_and_judge(self):
		known = lead(lead_name="Disc Known Owner", company_name="Known Shop", website="https://known-shop.in", phone="+91 99370 55555")
		name = self.start(keywords="footwear")
		fake = fake_claude(
			[
				biz("Kalinga Mart", website="https://kalinga-mart.in", email="info@kalinga-mart.in", source_url=PAGES[0]),
				biz("Invented Shop", source_url="https://invented.example/x"),
				biz("Known Shop Pvt Ltd", website="https://known-shop.in", source_url=PAGES[2]),
				biz("Ravi Stores", email="ravi.k@gmail.com"),
			],
			judgement=decisions((1, "yes", "Strong"), (2, "no", "Weak")),
		)
		self.run_with(fake)
		doc = frappe.get_doc(SEARCH, name)
		self.assertEqual(doc.status, "Ready for Review", doc.error)
		self.assertEqual((doc.found_count, doc.new_count, doc.duplicate_count), (3, 2, 1))
		self.assertIn("Invented Shop", doc.dropped)
		self.assertEqual(doc.notes, "Searched two directories.")
		self.assertEqual(doc.prompt_version, engine.PROMPT_VERSION)
		self.assertGreater(doc.search_cost_usd, 0.04)  # four searches at US$0.01 plus tokens
		self.assertGreater(doc.judge_cost_usd, 0)
		self.assertAlmostEqual(doc.cost_usd, doc.search_cost_usd + doc.judge_cost_usd, places=4)
		self.assertEqual(doc.web_searches, 4)

		rows = {b.business_name: b for b in frappe.get_all(BUSINESS, filters={"search": name}, fields=["*"])}
		mart, ravi, dup = rows["Kalinga Mart"], rows["Ravi Stores"], rows["Known Shop Pvt Ltd"]
		self.assertEqual((mart.status, mart.real_business, mart.fit_verdict, mart.recommended), ("New", "Yes", "Strong", 1))
		self.assertEqual(mart.category, CATEGORY_NAME)
		self.assertEqual((mart.website, mart.email), ("https://kalinga-mart.in", "info@kalinga-mart.in"))
		self.assertEqual((ravi.real_business, ravi.recommended, ravi.email), ("No", 0, None))
		self.assertIn("personal", ravi.notes)
		self.assertEqual((dup.status, dup.duplicate_doctype, dup.duplicate_of), ("Duplicate", "Lead", known.name))
		self.assertIn("same website", dup.duplicate_reason)

		# Search: the target, places and keywords; never the site's Leads or keys.
		search_call = fake.calls["search"][0]
		sent = json.dumps(search_call["messages"], default=str) + search_call["system"]
		self.assertIn(INDUSTRY_NAME, sent)
		self.assertIn("footwear", sent)
		for private in ("Known Shop", "99370", "Disc Known Owner", KEY1):
			self.assertNotIn(private, sent)
		tools = {t["name"]: t for t in search_call["tools"]}
		self.assertEqual(tools["web_search"]["max_uses"], research.settings().discovery_searches)
		self.assertEqual(tools["web_search"]["user_location"], {"type": "approximate", "country": "IN", "city": "Bhubaneswar"})
		self.assertEqual(search_call["model"], "claude-haiku-5-5")
		# Judge: only the new businesses, once, with the judge model.
		self.assertEqual(len(fake.calls["judge"]), 1)
		judged = json.dumps(fake.calls["judge"][0]["messages"], default=str)
		self.assertIn("Kalinga Mart", judged)
		self.assertNotIn("Known Shop", judged)
		self.assertEqual(fake.calls["judge"][0]["model"], "claude-opus-5-5")

		# A later search is told what was found, and finds it again only as a duplicate.
		second = self.start()
		fake = fake_claude([biz("Kalinga Mart", website="https://kalinga-mart.in", source_url=PAGES[0])])
		self.run_with(fake)
		self.assertIn("Kalinga Mart", json.dumps(fake.calls["search"][0]["messages"], default=str))
		self.assertEqual(fake.calls["judge"], [])  # nothing new, so no judge call
		doc = frappe.get_doc(SEARCH, second)
		self.assertEqual((doc.status, doc.new_count, doc.duplicate_count), ("No Results", 0, 1))
		dup = frappe.get_all(BUSINESS, filters={"search": second}, fields=["status", "duplicate_doctype", "duplicate_of"])[0]
		self.assertEqual((dup.status, dup.duplicate_doctype, dup.duplicate_of), ("Duplicate", BUSINESS, mart.name))

	def test_judge_failure_keeps_businesses(self):
		name = self.start(cities="Cuttack")
		self.run_with(fake_claude([biz("Cuttack Corner Shop")], judge_error=APIError("overloaded " + KEY1, 529)))
		doc = frappe.get_doc(SEARCH, name)
		self.assertEqual(doc.status, "Ready for Review")
		self.assertIn("could not check", doc.judge_notes)
		self.assertNotIn(KEY1, doc.judge_notes)
		row = frappe.get_all(BUSINESS, filters={"search": name}, fields=["real_business", "fit_verdict", "recommended"])[0]
		self.assertEqual((row.real_business, row.fit_verdict, row.recommended), ("Unsure", "Unknown", 0))

	def test_search_failure_and_key_failover(self):
		name = self.start(cities="Puri")
		self.run_with(fake_claude([], search_error=APIError("bad request " + KEY2, 400)))
		doc = frappe.get_doc(SEARCH, name)
		self.assertEqual(doc.status, "Failed")
		self.assertNotIn(KEY2, doc.error)
		self.assertFalse(frappe.db.exists(BUSINESS, {"search": name}))

		name = self.start(cities="Puri")
		used = []
		ok = fake_claude([biz("Puri Shop")], judgement=decisions((1, "yes", "Possible")))

		def first_key_fails(key, **kwargs):
			used.append(key)
			if key == KEY1:
				raise APIError("invalid x-api-key", 401)
			return ok(key, **kwargs)

		self.run_with(first_key_fails)
		self.assertEqual(frappe.db.get_value(SEARCH, name, "status"), "Ready for Review")
		self.assertEqual(used[:2], [KEY1, KEY2])

	def test_refusal_and_cap_hold(self):
		name = self.start(cities="Rourkela")
		refusal = lambda key, **kw: response([], stop="refusal", model=kw["model"])  # noqa: E731
		self.run_with(refusal)
		self.assertEqual(frappe.db.get_value(SEARCH, name, "status"), "Failed")

		name = self.start(cities="Sambalpur")
		frappe.local.conf["ai_sales_monthly_cap_usd"] = research.spent_this_month() + 0.01
		self.run_with(fake_claude([]))
		self.assertEqual(frappe.db.get_value(SEARCH, name, "status"), "On Hold")


class TestDiscoveryDecisions(FrappeTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		setup_users()
		published_target()

	def business(self, search, name, **kw):
		data = {"doctype": BUSINESS, "search": search.name, "business_name": name, "city": "Bhubaneswar", "state": "Odisha",
			"country": "India", "source_url": "https://example.in/list", "evidence": "Listed.", "description": "A shop."}
		data.update(kw)
		return frappe.get_doc(data).insert(ignore_permissions=True)

	def test_create_leads(self):
		search = make_search(status="Ready for Review")
		taken = lead(lead_name="Disc Email Owner", company_name="Disc Email Co", email_id="info@disc-taken.in")
		a = self.business(search, "Disc Lakshmi Stores", website="https://disc-lakshmi.in", phone="+91 674 255 0101", email="info@disc-lakshmi.in")
		b = self.business(search, "Disc Second Shop", email=taken.email_id, country="Nowhereland")
		c = self.business(search, "Disc Third Shop")
		gone = self.business(search, "Disc Later Known", website="https://disc-later.in")
		lead(lead_name="Disc Later Owner", company_name="Disc Later Known Pvt Ltd", website="https://disc-later.in")

		for key in ("sales", "auditor", "reviewer"):
			with as_user(key), self.assertRaises(frappe.PermissionError):
				discovery.create_leads([a.name])
		with as_user("manager"):
			result = discovery.create_leads(json.dumps([a.name, b.name, gone.name]))
		self.assertEqual([r["business"] for r in result["created"]], [a.name, b.name])

		new = frappe.get_doc("Lead", result["created"][0]["lead"])
		self.assertEqual(new.company_name, "Disc Lakshmi Stores")
		self.assertEqual(new.lead_owner, user("manager"))  # the approving manager owns it
		self.assertEqual((new.source, new.city, new.state, new.country), (discovery.LEAD_SOURCE, "Bhubaneswar", "Odisha", "India"))
		self.assertEqual((new.website, new.email_id), ("https://disc-lakshmi.in", "info@disc-lakshmi.in"))
		comment = frappe.get_all("Comment", filters={"reference_doctype": "Lead", "reference_name": new.name, "comment_type": "Comment"}, pluck="content")
		self.assertTrue(any("example.in/list" in c and search.name in c for c in comment), comment)

		second = frappe.get_doc("Lead", result["created"][1]["lead"])
		self.assertFalse(second.email_id)
		self.assertFalse(second.country)
		self.assertTrue(any("already on another Lead" in s for s in result["skipped"]))
		self.assertTrue(any("Country list" in s for s in result["skipped"]))
		self.assertTrue(any("already known as" in s for s in result["skipped"]))

		self.assertEqual(frappe.db.get_value(BUSINESS, a.name, ["status", "lead"]), ("Lead Created", new.name))
		self.assertEqual(frappe.db.get_value(BUSINESS, gone.name, ["status", "duplicate_doctype"]), ("Duplicate", "Lead"))
		self.assertTrue(frappe.db.exists("Lead Source", discovery.LEAD_SOURCE))

		# Once decided, a business cannot be turned into a Lead again.
		with as_user("manager"):
			again = discovery.create_leads([a.name])
		self.assertEqual(again["created"], [])
		self.assertEqual(frappe.db.get_value(SEARCH, search.name, ["leads_created", "status"]), (2, "Ready for Review"))

		with as_user("manager"):
			result = discovery.reject_businesses([c.name, a.name])
		self.assertEqual(result["rejected"], [c.name])
		self.assertEqual(len(result["skipped"]), 1)
		self.assertEqual(frappe.db.get_value(BUSINESS, c.name, "status"), "Rejected")
		# Nothing left to decide: the search is done.
		self.assertEqual(frappe.db.get_value(SEARCH, search.name, "status"), "Done")

	def test_reject_needs_a_manager(self):
		search = make_search(status="Ready for Review")
		row = self.business(search, "Disc Reject Shop")
		with as_user("sales"), self.assertRaises(frappe.PermissionError):
			discovery.reject_businesses([row.name])
		with as_user("manager"), self.assertRaises(frappe.ValidationError):
			discovery.reject_businesses([])

	def test_page_data_and_dashboard_card(self):
		from mxt_ai_sales import dashboard

		search = make_search(status="Ready for Review", title="Disc Page Search")
		self.business(search, "Disc Page Weak", fit_verdict="Weak")
		self.business(search, "Disc Page Strong", fit_verdict="Strong", recommended=1)
		self.business(search, "Disc Page Known", status="Duplicate")
		with as_user("manager"):
			data = discovery.get_discovery(search.name)
			card = next(a for a in dashboard.get_dashboard()["team_actions"] if a["key"] == "ai_discovery")
		self.assertTrue(data["can_act"])
		self.assertEqual(data["search"]["name"], search.name)
		# New and recommended first; known businesses last.
		self.assertEqual([b.business_name for b in data["businesses"]], ["Disc Page Strong", "Disc Page Weak", "Disc Page Known"])
		self.assertIn(search.name, [s.name for s in data["searches"]])
		self.assertGreaterEqual(card["count"], 2)
		self.assertEqual(card["route"][0], "ais-lead-discovery")
		with as_user("auditor"):
			self.assertFalse(discovery.get_discovery(search.name)["can_act"])
		with as_user("sales"), self.assertRaises(frappe.PermissionError):
			discovery.get_discovery(search.name)
