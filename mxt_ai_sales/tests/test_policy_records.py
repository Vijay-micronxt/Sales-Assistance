"""Communication policy records: tighten-only enforced on save."""

import frappe
from frappe.tests.utils import FrappeTestCase

from mxt_ai_sales.ai_sales.doctype.ais_communication_policy.ais_communication_policy import get_effective_policy
from mxt_ai_sales.tests.utils import ensure_users, make


def root_policy(name):
	return make(
		{
			"doctype": "AIS Communication Policy",
			"policy_name": name,
			"scope": "Global",
			"timezone": "Asia/Kolkata",
			"send_window_start": "09:00:00",
			"send_window_end": "18:00:00",
			"approval_mode": "First Touch",
			"disclosures": "Identify the sender",
			"channel_rules": [
				{"channel": "Email", "daily_cap": 40, "cooldown_hours": 72, "consent_basis": "Legitimate Interest"},
				{"channel": "Phone", "daily_cap": 20, "cooldown_hours": 48, "consent_basis": "Legitimate Interest"},
			],
			"banned_claims": [{"phrase": "guaranteed results"}],
		}
	)


def child(name, parent, **extra):
	data = {
		"doctype": "AIS Communication Policy",
		"policy_name": name,
		"scope": "Campaign",
		"parent_policy": parent,
		"timezone": "Asia/Kolkata",
	}
	data.update(extra)
	return make(data)


class TestPolicyRecords(FrappeTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		ensure_users()
		cls.root = root_policy("Test Root Policy").name

	def test_child_cannot_raise_cap(self):
		with self.assertRaises(frappe.ValidationError) as ctx:
			child(
				"Test Raise Cap",
				self.root,
				channel_rules=[{"channel": "Email", "daily_cap": 99, "consent_basis": "Legitimate Interest"}],
			)
		self.assertIn("daily cap 99", str(ctx.exception))

	def test_child_cannot_add_channel(self):
		with self.assertRaises(frappe.ValidationError) as ctx:
			child(
				"Test Add Channel",
				self.root,
				channel_rules=[{"channel": "WhatsApp", "daily_cap": 1, "consent_basis": "Explicit Opt-in"}],
			)
		self.assertIn("WhatsApp", str(ctx.exception))

	def test_child_cannot_widen_window_or_loosen_approval(self):
		with self.assertRaises(frappe.ValidationError):
			child("Test Wide Window", self.root, send_window_start="07:00:00", send_window_end="18:00:00")
		with self.assertRaises(frappe.ValidationError):
			child("Test Loose Approval", self.root, approval_mode="Auto Within Policy")

	def test_tighter_child_and_effective_policy(self):
		doc = child(
			"Test Tight Child",
			self.root,
			approval_mode="Every Message",
			send_window_start="10:00:00",
			send_window_end="17:00:00",
			disclosures="Offer an opt-out",
			channel_rules=[
				{"channel": "Email", "daily_cap": 10, "cooldown_hours": 0, "consent_basis": "Explicit Opt-in"}
			],
			banned_claims=[{"phrase": "cheapest"}],
		)
		eff = get_effective_policy(doc.name)
		self.assertEqual(list(eff["channels"]), ["Email"])
		self.assertEqual(eff["channels"]["Email"]["daily_cap"], 10)
		# A cooldown of 0 in a child inherits the parent's cooldown.
		self.assertEqual(eff["channels"]["Email"]["cooldown_hours"], 72)
		self.assertEqual(eff["channels"]["Email"]["consent_basis"], "Explicit Opt-in")
		self.assertEqual(eff["approval_mode"], "Every Message")
		self.assertEqual(eff["disclosures"], ["Identify the sender", "Offer an opt-out"])
		self.assertEqual(eff["banned_claims"], ["guaranteed results", "cheapest"])

	def test_scope_rules(self):
		with self.assertRaises(frappe.ValidationError):
			make(
				{
					"doctype": "AIS Communication Policy",
					"policy_name": "Test Orphan Campaign",
					"scope": "Campaign",
					"timezone": "Asia/Kolkata",
				}
			)
		with self.assertRaises(frappe.ValidationError):
			make(
				{
					"doctype": "AIS Communication Policy",
					"policy_name": "Test Bad Zone",
					"scope": "Global",
					"timezone": "Mars/Olympus",
				}
			)
