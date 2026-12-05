"""Unit tests for canonical snapshots. Runs without a Frappe site."""

import unittest

from mxt_ai_sales.engine.snapshot import canonical_json, clean, content_hash


class TestSnapshot(unittest.TestCase):
	def test_key_order_does_not_change_hash(self):
		self.assertEqual(content_hash({"a": 1, "b": [1, 2]}), content_hash({"b": [1, 2], "a": 1}))

	def test_list_order_changes_hash(self):
		self.assertNotEqual(content_hash({"a": [1, 2]}), content_hash({"a": [2, 1]}))

	def test_clean_drops_system_fields_recursively(self):
		data = {"name": "X", "modified": "t", "title": "T", "rows": [{"name": "r1", "idx": 1, "v": 2}]}
		self.assertEqual(clean(data), {"title": "T", "rows": [{"v": 2}]})
		self.assertEqual(clean(data, keep_names=True)["rows"][0]["name"], "r1")

	def test_clean_drops_excluded_fields(self):
		self.assertEqual(clean({"credential": "s3cret", "a": 1}, exclude=["credential"]), {"a": 1})

	def test_canonical_json_is_compact_and_unicode(self):
		self.assertEqual(canonical_json({"b": "é", "a": 1}), '{"a":1,"b":"é"}')


if __name__ == "__main__":
	unittest.main()
