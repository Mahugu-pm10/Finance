"""
backend/engine/chatbot.py

Rule-based conversational layer for Kiasi. As with the other two
applications, this detects intent by pattern matching and answers from the
user's own computed analysis bundle - never a generic response. It also
demonstrates the assignment's "ask follow-up questions when information is
insufficient" requirement concretely: "Can I afford a laptop?" has no price
in it, so the bot asks for one and remembers that it's waiting for an
answer across the next message (the `pending` mechanism below), rather than
guessing a number.
"""

from __future__ import annotations

import re

from . import predictor

_GREETING = re.compile(r"\b(hi|hello|hey|good (morning|afternoon|evening))\b", re.I)
_THANKS = re.compile(r"\b(thanks|thank you|asante|appreciate it)\b", re.I)
_BYE = re.compile(r"\b(bye|goodbye|see you|that'?s all)\b", re.I)
_HELP = re.compile(r"\b(help|what can you (do|answer)|options|what should i ask)\b", re.I)

_AFFORD = re.compile(r"\b(afford|can i (buy|get|purchase))\b", re.I)
_SAVE_OVER_TIME = re.compile(r"\b(how much (can|will) i save|save.*(month|year))\b", re.I)
_WHERE_MONEY = re.compile(r"\b(where.*(money|cash).*going|what am i spending (most|the most) on)\b", re.I)
_SAVINGS_RATE = re.compile(r"\b(savings? rate|how much (am i|do i) sav)\b", re.I)
_BUDGET_STATUS = re.compile(r"\b(budget|over.?spen|under.?spen)\b", re.I)
_FORECAST = re.compile(r"\b(predict|forecast|next month|expect to spend)\b", re.I)
_OVERALL = re.compile(r"\b(how am i doing|overview|summary|financial (health|status))\b", re.I)

_AMOUNT_RE = re.compile(r"(?:ksh|kes|sh\.?)?\s*([\d][\d,]*(?:\.\d+)?)\s*(k\b)?", re.I)
_WORD_NUMBERS = {
    "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7,
    "eight": 8, "nine": 9, "ten": 10, "eleven": 11, "twelve": 12,
}
_MONTHS_RE = re.compile(
    r"(\d+|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve)\s*month", re.I
)


def _extract_amount(text: str) -> float | None:
    best = None
    for num_str, k_suffix in _AMOUNT_RE.findall(text):
        try:
            val = float(num_str.replace(",", ""))
        except ValueError:
            continue
        if k_suffix:
            val *= 1000
        if best is None or val > best:
            best = val
    return best


def _extract_months(text: str) -> int | None:
    m = _MONTHS_RE.search(text)
    if not m:
        return None
    token = m.group(1).lower()
    if token.isdigit():
        return max(1, min(60, int(token)))
    return _WORD_NUMBERS.get(token)


def starter_suggestions(context: dict) -> list[str]:
    if not context.get("has_data"):
        return ["How do I record my first income and expenses?"]
    return [
        "Where is most of my money going?",
        "How much can I save in 6 months?",
        "Am I over budget anywhere?",
    ][:4]


