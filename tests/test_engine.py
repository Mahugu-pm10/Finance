"""
Standalone tests for the Kiasi reasoning engine.
Run with: python3 tests/test_engine.py -v
"""

import os
import sys
import unittest
from datetime import date

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from backend.engine import analysis, categorization, chatbot, predictor, recommendations  # noqa: E402


def exp(amount, category, description="", d=None, id_=None):
    return {"id": id_, "amount": amount, "category": category, "description": description,
            "date": d or date(2026, 11, 15)}


def months_ago(n: int) -> date:
    """n=0 -> this month (the 15th), n=1 -> last month, etc. Used instead of
    hardcoded calendar months so tests stay correct regardless of what
    'today' is when they run - detect_unusual_category_spending specifically
    compares against the real current month."""
    today = date.today()
    year, month = today.year, today.month - n
    while month <= 0:
        month += 12
        year -= 1
    return date(year, month, 15)


class TestCategorization(unittest.TestCase):
    def test_known_keywords(self):
        self.assertEqual(categorization.categorize("Naivas groceries"), "Food")
        self.assertEqual(categorization.categorize("Matatu fare to town"), "Transport")
        self.assertEqual(categorization.categorize("House rent for November"), "Rent/Housing")
        self.assertEqual(categorization.categorize("KPLC electricity token"), "Utilities")
        self.assertEqual(categorization.categorize("Netflix subscription"), "Entertainment")

    def test_unknown_falls_back_to_other(self):
        self.assertEqual(categorization.categorize("xyz unrecognisable description"), "Other")

    def test_case_insensitive(self):
        self.assertEqual(categorization.categorize("UBER RIDE"), "Transport")


class TestAnalysis(unittest.TestCase):
    def setUp(self):
        # "This month" (months_ago(0)) and "last month" (months_ago(1)), rather than
        # hardcoded calendar months, because detect_unusual_category_spending below
        # specifically compares against whatever the real current month is.
        self.this_month = months_ago(0)
        self.last_month = months_ago(1)
        self.expenses = [
            exp(12000, "Food", d=self.this_month),
            exp(8000, "Transport", d=self.this_month),
            exp(7000, "Entertainment", d=self.this_month),
            exp(3000, "Food", d=self.last_month),
        ]

    def test_category_totals(self):
        totals = analysis.category_totals(self.expenses)
        food = next(t for t in totals if t["category"] == "Food")
        self.assertEqual(food["total"], 15000)
        self.assertEqual(food["count"], 2)

    def test_monthly_totals(self):
        totals = analysis.monthly_totals(self.expenses)
        self.assertEqual(totals[analysis.month_key(self.this_month)], 27000)
        self.assertEqual(totals[analysis.month_key(self.last_month)], 3000)

    def test_spending_vs_budget_statuses(self):
        current = {"Food": 12000, "Transport": 8000}
        budgets = {"Food": 10000, "Transport": 8800}  # 8000/8800 = 90.9% -> warning band
        rows = analysis.spending_vs_budget(current, budgets)
        food_row = next(r for r in rows if r["category"] == "Food")
        transport_row = next(r for r in rows if r["category"] == "Transport")
        self.assertEqual(food_row["status"], "over")
        self.assertEqual(transport_row["status"], "warning")

    def test_savings_rate(self):
        self.assertEqual(analysis.savings_rate(30000, 20000), 33.3)
        self.assertEqual(analysis.savings_rate(0, 1000), 0.0)

    def test_unusual_spending_needs_history(self):
        # Entertainment only has a current-month entry (no prior month to compare against),
        # and Food's two months are close enough together that no real jump occurred ->
        # nothing should be flagged.
        expenses = [
            exp(7000, "Entertainment", d=self.this_month),
            exp(3100, "Food", d=self.this_month),
            exp(3000, "Food", d=self.last_month),
        ]
        flags = analysis.detect_unusual_category_spending(expenses)
        self.assertEqual(flags, [])

    def test_unusual_spending_detected_with_history(self):
        expenses = [
            exp(2000, "Entertainment", d=months_ago(2)),
            exp(2200, "Entertainment", d=months_ago(1)),
            exp(6000, "Entertainment", d=months_ago(0)),
        ]
        flags = analysis.detect_unusual_category_spending(expenses)
        self.assertTrue(any(f["category"] == "Entertainment" for f in flags))

    def test_large_transaction_outlier(self):
        expenses = [
            exp(1000, "Food", d=date(2026, 11, 1)),
            exp(1100, "Food", d=date(2026, 11, 2)),
            exp(900, "Food", d=date(2026, 11, 3)),
            exp(15000, "Food", d=date(2026, 11, 4)),
        ]
        flags = analysis.detect_large_transactions(expenses)
        self.assertTrue(any(f["amount"] == 15000 for f in flags))


