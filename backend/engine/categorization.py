"""
backend/engine/categorization.py

Automatic expense categorisation by keyword matching against the
transaction description. Keywords lean on common Kenyan spending
vocabulary (matatu fares, M-Pesa-adjacent terms, local retailers) as well
as generic English terms, since this is the kind of free-text a real user
would type.

CATEGORIES is the fixed, ordered set of categories the whole application
uses - the dashboard, budgets, reports and chatbot all reference these same
names, so adding a category means updating it in exactly one place.
"""

from __future__ import annotations

CATEGORIES = [
    "Food",
    "Transport",
    "Rent/Housing",
    "Education",
    "Entertainment",
    "Healthcare",
    "Utilities",
    "Shopping & Personal",
    "Savings & Investments",
    "Other",
]

# Benchmark buckets for the 50/30/20 (needs/wants/savings) guideline used in
# recommendations.py. "Other" is deliberately left out of "needs" so it
# doesn't get a free pass - it is folded into "wants" for benchmarking.
NEEDS_CATEGORIES = {"Food", "Transport", "Rent/Housing", "Education", "Healthcare", "Utilities"}
WANTS_CATEGORIES = {"Entertainment", "Shopping & Personal", "Other"}
SAVINGS_CATEGORIES = {"Savings & Investments"}

_KEYWORDS = {
    "Food": [
        "food", "grocery", "groceries", "supermarket", "restaurant", "lunch", "dinner",
        "breakfast", "eatery", "butchery", "market", "mboga", "naivas", "carrefour",
        "quickmart", "chandarana", "java", "kfc", "chicken", "eat out", "snack", "cafe",
    ],
    "Transport": [
        "transport", "matatu", "fare", "uber", "bolt", "taxi", "fuel", "petrol", "diesel",
        "bus", "sgr", "boda", "parking", "flight", "air ticket", "train",
    ],
    "Rent/Housing": ["rent", "house rent", "landlord", "mortgage", "housing", "apartment"],
    "Education": [
        "school fees", "fees", "tuition", "books", "stationery", "course", "exam", "college",
        "university fee", "training",
    ],
    "Entertainment": [
        "movie", "cinema", "netflix", "showmax", "spotify", "club", "bar", "party", "bet",
        "betting", "game", "concert", "outing", "dstv", "subscription",
    ],
    "Healthcare": [
        "hospital", "clinic", "doctor", "medicine", "pharmacy", "nhif", "sha", "medical",
        "dentist", "health insurance", "checkup", "drugs",
    ],
    "Utilities": [
        "electricity", "kplc", "water bill", "wifi", "internet", "airtime", "bundles",
        "gas", "cooking gas", "garbage", "utility", "power",
    ],
    "Shopping & Personal": [
        "clothes", "shopping", "salon", "barber", "cosmetics", "shoes", "hair", "mall",
    ],
    "Savings & Investments": [
        "savings", "chama", "sacco", "investment", "stocks", "mmf", "money market",
        "treasury", "bond", "lock savings",
    ],
}


def categorize(description: str) -> str:
    """Return the best-matching category for a free-text expense description."""
    text = (description or "").lower()
    for category, keywords in _KEYWORDS.items():
        if any(kw in text for kw in keywords):
            return category
    return "Other"
