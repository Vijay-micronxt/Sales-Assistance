"""Acceptance: no industry names in application code outside seeds and tests.

Runs without a Frappe site.
"""

import json
import re
import unittest
from pathlib import Path

APP_DIR = Path(__file__).resolve().parents[1]
EXCLUDED_DIRS = {"seed", "tests", "__pycache__"}
SCANNED_SUFFIXES = {".py", ".js", ".json", ".html", ".txt", ".css", ".md"}

# Words that only make sense for a particular industry. Names from the seed
# packs are added below, so a new pack extends the check automatically.
INDUSTRY_WORDS = {
	"tile",
	"sanitary",
	"ceramic",
	"healthcare",
	"hospital",
	"clinic",
	"pharma",
	"patient",
	"manufactur",
}


def seed_terms() -> set[str]:
	terms = set(INDUSTRY_WORDS)
	for pack in (APP_DIR / "seed" / "packs").glob("*.json"):
		for record in json.loads(pack.read_text(encoding="utf-8"))["records"]:
			data = record["data"]
			for field in ("industry_name", "category_name"):
				if data.get(field):
					terms.add(data[field].lower())
	return terms


def app_files():
	for path in APP_DIR.rglob("*"):
		if path.is_file() and path.suffix in SCANNED_SUFFIXES:
			if not EXCLUDED_DIRS & set(path.relative_to(APP_DIR).parts):
				yield path


class TestNoIndustryLiterals(unittest.TestCase):
	def test_app_code_is_industry_agnostic(self):
		terms = seed_terms()
		pattern = re.compile("|".join(re.escape(t) for t in sorted(terms, key=len, reverse=True)), re.IGNORECASE)
		hits = []
		for path in app_files():
			for lineno, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
				match = pattern.search(line)
				if match:
					hits.append(f"{path.relative_to(APP_DIR)}:{lineno}: {match.group(0)}")
		self.assertEqual(hits, [], "Industry-specific text found in app code:\n" + "\n".join(hits))

	def test_scan_covers_the_app(self):
		files = {p.relative_to(APP_DIR).as_posix() for p in app_files()}
		self.assertIn("hooks.py", files)
		self.assertIn("ai_sales/workspace/ai_sales/ai_sales.json", files)
		self.assertTrue(any(f.startswith("ai_sales/doctype/") for f in files))


if __name__ == "__main__":
	unittest.main()
