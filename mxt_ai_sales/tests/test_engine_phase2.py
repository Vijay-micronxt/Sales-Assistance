"""Unit tests for duplicate matching, lead checks and follow-up ranking. No site needed."""

import unittest

from mxt_ai_sales.engine.duplicates import (
	find_groups,
	make_record,
	normalize_name,
	normalize_phone,
	pick_keeper,
)
from mxt_ai_sales.engine.followup import Candidate, build_lists
from mxt_ai_sales.engine.lead_checks import email_domain, spam_signals, suggest_owner


class TestNormalize(unittest.TestCase):
	def test_names(self):
		self.assertEqual(normalize_name("Acme Traders Pvt. Ltd."), "acme traders")
		self.assertEqual(normalize_name("acme traders-1"), "acme traders")
		self.assertIsNone(normalize_name("  ."))

	def test_phones(self):
		self.assertEqual(normalize_phone("+91 98765 43210"), "9876543210")
		self.assertIsNone(normalize_phone("12345"))
		self.assertIsNone(normalize_phone("9999999999"))


class TestDuplicates(unittest.TestCase):
	def test_groups_by_email_phone_and_name(self):
		records = [
			make_record("L1", ["Acme Traders"], ["a@acme.example"], []),
			make_record("L2", ["acme traders-1"], [], []),
			make_record("L3", ["Zen Foods"], [], ["+91 98765 43210"]),
			make_record("L4", ["Zen Foods Kitchen"], [], ["09876543210"]),
			make_record("L5", ["Other Co"], ["A@ACME.example"], []),
			make_record("L6", ["Unrelated Name"], [], []),
		]
		groups = find_groups(records)
		self.assertEqual([g.members for g in groups], [["L1", "L2", "L5"], ["L3", "L4"]])
		self.assertTrue(any("Same email" in r for r in groups[0].reasons))
		self.assertTrue(any("Same name" in r for r in groups[0].reasons))
		self.assertTrue(any("Same phone" in r for r in groups[1].reasons))

	def test_different_names_stay_apart(self):
		records = [make_record("A", ["North Farms"], [], []), make_record("B", ["South Ticketing"], [], [])]
		self.assertEqual(find_groups(records), [])

	def test_ignored_email_does_not_link(self):
		records = [
			make_record("A", ["First"], ["sales@us.example"], []),
			make_record("B", ["Second"], ["sales@us.example"], []),
		]
		self.assertEqual(find_groups(records, ignore_emails=["SALES@us.example"]), [])

	def test_threshold_bounds(self):
		with self.assertRaises(ValueError):
			find_groups([], name_threshold=0.2)

	def test_keeper(self):
		keep = pick_keeper(
			{
				"A": {"progress": 1, "filled": 5, "created": "2026-01-01"},
				"B": {"progress": 3, "filled": 1, "created": "2026-02-01"},
				"C": {"progress": 3, "filled": 1, "created": "2026-01-15"},
			}
		)
		self.assertEqual(keep, "C")


class TestLeadChecks(unittest.TestCase):
	def test_spam_signals(self):
		self.assertTrue(spam_signals(["Test Lead - X"], []))
		self.assertTrue(spam_signals(["WUqnDnrntfNynXEykWyNyz"], []))
		self.assertTrue(spam_signals([], ["9999999999"]))
		self.assertEqual(spam_signals(["Kerala Ticketing", "Arya Hub Parking POS"], ["98450 12345"]), [])

	def test_email_domain(self):
		self.assertEqual(email_domain("Me@Corp.Example"), "corp.example")
		self.assertIsNone(email_domain("nope"))

	def test_owner_suggestion(self):
		not_people = ["Administrator", "bot@us.example"]
		self.assertEqual(suggest_owner(["Administrator", "ravi@us.example"], not_people, "boss@us.example"), "ravi@us.example")
		self.assertEqual(suggest_owner(["Administrator", "BOT@us.example"], not_people, "boss@us.example"), "boss@us.example")
		self.assertIsNone(suggest_owner(["Administrator"], not_people, None))


class TestFollowupLists(unittest.TestCase):
	def c(self, user, reason, name, age=0):
		return Candidate(user, reason, "Lead", name, "detail", age)

	def test_order_cap_and_dedupe(self):
		cands = [
			self.c("u1", "stale_lead", "L1", 40),
			self.c("u1", "next_action_due", "L1", 1),
			self.c("u1", "stale_lead", "L2", 90),
			self.c("u1", "new_lead_uncontacted", "L3", 2),
			self.c("u2", "stale_lead", "L4", 10),
		]
		pri = {"next_action_due": 90, "new_lead_uncontacted": 80, "stale_lead": 50}
		lists = build_lists(cands, pri, max_per_user=2)
		self.assertEqual([(c.reference_name, c.reason) for c, _ in lists["u1"]], [("L1", "next_action_due"), ("L3", "new_lead_uncontacted")])
		self.assertEqual(len(lists["u2"]), 1)

	def test_disabled_and_suppressed(self):
		cands = [self.c("u1", "stale_lead", "L1"), self.c("u1", "lead_unassigned", "L2")]
		lists = build_lists(cands, {"stale_lead": 50}, 10, suppressed=[("u1", "stale_lead", "Lead", "L1")])
		self.assertEqual(lists, {})

	def test_unknown_reason_rejected(self):
		with self.assertRaises(ValueError):
			build_lists([self.c("u1", "vibes", "L1")], {"vibes": 1}, 5)
		with self.assertRaises(ValueError):
			build_lists([], {}, 0)


if __name__ == "__main__":
	unittest.main()