def answer(message: str, context: dict, pending: dict | None = None) -> dict:
    if not context.get("has_data"):
        return {
            "reply": (
                "I don't have any income or expenses on file for you yet, so I can't give data-backed "
                "advice. Please record your monthly income and a few expenses on the relevant pages, "
                "and I'll be able to analyse your spending and answer questions like these."
            ),
            "pending": None,
        }

    msg = message.strip()
    if not msg:
        return {"reply": "Go ahead and ask me something about your finances - for example, "
                          "\"Where is most of my money going?\"", "pending": pending}

    # Resolve a pending "what does it cost?" follow-up before anything else.
    if pending and pending.get("type") == "afford_amount":
        amount = _extract_amount(msg)
        if amount:
            result = predictor.can_afford(
                amount, context["avg_monthly_income"], context["avg_monthly_expense"],
                context["estimated_available_balance"],
            )
            return {"reply": result["explanation"], "pending": None}
        # Didn't look like an amount - fall through to normal routing below,
        # but keep the pending question alive in case their next message answers it.

    if _GREETING.search(msg) and len(msg) < 40:
        return {"reply": "Hello. Ask me about your spending, budget, savings rate, or whether you can "
                          "afford something - I'll answer from your actual recorded income and expenses.",
                "pending": pending}
    if _THANKS.search(msg) and len(msg) < 40:
        return {"reply": "You're welcome. Keep recording your expenses and I'll keep the analysis current.",
                "pending": None}
    if _BYE.search(msg) and len(msg) < 40:
        return {"reply": "Take care of your money. Come back any time you add new records.", "pending": None}
    if _HELP.search(msg):
        return {
            "reply": (
                "You can ask me things like:\n"
                "- \"Can I afford to buy a laptop next month?\"\n"
                "- \"How much can I save in six months?\"\n"
                "- \"Where is most of my money going?\"\n"
                "- \"What's my savings rate?\"\n"
                "- \"Am I over budget anywhere?\"\n"
                "- \"What do you expect me to spend next month?\""
            ),
            "pending": pending,
        }

    if _AFFORD.search(msg):
        amount = _extract_amount(msg)
        if amount is None:
            return {
                "reply": "What's the approximate cost of that? Tell me a number (e.g. \"KSh 25,000\") "
                         "and I'll check it against your income and spending pattern.",
                "pending": {"type": "afford_amount"},
            }
        result = predictor.can_afford(
            amount, context["avg_monthly_income"], context["avg_monthly_expense"],
            context["estimated_available_balance"],
        )
        return {"reply": result["explanation"], "pending": None}

    if _SAVE_OVER_TIME.search(msg):
        months = _extract_months(msg) or 1
        result = predictor.predict_savings_over_months(
            context["avg_monthly_income"], context["avg_monthly_expense"], months, context["n_months_history"],
        )
        return {"reply": result["explanation"], "pending": None}

    if _WHERE_MONEY.search(msg):
        cats = context["category_totals"]
        if not cats:
            return {"reply": "No expenses are recorded yet, so there's nothing to break down.", "pending": None}
        top3 = cats[:3]
        parts = [f"{c['category']} (KSh {c['total']:,.0f}, {c['percent_of_total']:.0f}%)" for c in top3]
        return {"reply": "Your biggest spending categories are: " + "; ".join(parts) + ".", "pending": None}

    if _SAVINGS_RATE.search(msg) or _OVERALL.search(msg):
        rate = context["savings_rate"]
        lines = [
            f"Your savings rate is {rate:.0f}% (income KSh {context['total_income']:,.0f} vs expenses "
            f"KSh {context['total_expense']:,.0f} recorded so far)."
        ]
        if context["budget_status"]:
            over = [b for b in context["budget_status"] if b["status"] == "over"]
            if over:
                lines.append(f"You're currently over budget in: {', '.join(b['category'] for b in over)}.")
        return {"reply": " ".join(lines), "pending": None}

    if _BUDGET_STATUS.search(msg):
        if not context["budget_status"]:
            return {"reply": "No budgets have been set yet. Set a monthly budget per category on the "
                             "Budgets page and I can track your progress against it.", "pending": None}
        lines = []
        for b in context["budget_status"]:
            lines.append(f"{b['category']}: KSh {b['spent']:,.0f} of KSh {b['limit']:,.0f} "
                         f"({b['percent_used']:.0f}%, {b['status']})")
        return {"reply": "Budget status - " + "; ".join(lines) + ".", "pending": None}

    if _FORECAST.search(msg):
        pred = context["expense_forecast"]
        if pred["status"] != "ok":
            return {"reply": pred["message"], "pending": None}
        return {"reply": pred["explanation"], "pending": None}

    # Fallback
    return {
        "reply": (
            "I didn't quite catch that. I can discuss where your money is going, your savings rate, "
            "budget status, a forecast for next month, or whether you can afford something specific - "
            "for example: \"Can I afford to buy a laptop next month?\""
        ),
        "pending": pending,
    }
