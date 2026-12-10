"""End-to-end pilot: every production pack, from publish to a scored prospect, with Claude faked.

For each industry pack: publish it, run a discovery search, turn a find into a Lead, research
that Lead, and score it in a campaign that uses the pack's own scoring model and policy.
"""

import json
from unittest.mock import patch

import frappe
from frappe.tests.utils import FrappeTestCase

from mxt_ai_sales import discovery, research
from mxt_ai_sales.engine import discovery as engine
from mxt_ai_sales.engine.rules import evaluate
from mxt_ai_sales.health import check_configuration
from mxt_ai_sales.seed import read_pack
from mxt_ai_sales.tests.phase2_fixtures import setup_users
from mxt_ai_sales.tests.test_research import Obj, response, set_models
from mxt_ai_sales.tests.test_seed_packs import PRODUCTION_PACKS
from mxt_ai_sales.tests.utils import as_user, make, publish_pack, user

KEY = "sk-ant-test-pilot-key"
CITY = "Pilotpur"


def pack_target(pack_name: str) -> tuple[str, list[str]]:
	"""The industry a pack defines and its category names."""
	records = read_pack(pack_name)["records"]
	industry = next(r["data"]["industry_name"] for r in records if r["doctype"] == "AIS Industry Profile")
	categories = [r["data"]["category_name"] for r in records if r["doctype"] == "AIS Business Category"]
	return industry, categories


def best_attributes(model, definitions: dict) -> dict:
	"""For each attribute a rule uses, the candidate value that earns the most weight."""
	rules = [r.as_dict() for r in model.scoring_rules]
	chosen = {}
	for key in {r["attribute_key"] for r in rules}:
		definition = definitions[key]
		own = [r for r in rules if r["attribute_key"] == key]
		candidates = {"0", "1", "other"}
		if definition.data_type == "Select":
			candidates = {o.strip() for o in (definition.options or "").split("\n") if o.strip()}
		for rule in own:
			for part in str(rule.get("value") or "").split(","):
				part = part.strip()
				if not part:
					continue
				candidates.add(part)
				try:
					number = float(part)
					candidates.update({str(number + 1), str(max(number - 1, 0))})
				except ValueError:
					pass
		if definition.data_type == "Int":
			candidates = {str(int(float(c))) for c in candidates if _is_number(c)}
		elif definition.data_type == "Float":
			candidates = {c for c in candidates if _is_number(c)}
		elif definition.data_type == "Check":
			candidates = {"0", "1"}
		chosen[key] = max(sorted(candidates), key=lambda v: evaluate(own, {key: v}).score)
	return chosen


def _is_number(value: str) -> bool:
	try:
		float(value)
		return True
	except ValueError:
		return False


def fake_claude(industry: str, category: str, business: str, website: str):
	"""Discovery and research answers that name the pack's own industry and category."""
	calls = []

	def call(key, **kwargs):
		calls.append(kwargs)
		names = {t.get("name") for t in kwargs["tools"]}
		page = Obj(
			type="web_search_tool_result",
			tool_use_id="srv_1",
			content=[Obj(type="web_search_result", url=website + "/contact", title="Contact")],
		)
		if engine.JUDGE_TOOL_NAME in names:
			data = {"decisions": [{"ref": 1, "real_business": "yes", "fit": "Strong", "category": category, "reason": "Seen."}]}
			return response([Obj(type="tool_use", id="j", name=engine.JUDGE_TOOL_NAME, input=data)], model=kwargs["model"])
		if engine.TOOL_NAME in names:
			row = {
				"name": business, "city": CITY, "state": "Odisha", "country": "India", "website": website,
				"phone": None, "email": None, "description": "Seen on its site.", "category": category,
				"source_url": website + "/contact", "evidence": "About us.",
			}
			data = {"businesses": [row], "notes": "One site."}
			return response([page, Obj(type="tool_use", id="d", name=engine.TOOL_NAME, input=data)], searches=2, model=kwargs["model"])
		if research.JUDGE_TOOL_NAME in names:
			data = {
				"same_company": "yes", "reason": "Same site.", "fields": [],
				"fit": {"industry": industry, "category": category, "verdict": "Strong", "reasons": "Fits."},
			}
			return response([Obj(type="tool_use", id="rj", name=research.JUDGE_TOOL_NAME, input=data)], model=kwargs["model"])
		data = {
			"match": "found", "matched_company": business, "summary": "Found its site.", "candidates": [],
			"fields": [{"field": "city", "value": CITY, "confidence": "High", "source_url": website + "/contact", "evidence": CITY}],
			"fit": {"industry": industry, "category": category, "verdict": "Strong", "reasons": "Fits."},
		}
		return response([page, Obj(type="tool_use", id="r", name=research.TOOL_NAME, input=data)], searches=2, model=kwargs["model"])

	call.calls = calls
	return call


