"""AI research validation and cost, without a site."""

import unittest

from mxt_ai_sales.engine.research import (
	PROPOSABLE,
	Proposal,
	apply_judgement,
	judge_tool,
	collect_urls,
	findings_tool,
	normalize_url,
	review_findings,
	usage_cost,
)

SEEN = {normalize_url(u) for u in ("https://www.acme-ceramics.in/contact", "https://directory.example.org/acme")}


def item(field, value, source="https://acme-ceramics.in/contact/", confidence="High"):
	return {"field": field, "value": value, "confidence": confidence, "source_url": source, "evidence": "quote"}


class TestResearchEngine(unittest.TestCase):
	def test_normalize_and_collect(self):
		self.assertEqual(normalize_url("HTTPS://WWW.Acme.in/About/?x=1#top"), "acme.in/About")
		self.assertEqual(normalize_url("acme.in/"), "acme.in")
		blocks = [
			{"type": "web_search_tool_result", "content": [{"url": "https://www.acme.in/a", "title": "A"}]},
			{"type": "text", "text": "See https://b.example.com/x. and more"},
		]
		self.assertEqual(collect_urls(blocks), {"acme.in/a", "b.example.com/x"})

	def test_tool_schema_is_strict(self):
		tool = findings_tool()
		self.assertTrue(tool["strict"])
		schema = tool["input_schema"]
		self.assertFalse(schema["additionalProperties"])
		self.assertEqual(set(schema["required"]), set(schema["properties"]))
		self.assertEqual(schema["properties"]["fields"]["items"]["properties"]["field"]["enum"], list(PROPOSABLE))

	def test_unsourced_values_are_dropped(self):
		findings = {"fields": [item("city", "Morbi", source="https://made-up.example.com/page")]}
		review = review_findings(findings, SEEN, {})
		self.assertEqual(review.kept, [])
		self.assertIn("source was not among", review.dropped[0])

	def test_personal_email_refused_generic_kept(self):
		review = review_findings({"fields": [item("email_id", "ramesh.k@acme-ceramics.in")]}, SEEN, {})
		self.assertEqual(review.kept, [])
		self.assertIn("personal", review.dropped[0])
		review = review_findings({"fields": [item("email_id", "Info@Acme-Ceramics.in")]}, SEEN, {})
		self.assertEqual(review.kept[0].proposed_value, "info@acme-ceramics.in")

	def test_website_must_be_seen(self):
		review = review_findings({"fields": [item("website", "https://other-site.com")]}, SEEN, {})
		self.assertEqual(review.kept, [])
		review = review_findings({"fields": [item("website", "www.acme-ceramics.in")]}, SEEN, {})
		self.assertEqual(review.kept[0].proposed_value, "https://acme-ceramics.in")

	def test_select_phone_and_existing_values(self):
		findings = {
			"fields": [
				item("no_of_employees", "about 40"),
				item("phone", "call us"),
				item("phone", "+91 98765 43210"),
				item("company_name", "Acme Ceramics Pvt Ltd"),
				item("city", "morbi"),
			]
		}
		current = {"phone": "9876543210", "company_name": "Acme", "city": "Morbi"}
		review = review_findings(findings, SEEN, current)
		# Same phone, existing company name and same city are not proposed.
		self.assertEqual(review.kept, [])
		self.assertEqual(len(review.dropped), 2)

	def test_most_confident_value_wins(self):
		findings = {"fields": [item("city", "Rajkot", confidence="Low"), item("city", "Morbi", confidence="High")]}
		review = review_findings(findings, SEEN, {})
		self.assertEqual([(p.proposed_value, p.confidence) for p in review.kept], [("Morbi", "High")])

	def test_judgement(self):
		def kept():
			return [Proposal("city", "City", "", "Pune", "High", "u", "q"), Proposal("website", "Website", "", "https://a.in", "High", "u", "q")]

		out, dropped = apply_judgement(kept(), {"same_company": "yes", "fields": [{"field": "city", "decision": "reject", "reason": "no"}]})
		self.assertEqual([p.field for p in out], ["website"])
		self.assertIn("rejected by the judge", dropped[0])
		out, dropped = apply_judgement(kept(), {"same_company": "no", "reason": "Other town."})
		self.assertEqual((out, len(dropped)), ([], 1))
		out, _ = apply_judgement(kept(), {"same_company": "unsure", "fields": []})
		self.assertEqual({p.confidence for p in out}, {"Low"})
		schema = judge_tool()["input_schema"]
		self.assertEqual(set(schema["required"]), set(schema["properties"]))

	def test_cost(self):
		usage = {"input_tokens": 1_000_000, "output_tokens": 100_000, "web_search_requests": 3}
		self.assertEqual(usage_cost("claude-opus-5-5", usage), 6.03)
		self.assertEqual(usage_cost("claude-sonnet-5-5", usage), 3.03)
		# Haiku: cheap per token, so searches are most of the cost.
		small = {"input_tokens": 40_000, "output_tokens": 3_000, "web_search_requests": 3}
		self.assertEqual(usage_cost("claude-haiku-5-5", small), 0.0355)
		# A prompt over 100K tokens is charged at Haiku's higher rate.
		big = {"input_tokens": 150_000, "output_tokens": 1_000}
		self.assertEqual(usage_cost("claude-haiku-5-5", big), 0.0775)
		# An unknown model is priced as the dearest one, never as free.
		self.assertEqual(usage_cost("some-new-model", usage), 6.03)


if __name__ == "__main__":
	unittest.main()
