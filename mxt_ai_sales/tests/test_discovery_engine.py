"""Lead Discovery engine: checks, dedupe and judge decisions. Runs without a Frappe site."""

import json
import unittest

from mxt_ai_sales.engine import discovery as d

SEEN = {"acmestores.in", "acmestores.in/contact", "justdial.com/bhubaneswar/acme", "bestmart.co.in", "example.org/list"}


def row(**kw):
	base = {
		"name": "Acme Stores",
		"city": "Bhubaneswar",
		"state": "Odisha",
		"country": "India",
		"website": "https://www.acmestores.in/",
		"phone": "+91 674 255 1234",
		"email": "info@acmestores.in",
		"description": "Two-outlet store.",
		"category": None,
		"source_url": "https://acmestores.in/contact",
		"evidence": "Visit our two outlets",
	}
	base.update(kw)
	return base


class TestDiscoveryEngine(unittest.TestCase):
	def test_tools_are_strict_and_have_no_person_fields(self):
		tool = d.businesses_tool()
		self.assertTrue(tool["strict"])
		props = tool["input_schema"]["properties"]["businesses"]["items"]["properties"]
		for banned in ("contact_person", "owner", "first_name", "person"):
			self.assertNotIn(banned, props)
		json.dumps(tool)
		judge = d.judge_tool()
		self.assertTrue(judge["strict"])
		self.assertEqual(judge["name"], d.JUDGE_TOOL_NAME)

	def test_keeps_sourced_rows_and_cleans_contacts(self):
		checked = d.check_businesses([row()], SEEN, 20)
		self.assertEqual(len(checked.kept), 1)
		b = checked.kept[0]
		self.assertEqual(b.website, "https://acmestores.in")
		self.assertEqual(b.email, "info@acmestores.in")
		self.assertEqual(b.notes, [])

	def test_drops_unseen_source_and_nameless(self):
		checked = d.check_businesses([row(source_url="https://made-up.example/x"), row(name="  ")], SEEN, 20)
		self.assertEqual(checked.kept, [])
		self.assertEqual(len(checked.dropped), 2)
		self.assertIn("not among the pages", checked.dropped[0])

	def test_personal_email_directory_website_and_bad_phone_are_left_out(self):
		checked = d.check_businesses(
			[row(email="ramesh.k@acmestores.in", website="https://www.justdial.com/bhubaneswar/acme", phone="call us")],
			SEEN,
			20,
		)
		b = checked.kept[0]
		self.assertEqual((b.email, b.website, b.phone), ("", "", ""))
		self.assertEqual(len(b.notes), 3)
		self.assertIn("personal", b.notes[1] + b.notes[2] + b.notes[0])

	def test_duplicates_within_a_run_and_limit(self):
		rows = [
			row(),
			row(name="Acme Stores Pvt Ltd", website=None, phone=None, email=None),  # same name and city
			row(name="Other Shop", website="https://acmestores.in", phone=None),  # same website
			row(name="Best Mart", website="https://bestmart.co.in", phone="0674 2222 333", email=None),
			row(name="Third Shop", website=None, phone="+91 98610 12345", email=None),
		]
		checked = d.check_businesses(rows, SEEN, 2)
		self.assertEqual([b.business_name for b in checked.kept], ["Acme Stores", "Best Mart"])
		self.assertEqual(sum("listed twice" in x for x in checked.dropped), 2)
		self.assertTrue(any("more than the 2" in x for x in checked.dropped))

	def test_directory_hosts_never_make_businesses_equal(self):
		self.assertEqual(d.own_website("https://m.facebook.com/acme"), "")
		self.assertEqual(d.own_website("https://acme.business.site"), "")
		self.assertEqual(d.own_website("acmestores.in/about"), "acmestores.in")
		self.assertNotIn("web:facebook.com", d.fingerprints("A Shop", "X", "https://facebook.com/a", None))
		# A brand's dealer locator lists many dealers; it is no dealer's own website.
		self.assertEqual(d.own_website("https://dealers.brandtiles.com/shop-in-city/dealer-1/home"), "")
		self.assertEqual(d.own_website("https://storelocator.brandbath.com/x"), "")
		self.assertEqual(
			d.fingerprints("Dealer One", "X", "https://dealers.brandtiles.com/a", None),
			d.fingerprints("Dealer One", "X", None, None),
		)
		# A business's own site with such a word elsewhere in the name is kept.
		self.assertEqual(d.own_website("https://dealersden.in"), "dealersden.in")
		self.assertEqual(d.own_website("https://stores.in"), "stores.in")

	def test_known_index_matches_existing_records(self):
		index = d.KnownIndex()
		index.add("Lead", "CRM-LEAD-1", "ACME STORES LTD", "bhubaneswar")
		index.add("Customer", "Best Mart", "Best Mart", "Cuttack", websites=["http://bestmart.co.in"])
		index.add("Lead", "CRM-LEAD-2", "Kalinga Footwear", "Bhubaneswar", phones=["9861012345"])
		checked = d.check_businesses(
			[
				row(),
				row(name="Bestmart Retail", city="Puri", website="https://bestmart.co.in", phone=None, email=None),
				row(name="New Name", city="Puri", website=None, phone="+91 98610 12345", email=None),
				row(name="Kalinga Footwears", website=None, phone=None, email=None),
				row(name="Fresh Store", city="Puri", website=None, phone=None, email=None),
			],
			SEEN,
			20,
		)
		found = [index.match(b) for b in checked.kept]
		self.assertEqual(found[0][0].name, "CRM-LEAD-1")
		self.assertEqual(found[0][1], "same name and city")
		self.assertEqual((found[1][0].doctype, found[1][1]), ("Customer", "same website"))
		self.assertEqual(found[2][1], "same phone number")
		self.assertEqual((found[3][0].name, found[3][1]), ("CRM-LEAD-2", "similar name in the same city"))
		self.assertIsNone(found[4])

	def test_judge_decisions(self):
		checked = d.check_businesses(
			[row(category="Made Up"), row(name="Best Mart", website=None, phone=None, email=None), row(name="Third", website=None, phone=None, email=None)],
			SEEN,
			20,
		)
		judgement = {
			"decisions": [
				{"ref": 1, "real_business": "yes", "fit": "Strong", "category": "Cat A", "reason": "Two outlets."},
				{"ref": 2, "real_business": "no", "fit": "Weak", "category": "Not allowed", "reason": "Directory."},
			]
		}
		d.apply_decisions(checked.kept, judgement, ["Cat A"])
		a, b, c = checked.kept
		self.assertEqual((a.real_business, a.fit_verdict, a.category), ("yes", "Strong", "Cat A"))
		self.assertEqual((b.real_business, b.category), ("no", ""))
		self.assertEqual((c.real_business, c.fit_verdict), ("unsure", "Unknown"))
		self.assertEqual([d.recommended(x) for x in checked.kept], [True, False, False])

	def test_judge_category_ignores_case_and_spacing(self):
		checked = d.check_businesses([row(category="cat  a"), row(name="Other", website=None, phone=None, email=None)], SEEN, 20)
		judgement = {
			"decisions": [
				{"ref": 1, "real_business": "yes", "fit": "Strong", "category": None, "reason": "Seen."},
				{"ref": 2, "real_business": "yes", "fit": "Possible", "category": "CAT A ", "reason": "Seen."},
			]
		}
		d.apply_decisions(checked.kept, judgement, ["Cat A"])
		# The search model's own suggestion counts when the judge gives none; both are stored as named.
		self.assertEqual([b.category for b in checked.kept], ["Cat A", "Cat A"])

	def test_prompts_and_estimate(self):
		prompt = d.search_prompt({"industry": "X"}, {"country": "India", "state": None, "cities": "Puri"}, None, 20, ["A"])
		self.assertEqual(prompt["places"], {"country": "India", "cities": "Puri"})
		self.assertEqual(prompt["already_found"], ["A"])
		checked = d.check_businesses([row()], SEEN, 20)
		self.assertEqual(d.judge_prompt({}, checked.kept)["businesses"][0]["ref"], 1)
		cost = d.estimate_run("claude-haiku-5-5", "claude-opus-5-5", 5, 20)
		self.assertTrue(0.1 <= cost <= 0.25, cost)
		self.assertLess(d.estimate_run("claude-haiku-5-5", None, 5, 20), cost)


if __name__ == "__main__":
	unittest.main()
