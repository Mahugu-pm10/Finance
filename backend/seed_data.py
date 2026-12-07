"""
backend/seed_data.py - demonstration users and financial history for Kiasi.

Dates are computed relative to the real current date (not hardcoded), so
that "this month vs history" features (unusual-spending detection, trend
forecasts) remain meaningful no matter when the application is actually
run - a hardcoded 2026 date would silently break month-over-month
comparisons if run in a later year.

Password for every demo account: "demo123".
"""

from __future__ import annotations

from datetime import date

from werkzeug.security import generate_password_hash

from .database import now_iso

DEMO_PASSWORD = "demo123"


def _months_ago(n: int, day: int = 3) -> str:
    today = date.today()
    year, month = today.year, today.month - n
    while month <= 0:
        month += 12
        year -= 1
    return date(year, month, day).isoformat()


_USERS = [
    {
        # Mirrors the assignment's own worked example almost exactly (income 30,000;
        # food 12,000; transport 8,000; entertainment 7,000) in the current month,
        # with a rising entertainment trend over the prior three months so the
        # unusual-spending detector has something real to catch.
        "full_name": "Mercy Njeri",
        "username": "mercy",
        "incomes": [
            (29000, "Salary", _months_ago(3)),
            (30000, "Salary", _months_ago(2)),
            (30000, "Salary", _months_ago(1)),
            (30000, "Salary", _months_ago(0)),
        ],
        "expenses": [
            (10500, "Groceries - Naivas", "Food", _months_ago(3)),
            (7000, "Matatu fare", "Transport", _months_ago(3)),
            (3500, "Weekend outing", "Entertainment", _months_ago(3)),
            (6000, "House rent", "Rent/Housing", _months_ago(3)),
            (2400, "KPLC token", "Utilities", _months_ago(3)),
            (600, "Clinic visit", "Healthcare", _months_ago(3)),

            (11000, "Groceries", "Food", _months_ago(2)),
            (7500, "Matatu + boda fares", "Transport", _months_ago(2)),
            (4000, "Movie and dinner out", "Entertainment", _months_ago(2)),
            (6000, "House rent", "Rent/Housing", _months_ago(2)),
            (2500, "KPLC token", "Utilities", _months_ago(2)),
            (1000, "Pharmacy", "Healthcare", _months_ago(2)),

            (11500, "Groceries", "Food", _months_ago(1)),
            (7800, "Matatu + fuel top-up", "Transport", _months_ago(1)),
            (5500, "Club outing with friends", "Entertainment", _months_ago(1)),
            (6000, "House rent", "Rent/Housing", _months_ago(1)),
            (2600, "KPLC token", "Utilities", _months_ago(1)),
            (800, "Pharmacy", "Healthcare", _months_ago(1)),

            (12000, "Groceries", "Food", _months_ago(0)),
            (8000, "Matatu fares", "Transport", _months_ago(0)),
            (7000, "Weekend outings", "Entertainment", _months_ago(0)),
            (6000, "House rent", "Rent/Housing", _months_ago(0)),
            (2700, "KPLC token", "Utilities", _months_ago(0)),
            (1200, "Clinic visit", "Healthcare", _months_ago(0)),
        ],
        "budgets": {"Food": 10000, "Transport": 7000, "Entertainment": 5000, "Utilities": 3000},
        "goal": ("New laptop", 45000, None),
    },
    {
        # A healthy saver: comfortably within budget, high savings rate.
        "full_name": "Brian Otieno",
        "username": "brian",
        "incomes": [(60000, "Salary", _months_ago(1)), (60000, "Salary", _months_ago(0))],
        "expenses": [
            (9000, "Groceries", "Food", _months_ago(1)),
            (6000, "Fuel + matatu", "Transport", _months_ago(1)),
            (15000, "House rent", "Rent/Housing", _months_ago(1)),
            (3000, "Electricity + water", "Utilities", _months_ago(1)),
            (3000, "Dinner out", "Entertainment", _months_ago(1)),
            (15000, "SACCO contribution", "Savings & Investments", _months_ago(1)),

            (9500, "Groceries", "Food", _months_ago(0)),
            (6200, "Fuel + matatu", "Transport", _months_ago(0)),
            (15000, "House rent", "Rent/Housing", _months_ago(0)),
            (3100, "Electricity + water", "Utilities", _months_ago(0)),
            (2800, "Dinner out", "Entertainment", _months_ago(0)),
            (15000, "SACCO contribution", "Savings & Investments", _months_ago(0)),
        ],
        "budgets": {"Food": 12000, "Entertainment": 5000, "Transport": 8000},
        "goal": ("Emergency fund", 100000, None),
    },
    {
        # A sudden entertainment binge this month with no prior-month baseline for that
        # category - demonstrates the income-benchmark overspending check catching what
        # the month-over-month detector structurally cannot (a brand-new category spike).
        "full_name": "Alice Wambui",
        "username": "alice",
        "incomes": [(25000, "Business income", _months_ago(1)), (25000, "Business income", _months_ago(0))],
        "expenses": [
            (8000, "Groceries", "Food", _months_ago(1)),
            (5000, "Matatu fares", "Transport", _months_ago(1)),

            (8200, "Groceries", "Food", _months_ago(0)),
            (5100, "Matatu fares", "Transport", _months_ago(0)),
            (2000, "Friend's birthday", "Entertainment", _months_ago(0)),
            (1500, "Movie night", "Entertainment", _months_ago(0)),
            (5500, "Club outing", "Entertainment", _months_ago(0)),
        ],
        "budgets": {"Food": 9000, "Transport": 6000},
        "goal": None,
    },
]


def seed_if_empty(db) -> None:
    existing = db.execute("SELECT COUNT(*) AS n FROM users").fetchone()["n"]
    if existing:
        return

    password_hash = generate_password_hash(DEMO_PASSWORD)
    for u in _USERS:
        cur = db.execute(
            "INSERT INTO users (full_name, username, password_hash, created_at) VALUES (?, ?, ?, ?)",
            (u["full_name"], u["username"], password_hash, now_iso()),
        )
        user_id = cur.lastrowid

        for amount, source, entry_date in u["incomes"]:
            db.execute(
                "INSERT INTO incomes (user_id, amount, source, entry_date, created_at) VALUES (?, ?, ?, ?, ?)",
                (user_id, amount, source, entry_date, now_iso()),
            )
        for amount, description, category, entry_date in u["expenses"]:
            db.execute(
                "INSERT INTO expenses (user_id, amount, description, category, entry_date, created_at) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                (user_id, amount, description, category, entry_date, now_iso()),
            )
        for category, limit in u["budgets"].items():
            db.execute(
                "INSERT INTO budgets (user_id, category, monthly_limit) VALUES (?, ?, ?)",
                (user_id, category, limit),
            )
        if u["goal"]:
            label, target_amount, target_date = u["goal"]
            db.execute(
                "INSERT INTO savings_goals (user_id, label, target_amount, target_date, created_at) "
                "VALUES (?, ?, ?, ?, ?)",
                (user_id, label, target_amount, target_date, now_iso()),
            )
    db.commit()
