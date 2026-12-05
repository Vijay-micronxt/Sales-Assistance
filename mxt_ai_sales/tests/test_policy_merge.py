"""Unit tests for the tighten-only policy merge. Runs without a Frappe site."""

import unittest

from mxt_ai_sales.engine.policy_merge import InvalidPolicy, PolicyLoosening, merge, merge_chain


def base_policy():
	return {
		"timezone": "Asia/Kolkata",
		"send_window": {"start": "09:00:00", "end": "18:00:00"},
		"send_days": ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat"],
		"approval_mode": "First Touch",
		"channels": {
			"Email": {"daily_cap": 40, "cooldown_hours": 72, "consent_basis": "Legitimate Interest"},
			"WhatsApp": {"daily_cap": 20, "cooldown_hours": 168, "consent_basis": "Explicit Opt-in"},
		},
		"disclosures": ["Identify the sender"],
		"banned_claims": ["guaranteed results"],
	}


class TestTightening(unittest.TestCase):
	def test_tighter_overlay_is_accepted(self):
		overlay = {
			"send_window": {"start": "10:00:00", "end": "17:00:00"},
			"send_days": ["Mon", "Wed"],
			"approval_mode": "Every Message",
			"channels": {"Email": {"daily_cap": 10, "cooldown_hours": 96}},
			"disclosures": ["Offer an opt-out"],
			"banned_claims": ["Guaranteed Results", "best in the market"],
		}
		eff = merge(base_policy(), overlay)
		self.assertEqual(eff["channels"], {"Email": {"daily_cap": 10, "cooldown_hours": 96, "consent_basis": "Legitimate Interest"}})
		self.assertEqual(eff["send_days"], ["Mon", "Wed"])
		self.assertEqual(eff["approval_mode"], "Every Message")
		self.assertEqual(eff["disclosures"], ["Identify the sender", "Offer an opt-out"])
		# union is case-insensitive
		self.assertEqual(eff["banned_claims"], ["guaranteed results", "best in the market"])

	def test_empty_overlay_inherits_everything(self):
		eff = merge(base_policy(), {})
		self.assertEqual(eff["channels"], base_policy()["channels"])
		self.assertEqual(eff["send_window"], base_policy()["send_window"])

	def test_stronger_consent_is_accepted(self):
		eff = merge(base_policy(), {"channels": {"Email": {"consent_basis": "Explicit Opt-in"}}})
		self.assertEqual(eff["channels"]["Email"]["consent_basis"], "Explicit Opt-in")


class TestLoosening(unittest.TestCase):
	def assertLoosens(self, overlay, fragment):
		with self.assertRaises(PolicyLoosening) as ctx:
			merge(base_policy(), overlay)
		self.assertTrue(any(fragment in v for v in ctx.exception.violations), ctx.exception.violations)

	def test_raised_cap_rejected(self):
		self.assertLoosens({"channels": {"Email": {"daily_cap": 41}}}, "daily cap 41")

	def test_added_channel_rejected(self):
		self.assertLoosens({"channels": {"SMS": {"daily_cap": 1}}}, "Channel 'SMS'")

	def test_shorter_cooldown_rejected(self):
		self.assertLoosens({"channels": {"WhatsApp": {"cooldown_hours": 24}}}, "cooldown 24h")

	def test_weaker_consent_rejected(self):
		self.assertLoosens({"channels": {"WhatsApp": {"consent_basis": "Legitimate Interest"}}}, "consent basis")

	def test_wider_window_rejected(self):
		self.assertLoosens({"send_window": {"start": "08:00", "end": "17:00"}}, "wider than base")

	def test_extra_day_rejected(self):
		self.assertLoosens({"send_days": ["Sun"]}, "add Sun")

	def test_looser_approval_rejected(self):
		self.assertLoosens({"approval_mode": "Auto Within Policy"}, "looser")

	def test_timezone_change_rejected(self):
		self.assertLoosens({"timezone": "UTC"}, "Timezone")

	def test_all_violations_reported_together(self):
		with self.assertRaises(PolicyLoosening) as ctx:
			merge(base_policy(), {"channels": {"Email": {"daily_cap": 99}, "SMS": {}}, "send_days": ["Sun"]})
		self.assertEqual(len(ctx.exception.violations), 3)


class TestValidation(unittest.TestCase):
	def test_overnight_window_rejected(self):
		with self.assertRaises(InvalidPolicy):
			merge({}, {"send_window": {"start": "20:00", "end": "06:00"}})

	def test_unknown_values_rejected(self):
		with self.assertRaises(InvalidPolicy):
			merge({}, {"approval_mode": "Whenever"})
		with self.assertRaises(InvalidPolicy):
			merge({}, {"send_days": ["Funday"]})
		with self.assertRaises(InvalidPolicy):
			merge({}, {"channels": {"Email": {"daily_cap": -1}}})
		with self.assertRaises(InvalidPolicy):
			merge({}, {"channels": {"Email": {"consent_basis": "Vibes"}}})


class TestChain(unittest.TestCase):
	def test_three_layers(self):
		mid = {"channels": {"Email": {"daily_cap": 20}}}
		leaf = {"channels": {"Email": {"daily_cap": 5}}}
		eff = merge_chain([base_policy(), mid, leaf])
		self.assertEqual(eff["channels"]["Email"]["daily_cap"], 5)
		self.assertNotIn("WhatsApp", eff["channels"])

	def test_leaf_cannot_loosen_middle(self):
		with self.assertRaises(PolicyLoosening):
			merge_chain([base_policy(), {"channels": {"Email": {"daily_cap": 20}}}, {"channels": {"Email": {"daily_cap": 30}}}])


if __name__ == "__main__":
	unittest.main()
