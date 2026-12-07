"""
backend/engine/predictor.py

Forecasts future expenses and savings capacity from the user's own recorded
history. As with the other two applications, this is a transparent
statistical projection (historical average, with a linear trend adjustment
once enough months are on record) rather than a machine-learning black box,
and every forecast is phrased as an estimate - the assignment explicitly
requires that financial predictions never be presented as guaranteed
outcomes.
"""

from __future__ import annotations

from typing import Sequence


def _linear_trend(points: Sequence[tuple]) -> dict | None:
    n = len(points)
    if n < 2:
        return None
    mean_x = sum(p[0] for p in points) / n
    mean_y = sum(p[1] for p in points) / n
    num = sum((p[0] - mean_x) * (p[1] - mean_y) for p in points)
    den = sum((p[0] - mean_x) ** 2 for p in points)
    if den == 0:
        return {"slope": 0.0, "intercept": mean_y}
    slope = num / den
    return {"slope": slope, "intercept": mean_y - slope * mean_x}


def _confidence(n_months: int) -> str:
    if n_months >= 4:
        return "Good"
    if n_months >= 2:
        return "Moderate"
    return "Low"


def predict_next_month_total(monthly_totals: dict[str, float], exclude_current: str | None = None) -> dict:
    """
    Project next month's total from however many complete months of history
    are available, ordered chronologically by month key ("YYYY-MM" sorts
    correctly as a string). The current, still-in-progress month is
    excluded by default, since an incomplete month would understate the
    real monthly total and bias the projection downward.
    """
    months = sorted(m for m in monthly_totals if m != exclude_current)
    if not months:
        return {"status": "insufficient_data", "message": "Not enough recorded history yet to forecast."}

    values = [monthly_totals[m] for m in months]

    if len(months) == 1:
        return {
            "status": "ok", "predicted_total": round(values[0], 2), "confidence": "Low",
            "method": "single-month carry-forward",
            "explanation": (
                f"Only one complete month ({months[0]}) is on record, so this simply carries that "
                f"month's total of KSh {values[0]:,.0f} forward as the estimate. Record another month "
                f"for a trend-based forecast."
            ),
        }

    points = list(enumerate(values))
    fit = _linear_trend(points)
    predicted = max(0.0, fit["slope"] * len(points) + fit["intercept"])
    return {
        "status": "ok", "predicted_total": round(predicted, 2), "confidence": _confidence(len(months)),
        "method": "linear trend across recorded months",
        "explanation": (
            f"Based on a trend through your {len(months)} recorded months (change of "
            f"KSh {fit['slope']:+,.0f} per month), next month's total is projected at about "
            f"KSh {predicted:,.0f}. This is an estimate from historical pattern, not a guaranteed figure."
        ),
    }


def predict_savings_over_months(avg_monthly_income: float, avg_monthly_expense: float, months: int,
                                 n_months_history: int) -> dict:
    net_monthly = avg_monthly_income - avg_monthly_expense
    projected = net_monthly * months
    return {
        "months": months,
        "net_monthly": round(net_monthly, 2),
        "projected_total": round(projected, 2),
        "confidence": _confidence(n_months_history),
        "explanation": (
            (
                f"Based on your average monthly income of KSh {avg_monthly_income:,.0f} and average "
                f"monthly expenses of KSh {avg_monthly_expense:,.0f} over your recorded history, you "
                f"typically have about KSh {net_monthly:,.0f} left over each month. If that pattern "
                f"continues for {months} month(s), you could save approximately KSh {projected:,.0f}."
            ) if net_monthly >= 0 else (
                f"Based on your recorded history, your average monthly expenses (KSh "
                f"{avg_monthly_expense:,.0f}) currently exceed your average monthly income (KSh "
                f"{avg_monthly_income:,.0f}) by about KSh {abs(net_monthly):,.0f}. At this rate, "
                f"continuing for {months} month(s) would increase a shortfall rather than build savings, "
                f"so reducing spending or increasing income is the priority before setting a savings target."
            )
        ) + " This is an estimate based on past patterns, not a guaranteed outcome - a change in income, "
            "expenses or circumstances will change the real result.",
    }


def can_afford(amount: float, avg_monthly_income: float, avg_monthly_expense: float,
               current_balance_estimate: float) -> dict:
    """
    Reasoned affordability check for a one-off purchase, using projected
    near-term disposable funds rather than just the user's current balance,
    since next month's committed expenses matter as much as this month's
    leftover cash.
    """
    monthly_net = avg_monthly_income - avg_monthly_expense
    if amount <= current_balance_estimate:
        verdict = "yes"
        explanation = (
            f"Your estimated available balance (KSh {current_balance_estimate:,.0f}) already covers "
            f"KSh {amount:,.0f}, based on your recorded income and expenses so far."
        )
    elif monthly_net > 0:
        shortfall = amount - current_balance_estimate
        months_needed = shortfall / monthly_net
        verdict = "not yet"
        explanation = (
            f"Your estimated available balance (KSh {current_balance_estimate:,.0f}) doesn't yet cover "
            f"KSh {amount:,.0f}. At your average monthly net of KSh {monthly_net:,.0f}, saving the "
            f"remaining KSh {shortfall:,.0f} would take roughly {months_needed:.1f} more month(s) if "
            f"nothing else changes."
        )
    else:
        verdict = "not currently"
        explanation = (
            f"Your estimated available balance (KSh {current_balance_estimate:,.0f}) doesn't cover KSh "
            f"{amount:,.0f}, and your average monthly expenses currently exceed your average income, so "
            f"this isn't building toward it either. Reducing spending in a specific category would need "
            f"to come first."
        )
    return {"verdict": verdict, "amount": amount, "explanation": explanation}
