"""
backend/engine/recommendations.py

Turns the analysis engine's findings into explained, prioritised financial
recommendations - identifying where spending is high relative to income
using standard personal-finance rules of thumb, and assembling everything
(budget warnings, unusual spending, large transactions) into one savings
plan a user can actually act on.
"""

from __future__ import annotations

from .categorization import NEEDS_CATEGORIES, SAVINGS_CATEGORIES, WANTS_CATEGORIES

# Rule-of-thumb ceilings as a percentage of monthly income, used only as a
# reference benchmark - not a hard rule - to flag categories worth a closer
# look. These are widely-cited personal-finance guidelines, not specific to
# any one person's circumstances, and are presented as such.
_BENCHMARK_CEILING_PCT = {
    "Food": 30.0,
    "Transport": 15.0,
    "Rent/Housing": 30.0,
    "Entertainment": 10.0,
    "Shopping & Personal": 10.0,
    "Utilities": 10.0,
    "Other": 10.0,
}
_SAVINGS_FLOOR_PCT = 20.0


def identify_overspending(category_totals: list[dict], monthly_income: float) -> list[dict]:
    if monthly_income <= 0:
        return []
    flags = []
    for row in category_totals:
        ceiling = _BENCHMARK_CEILING_PCT.get(row["category"])
        if ceiling is None:
            continue
        pct_of_income = 100 * row["total"] / monthly_income
        if pct_of_income > ceiling:
            flags.append({
                "category": row["category"],
                "spent": row["total"],
                "percent_of_income": round(pct_of_income, 1),
                "benchmark_pct": ceiling,
                "message": (
                    f"{row['category']} is {pct_of_income:.0f}% of your income (KSh {row['total']:,.0f}), "
                    f"above the commonly-used guideline of around {ceiling:.0f}%."
                ),
            })
    flags.sort(key=lambda f: -(f["percent_of_income"] - f["benchmark_pct"]))
    return flags


def fifty_thirty_twenty_breakdown(category_totals: list[dict], monthly_income: float) -> dict:
    """Actual needs/wants/savings split against the common 50/30/20 guideline."""
    if monthly_income <= 0:
        return {"available": False}

    needs = sum(r["total"] for r in category_totals if r["category"] in NEEDS_CATEGORIES)
    wants = sum(r["total"] for r in category_totals if r["category"] in WANTS_CATEGORIES)
    savings = sum(r["total"] for r in category_totals if r["category"] in SAVINGS_CATEGORIES)
    unallocated = max(0.0, monthly_income - needs - wants - savings)

    return {
        "available": True,
        "needs_pct": round(100 * needs / monthly_income, 1),
        "wants_pct": round(100 * wants / monthly_income, 1),
        "savings_pct": round(100 * (savings + unallocated) / monthly_income, 1),
        "needs_amount": round(needs, 2),
        "wants_amount": round(wants, 2),
        "savings_amount": round(savings + unallocated, 2),
        "guideline": "50% needs / 30% wants / 20% savings",
    }


def generate_savings_plan(
    overspending: list[dict],
    budget_status: list[dict],
    unusual_spending: list[dict],
    large_transactions: list[dict],
    savings_pct_actual: float,
) -> dict:
    priorities = []

    over_budget = [b for b in budget_status if b["status"] == "over"]
    if over_budget:
        worst = max(over_budget, key=lambda b: b["spent"] - b["limit"])
        priorities.append(
            f"You are over budget on {worst['category']} (KSh {worst['spent']:,.0f} against a budget of "
            f"KSh {worst['limit']:,.0f}) - this is the most immediate gap to close."
        )

    if overspending:
        top = overspending[0]
        priorities.append(
            f"{top['category']} is taking up {top['percent_of_income']:.0f}% of your income, above the "
            f"typical {top['benchmark_pct']:.0f}% guideline - look for one or two specific changes here "
            f"before cutting smaller categories."
        )
        if len(overspending) > 1:
            others = ", ".join(o["category"] for o in overspending[1:])
            priorities.append(f"Also above the usual guideline: {others}.")

    if unusual_spending:
        u = unusual_spending[0]
        priorities.append(
            f"{u['category']} spending jumped {u['percent_increase']:.0f}% above your own recent average "
            f"this month - worth checking whether that was a one-off or a new pattern."
        )

    if large_transactions:
        t = large_transactions[0]
        priorities.append(
            f"A single {t['category']} transaction of KSh {t['amount']:,.0f} stood out as unusually large "
            f"next to your typical spending in that category - confirm it was intentional."
        )

    if savings_pct_actual < _SAVINGS_FLOOR_PCT:
        priorities.append(
            f"Your current savings rate is {savings_pct_actual:.0f}%, below the commonly-used {_SAVINGS_FLOOR_PCT:.0f}% "
            f"guideline. Even a small, automatic transfer to savings right after income arrives tends to "
            f"work better than saving 'whatever is left'."
        )
    elif not priorities:
        priorities.append(
            f"Your savings rate ({savings_pct_actual:.0f}%) already meets the usual guideline, and no "
            f"specific overspending was flagged - the priority now is consistency."
        )

    if not priorities:
        priorities.append("No specific issues were flagged from your recent activity. Keep recording "
                           "expenses consistently so future analysis stays accurate.")

    return {"priorities": priorities}