class TestPredictor(unittest.TestCase):
    def test_insufficient_data(self):
        result = predictor.predict_next_month_total({})
        self.assertEqual(result["status"], "insufficient_data")

    def test_single_month_carry_forward(self):
        result = predictor.predict_next_month_total({"2026-10": 20000})
        self.assertEqual(result["predicted_total"], 20000)
        self.assertEqual(result["confidence"], "Low")

    def test_trend_projection(self):
        result = predictor.predict_next_month_total({"2026-08": 10000, "2026-09": 12000, "2026-10": 14000})
        self.assertEqual(result["status"], "ok")
        self.assertGreater(result["predicted_total"], 14000)

    def test_savings_projection_positive(self):
        result = predictor.predict_savings_over_months(30000, 20000, 6, 3)
        self.assertEqual(result["projected_total"], 60000)
        self.assertIn("could save", result["explanation"])

    def test_savings_projection_negative(self):
        result = predictor.predict_savings_over_months(20000, 25000, 6, 3)
        self.assertLess(result["net_monthly"], 0)
        self.assertIn("exceed", result["explanation"])

    def test_can_afford_yes(self):
        result = predictor.can_afford(5000, 30000, 20000, 8000)
        self.assertEqual(result["verdict"], "yes")

    def test_can_afford_not_yet(self):
        result = predictor.can_afford(50000, 30000, 20000, 8000)
        self.assertEqual(result["verdict"], "not yet")

    def test_can_afford_not_currently_when_overspending(self):
        result = predictor.can_afford(50000, 20000, 25000, 1000)
        self.assertEqual(result["verdict"], "not currently")


class TestRecommendations(unittest.TestCase):
    def test_identify_overspending(self):
        totals = [{"category": "Entertainment", "total": 6000, "count": 3, "average": 2000, "percent_of_total": 20}]
        flags = recommendations.identify_overspending(totals, monthly_income=30000)
        self.assertTrue(any(f["category"] == "Entertainment" for f in flags))  # 20% > 10% benchmark

    def test_fifty_thirty_twenty(self):
        totals = [
            {"category": "Rent/Housing", "total": 10000}, {"category": "Food", "total": 5000},
            {"category": "Entertainment", "total": 3000},
        ]
        result = recommendations.fifty_thirty_twenty_breakdown(totals, monthly_income=30000)
        self.assertTrue(result["available"])
        self.assertAlmostEqual(result["needs_pct"], 50.0)

    def test_generate_savings_plan_structure(self):
        plan = recommendations.generate_savings_plan([], [], [], [], savings_pct_actual=25)
        self.assertIn("priorities", plan)
        self.assertTrue(len(plan["priorities"]) >= 1)


class TestChatbot(unittest.TestCase):
    def build_context(self):
        return {
            "has_data": True,
            "avg_monthly_income": 30000,
            "avg_monthly_expense": 27000,
            "estimated_available_balance": 3000,
            "n_months_history": 3,
            "category_totals": [
                {"category": "Food", "total": 12000, "percent_of_total": 40},
                {"category": "Transport", "total": 8000, "percent_of_total": 27},
            ],
            "savings_rate": 10.0,
            "total_income": 30000,
            "total_expense": 27000,
            "budget_status": [],
            "expense_forecast": {"status": "ok", "explanation": "Projected total is KSh 27,500."},
        }

    def test_no_data(self):
        reply = chatbot.answer("where is my money going?", {"has_data": False})["reply"]
        self.assertIn("don't have any income or expenses", reply)

    def test_afford_with_amount(self):
        ctx = self.build_context()
        result = chatbot.answer("Can I afford a laptop that costs KSh 2,500?", ctx)
        self.assertIn("KSh", result["reply"])
        self.assertIsNone(result["pending"])

    def test_afford_without_amount_sets_pending(self):
        ctx = self.build_context()
        result = chatbot.answer("Can I afford to buy a laptop next month?", ctx)
        self.assertIsNotNone(result["pending"])
        self.assertEqual(result["pending"]["type"], "afford_amount")

    def test_pending_resolution(self):
        ctx = self.build_context()
        first = chatbot.answer("Can I afford a laptop?", ctx)
        second = chatbot.answer("25000", ctx, pending=first["pending"])
        self.assertIsNone(second["pending"])
        self.assertIn("KSh", second["reply"])

    def test_where_money_going(self):
        ctx = self.build_context()
        reply = chatbot.answer("Where is most of my money going?", ctx)["reply"]
        self.assertIn("Food", reply)

    def test_save_over_months(self):
        ctx = self.build_context()
        reply = chatbot.answer("How much can I save in six months?", ctx)["reply"]
        self.assertTrue(len(reply) > 5)


if __name__ == "__main__":
    unittest.main()