class TestPilot(FrappeTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		setup_users()
		settings = frappe.get_single(research.SETTINGS)
		settings.enabled = 1
		settings.daily_lead_limit = 1000
		settings.discovery_runs_per_day = 1000
		settings.save(ignore_permissions=True)
		set_models()

	def setUp(self):
		frappe.db.savepoint("pilot")
		frappe.local.conf["claude_api_keys_ai_sales"] = [KEY]
		frappe.local.conf["ai_sales_monthly_cap_usd"] = 100000
		# Work queued by other tests would run first.
		frappe.db.set_value(discovery.SEARCH, {"status": "Queued"}, "status", "Failed")
		frappe.db.set_value(research.RESEARCH, {"status": "Queued"}, "status", "Failed")

	def tearDown(self):
		frappe.db.rollback(save_point="pilot")
		for key in ("claude_api_keys_ai_sales", "ai_sales_monthly_cap_usd"):
			frappe.local.conf.pop(key, None)

	def test_every_pack_end_to_end(self):
		# All packs together: they must not collide with each other.
		for pack in PRODUCTION_PACKS:
			publish_pack(pack)
		errors = [f for f in check_configuration()["findings"] if f["severity"] == "Error"]
		self.assertEqual(errors, [])

		for pack in PRODUCTION_PACKS:
			industry, categories = pack_target(pack)
			with self.subTest(pack=pack):
				self.run_pilot(pack, industry, categories[0], categories)

	def run_pilot(self, pack: str, industry: str, category: str, categories: list[str]):
		slug = frappe.scrub(pack).replace("_", "-")
		business, website = f"Pilot {pack} Traders", f"https://pilot-{slug}.example"
		fake = fake_claude(industry, category, business, website)

		# 1. Discovery: the search is told the industry and its categories.
		with as_user("manager"):
			search = discovery.start_discovery(industry=industry, country="India", cities=CITY, max_results=10)
		with patch.object(research, "_create_message", side_effect=fake):
			discovery.process_queue()
		doc = frappe.get_doc(discovery.SEARCH, search)
		self.assertEqual(doc.status, "Ready for Review", doc.error)
		sent = json.dumps(fake.calls[0]["messages"], default=str)
		self.assertIn(industry, sent)
		for name in categories:
			self.assertIn(name, sent)
		found = frappe.get_all(discovery.BUSINESS, filters={"search": search}, fields=["name", "category", "recommended"])
		self.assertEqual(len(found), 1)
		self.assertEqual((found[0].category, found[0].recommended), (category, 1))

		# 2. A manager turns the find into a Lead.
		with as_user("manager"):
			created = discovery.create_leads([found[0].name])["created"]
		lead = created[0]["lead"]
		self.assertEqual(frappe.db.get_value("Lead", lead, "company_name"), business)

		# 3. Research on that Lead records the pack's industry as the fit.
		with as_user("manager"):
			queued = research.request_research([lead])["queued"]
		with patch.object(research, "_create_message", side_effect=fake):
			research.process_queue()
		result = frappe.get_doc(research.RESEARCH, queued[0])
		self.assertEqual((result.fit_industry, result.fit_category, result.fit_verdict), (industry, category, "Strong"), result.error)

		# 4. A campaign with the pack's scoring model and policy scores the Lead as qualified.
		model = frappe.get_doc("AIS Scoring Model", {"industry": industry, "ais_status": "Published"})
		policy = frappe.db.get_value("AIS Industry Profile", industry, "default_policy")
		self.assertTrue(policy, f"{industry} has no default policy")
		campaign = make(
			{
				"doctype": "AIS Campaign",
				"campaign_name": f"Pilot {pack}",
				"campaign_manager": user("manager"),
				"industry": industry,
				"communication_policy": policy,
				"scoring_model": model.name,
				"members": [{"user": user("sales"), "member_role": "Member"}],
			},
			key="manager",
		)
		with as_user("manager"):
			campaign.activate()
		from mxt_ai_sales.ai_sales.doctype.ais_industry_profile.ais_industry_profile import get_attribute_definitions

		values = best_attributes(model, get_attribute_definitions(industry))
		prospect = make(
			{
				"doctype": "AIS Prospect",
				"campaign": campaign.name,
				"stage": "New",
				"lead": lead,
				"assigned_to": user("sales"),
				"attributes": [{"attribute_key": k, "value": v} for k, v in values.items()],
			},
			key="sales",
		)
		self.assertGreaterEqual(prospect.score, model.qualify_threshold, values)
		self.assertEqual(prospect.band, "Qualified")
		self.assertEqual(prospect.company_name, business)
