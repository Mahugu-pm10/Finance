"""
backend/engine/analysis.py

Rule-based analysis of a user's recorded income and expenses: category
totals, monthly breakdowns, budget comparisons, and detection of unusual or
unnecessary spending. As with the other two applications in this
assignment, every function here is plain Python over dicts/lists with no
Flask or database dependency, so the reasoning can be unit tested directly
(see tests/test_engine.py) and audited independently of the web layer.
"""

from __future__ import annotations

import statistics
from collections import defaultdict
from datetime import date
from typing import Mapping, Sequence

from .categorization import CATEGORIES


def month_key(d: date) -> str:
    return f"{d.year:04d}-{d.month:02d}"


def current_month_key() -> str:
    return month_key(date.today())


def group_by_month(entries: Sequence[Mapping]) -> dict[str, list[Mapping]]:
    buckets: dict[str, list[Mapping]] = defaultdict(list)
    for e in entries:
        buckets[month_key(e["date"])].append(e)
    return dict(buckets)


def monthly_totals(entries: Sequence[Mapping]) -> dict[str, float]:
    totals: dict[str, float] = defaultdict(float)
    for e in entries:
        totals[month_key(e["date"])] += float(e["amount"])
    return dict(totals)


def category_totals(expenses: Sequence[Mapping]) -> list[dict]:
    """Total, count and average transaction size per category, highest spend first."""
    sums: dict[str, float] = defaultdict(float)
    counts: dict[str, int] = defaultdict(int)
    for e in expenses:
        sums[e["category"]] += float(e["amount"])
        counts[e["category"]] += 1

    total_all = sum(sums.values()) or 1.0
    results = []
    for cat in CATEGORIES:
        if counts[cat] == 0:
            continue
        results.append({
            "category": cat,
            "total": round(sums[cat], 2),
            "count": counts[cat],
            "average": round(sums[cat] / counts[cat], 2),
            "percent_of_total": round(100 * sums[cat] / total_all, 1),
        })
    results.sort(key=lambda r: -r["total"])
    return results


def spending_vs_budget(current_category_totals: Mapping[str, float], budgets: Mapping[str, float]) -> list[dict]:
    """Compare this month's spend per category against the user's own budget limits."""
    rows = []
    for category, limit in budgets.items():
        spent = current_category_totals.get(category, 0.0)
        if limit <= 0:
            continue
        pct = round(100 * spent / limit, 1)
        if spent > limit:
            status = "over"
        elif pct >= 90:
            status = "warning"
        else:
            status = "ok"
        rows.append({
            "category": category, "spent": round(spent, 2), "limit": round(limit, 2),
            "percent_used": pct, "status": status,
        })
    rows.sort(key=lambda r: -r["percent_used"])
    return rows


def detect_unusual_category_spending(expenses: Sequence[Mapping], min_increase_abs: float = 500.0) -> list[dict]:
    """
    Flag categories where the current month's spend is substantially above
    that category's own historical average from prior months. Requires at
    least one prior month of data for the category to have a baseline to
    compare against - otherwise there is nothing to call "unusual" yet.
    """
    by_month_category: dict[tuple, float] = defaultdict(float)
    for e in expenses:
        by_month_category[(month_key(e["date"]), e["category"])] += float(e["amount"])

    current = current_month_key()
    categories_seen = {cat for (_m, cat) in by_month_category}
    flags = []
    for cat in categories_seen:
        current_total = by_month_category.get((current, cat), 0.0)
        prior_values = [v for (m, c), v in by_month_category.items() if c == cat and m != current]
        if not prior_values or current_total <= 0:
            continue
        historical_average = sum(prior_values) / len(prior_values)
        if historical_average <= 0:
            continue
        increase = current_total - historical_average
        pct_increase = 100 * increase / historical_average
        if increase >= min_increase_abs and pct_increase >= 40:
            flags.append({
                "category": cat,
                "current": round(current_total, 2),
                "historical_average": round(historical_average, 2),
                "percent_increase": round(pct_increase, 1),
                "message": (
                    f"{cat} spending this month (KSh {current_total:,.0f}) is "
                    f"{pct_increase:.0f}% above your {len(prior_values)}-month average of "
                    f"KSh {historical_average:,.0f}."
                ),
            })
    flags.sort(key=lambda f: -f["percent_increase"])
    return flags


def detect_large_transactions(expenses: Sequence[Mapping], z_threshold: float = 1.3) -> list[dict]:
    """
    Within each category with at least 3 recorded transactions, flag any
    single transaction that is unusually large relative to that category's
    own typical transaction size - a statistical outlier, not just "a big
    number", so a category where everything is expensive doesn't get every
    transaction flagged.

    z_threshold defaults to 1.3 rather than a more conventional 2.0: with a
    sample of n points, a single outlier's z-score (sample stdev, n-1
    denominator) can never exceed (n-1)/sqrt(n), which for n=4 is exactly
    1.5 - a threshold at or above that is mathematically unreachable for a
    4-transaction category no matter how extreme the outlier is. 1.3 stays
    safely below that ceiling (so a genuine small-sample outlier can still
    be flagged) while still not firing on ordinary, roughly-even spending
    (verified against a same-category even-spread case in the test suite).
    """
    by_category: dict[str, list[Mapping]] = defaultdict(list)
    for e in expenses:
        by_category[e["category"]].append(e)

    flagged = []
    for cat, items in by_category.items():
        if len(items) < 3:
            continue
        amounts = [float(i["amount"]) for i in items]
        mean = statistics.mean(amounts)
        try:
            stdev = statistics.stdev(amounts)
        except statistics.StatisticsError:
            stdev = 0.0
        if stdev == 0:
            continue
        for item in items:
            amt = float(item["amount"])
            z = (amt - mean) / stdev
            if z >= z_threshold and amt >= mean * 1.8:
                flagged.append({
                    "id": item.get("id"),
                    "category": cat,
                    "amount": amt,
                    "description": item.get("description", ""),
                    "date": item["date"].isoformat() if hasattr(item["date"], "isoformat") else item["date"],
                    "typical_amount": round(mean, 2),
                    "message": (
                        f"A {cat} transaction of KSh {amt:,.0f} ({item.get('description', 'no description')}) "
                        f"is unusually large next to your typical {cat} transaction of around KSh {mean:,.0f}."
                    ),
                })
    flagged.sort(key=lambda f: -f["amount"])
    return flagged


def savings_rate(total_income: float, total_expense: float) -> float:
    if total_income <= 0:
        return 0.0
    return round(100 * (total_income - total_expense) / total_income, 1)
