"""Unit tests for the scoring rule evaluator. Runs without a Frappe site."""

import unittest

from mxt_ai_sales.engine.rules import (
	OPERATORS,
	InvalidRuleValue,
	UnknownOperator,
	classify,
	evaluate,
	parse_rule,
)


def rule(key, op, value=None, weight=10):
	return {"attribute_key": key, "operator": op, "value": value, "weight": weight}


class TestParseRule(unittest.TestCase):
	def test_unknown_operator_rejected(self):
		with self.assertRaises(UnknownOperator):
			parse_rule(rule("size", "regex", ".*"))

	def test_python_expression_is_not_an_operator(self):
		for op in ("eval", "__import__", "lambda", "python", "jinja", "", "EQ"):
			with self.assertRaises(UnknownOperator, msg=op):
				parse_rule(rule("size", op, "1"))

	def test_evaluate_rejects_unknown_operator_before_scoring(self):
		with self.assertRaises(UnknownOperator):
			evaluate([rule("a", "eq", "x"), rule("b", "matches", "y")], {"a": "x", "b": "y"})

	def test_numeric_operator_needs_number(self):
		with self.assertRaises(InvalidRuleValue):
			parse_rule(rule("size", "gt", "many"))

	def test_between_needs_two_ordered_numbers(self):
		with self.assertRaises(InvalidRuleValue):
			parse_rule(rule("size", "between", "10"))
		with self.assertRaises(InvalidRuleValue):
			parse_rule(rule("size", "between", "50,10"))
		self.assertEqual(parse_rule(rule("size", "between", "10, 50")).value, (10.0, 50.0))

	def test_list_operator_needs_items(self):
		with self.assertRaises(InvalidRuleValue):
			parse_rule(rule("tier", "in", " , "))

	def test_missing_key_or_weight(self):
		with self.assertRaises(InvalidRuleValue):
			parse_rule(rule("", "eq", "x"))
		with self.assertRaises(InvalidRuleValue):
			parse_rule(rule("a", "eq", "x", weight="heavy"))

	def test_operator_list_is_fixed(self):
		self.assertEqual(len(OPERATORS), 13)
		self.assertEqual(len(set(OPERATORS)), 13)


class TestEvaluate(unittest.TestCase):
	def test_missing_attributes_are_reported_not_raised(self):
		res = evaluate([rule("branches", "gte", 3), rule("city", "eq", "Pune")], {})
		self.assertEqual(res.score, 0)
		self.assertEqual(res.missing, ["branches", "city"])
		self.assertEqual(res.max_score, 20)

	def test_empty_values_count_as_missing(self):
		res = evaluate([rule("city", "eq", "Pune")], {"city": "  "})
		self.assertEqual(res.missing, ["city"])
		res = evaluate([rule("brands", "contains", "x")], {"brands": []})
		self.assertEqual(res.missing, ["brands"])

	def test_exists_and_not_exists(self):
		rules = [rule("website", "exists", weight=5), rule("erp", "not_exists", weight=7)]
		self.assertEqual(evaluate(rules, {"website": "https://a.example"}).score, 12)
		self.assertEqual(evaluate(rules, {"website": "x", "erp": "Tally"}).score, 5)
		res = evaluate(rules, {})
		self.assertEqual(res.score, 7)
		self.assertIn("website", res.missing)

	def test_comparisons(self):
		attrs = {"n": "12", "f": 2.5, "flag": True}
		self.assertEqual(evaluate([rule("n", "gt", 10)], attrs).score, 10)
		self.assertEqual(evaluate([rule("n", "lt", 10)], attrs).score, 0)
		self.assertEqual(evaluate([rule("n", "gte", 12)], attrs).score, 10)
		self.assertEqual(evaluate([rule("f", "lte", 2.5)], attrs).score, 10)
		self.assertEqual(evaluate([rule("n", "between", "10,12")], attrs).score, 10)
		self.assertEqual(evaluate([rule("flag", "eq", "1")], attrs).score, 10)

	def test_equality_is_case_insensitive_and_numeric_aware(self):
		self.assertEqual(evaluate([rule("city", "eq", "pune")], {"city": "Pune "}).score, 10)
		self.assertEqual(evaluate([rule("n", "eq", "5")], {"n": 5.0}).score, 10)
		self.assertEqual(evaluate([rule("city", "ne", "Pune")], {"city": "Nagpur"}).score, 10)

	def test_in_and_contains(self):
		attrs = {"tier": "Tier 2", "brands": ["Alpha", "Beta"], "notes": "Has Showroom"}
		self.assertEqual(evaluate([rule("tier", "in", "Tier 1, Tier 2")], attrs).score, 10)
		self.assertEqual(evaluate([rule("tier", "not_in", "Tier 1")], attrs).score, 10)
		self.assertEqual(evaluate([rule("brands", "contains", "beta")], attrs).score, 10)
		self.assertEqual(evaluate([rule("brands", "not_contains", "Gamma")], attrs).score, 10)
		self.assertEqual(evaluate([rule("notes", "contains", "showroom")], attrs).score, 10)
		self.assertEqual(evaluate([rule("brands", "in", "Beta")], attrs).score, 10)

	def test_non_numeric_value_for_numeric_rule_is_invalid_not_error(self):
		res = evaluate([rule("n", "gt", 1)], {"n": "lots"})
		self.assertEqual(res.score, 0)
		self.assertEqual(res.invalid, ["n"])

	def test_negative_weights_are_penalties(self):
		rules = [rule("a", "exists", weight=10), rule("b", "exists", weight=-4)]
		res = evaluate(rules, {"a": 1, "b": 1})
		self.assertEqual(res.score, 6)
		self.assertEqual(res.max_score, 10)


class TestClassify(unittest.TestCase):
	def test_bands(self):
		self.assertEqual(classify(70, 60, 30), "Qualified")
		self.assertEqual(classify(45, 60, 30), "Nurture")
		self.assertEqual(classify(10, 60, 30), "Not Qualified")

	def test_bad_thresholds(self):
		with self.assertRaises(InvalidRuleValue):
			classify(10, 30, 60)


if __name__ == "__main__":
	unittest.main()
