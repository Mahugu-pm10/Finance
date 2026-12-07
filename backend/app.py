"""
backend/app.py - Flask application factory and routes for Kiasi, the AI
Personal Finance Management Agent.
"""

from __future__ import annotations

from datetime import datetime
from functools import wraps

from flask import Flask, flash, g, jsonify, redirect, render_template, request, send_file, session, url_for
from werkzeug.security import check_password_hash, generate_password_hash

from . import database
from .config import Config
from .engine import analysis, categorization, chatbot, predictor, recommendations


def create_app():
    app = Flask(__name__, template_folder="../frontend/templates", static_folder="../frontend/static")
    app.config.from_object(Config)
    database.init_app(app)

    # ------------------------------------------------------------------ #
    def login_required(view):
        @wraps(view)
        def wrapped(*args, **kwargs):
            if g.user is None:
                flash("Please log in to continue.", "error")
                return redirect(url_for("login"))
            return view(*args, **kwargs)
        return wrapped

    @app.before_request
    def load_logged_in_user():
        user_id = session.get("user_id")
        g.user = None
        if user_id is not None:
            db = database.get_db()
            g.user = db.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()

    @app.context_processor
    def inject_globals():
        return {"current_user": g.get("user"), "currency": Config.CURRENCY_SYMBOL,
                "categories": categorization.CATEGORIES}

    def _parse_date(s: str):
        return datetime.strptime(s, "%Y-%m-%d").date()

    def fetch_incomes(user_id):
        rows = database.get_db().execute(
            "SELECT * FROM incomes WHERE user_id = ? ORDER BY entry_date DESC, id DESC", (user_id,)
        ).fetchall()
        # "date" (a parsed date object) is what analysis.py's monthly_totals/month_key expect;
        # "entry_date" (the original string) is kept too since templates display it directly.
        return [{**dict(r), "date": _parse_date(r["entry_date"])} for r in rows]

    def fetch_expenses(user_id):
        rows = database.get_db().execute(
            "SELECT * FROM expenses WHERE user_id = ? ORDER BY entry_date DESC, id DESC", (user_id,)
        ).fetchall()
        return [{**dict(r), "date": _parse_date(r["entry_date"])} for r in rows]

    def fetch_budgets(user_id) -> dict:
        rows = database.get_db().execute(
            "SELECT category, monthly_limit FROM budgets WHERE user_id = ?", (user_id,)
        ).fetchall()
        return {r["category"]: r["monthly_limit"] for r in rows}

    def fetch_goal(user_id):
        row = database.get_db().execute(
            "SELECT * FROM savings_goals WHERE user_id = ? ORDER BY id DESC LIMIT 1", (user_id,)
        ).fetchone()
        return dict(row) if row else None

    def build_context(user_id) -> dict:
        incomes = fetch_incomes(user_id)
        expenses = fetch_expenses(user_id)
        has_data = bool(incomes or expenses)
        if not has_data:
            return {"has_data": False}

        total_income = sum(i["amount"] for i in incomes)
        total_expense = sum(e["amount"] for e in expenses)

        income_monthly = analysis.monthly_totals(incomes)
        expense_entries_for_months = [{"date": e["date"], "amount": e["amount"]} for e in expenses]
        expense_monthly = analysis.monthly_totals(expense_entries_for_months)
        all_months = set(income_monthly) | set(expense_monthly)
        n_months_history = len(all_months) or 1

        avg_monthly_income = (sum(income_monthly.values()) / len(income_monthly)) if income_monthly else 0.0
        avg_monthly_expense = (sum(expense_monthly.values()) / len(expense_monthly)) if expense_monthly else 0.0

        cat_totals = analysis.category_totals(expenses)
        current_key = analysis.current_month_key()
        current_cat_totals = {}
        for e in expenses:
            if analysis.month_key(e["date"]) == current_key:
                current_cat_totals[e["category"]] = current_cat_totals.get(e["category"], 0.0) + e["amount"]

        budgets = fetch_budgets(user_id)
        budget_status = analysis.spending_vs_budget(current_cat_totals, budgets)
        unusual_spending = analysis.detect_unusual_category_spending(expenses)
        large_transactions = analysis.detect_large_transactions(expenses)
        rate = analysis.savings_rate(total_income, total_expense)
        overspending = recommendations.identify_overspending(cat_totals, avg_monthly_income or total_income)
        split = recommendations.fifty_thirty_twenty_breakdown(cat_totals, avg_monthly_income or total_income)
        forecast = predictor.predict_next_month_total(expense_monthly, exclude_current=current_key)
        savings_plan = recommendations.generate_savings_plan(
            overspending, budget_status, unusual_spending, large_transactions, rate
        )

        return {
            "has_data": True,
            "incomes": incomes, "expenses": expenses,
            "total_income": total_income, "total_expense": total_expense,
            "avg_monthly_income": avg_monthly_income, "avg_monthly_expense": avg_monthly_expense,
            "n_months_history": n_months_history,
            "estimated_available_balance": total_income - total_expense,
            "category_totals": cat_totals,
            "current_month_category_totals": current_cat_totals,
            "budgets": budgets, "budget_status": budget_status,
            "unusual_spending": unusual_spending, "large_transactions": large_transactions,
            "savings_rate": rate, "overspending": overspending,
            "fifty_thirty_twenty": split, "expense_forecast": forecast, "savings_plan": savings_plan,
            "goal": fetch_goal(user_id),
        }

    # ------------------------------------------------------------------ #
    # Public pages
    # ------------------------------------------------------------------ #
    @app.route("/")
    def landing():
        if g.user is not None:
            return redirect(url_for("dashboard"))
        return render_template("landing.html")

    @app.route("/register", methods=["GET", "POST"])
    def register():
        if g.user is not None:
            return redirect(url_for("dashboard"))
        if request.method == "POST":
            full_name = request.form.get("full_name", "").strip()
            username = request.form.get("username", "").strip().lower()
            password = request.form.get("password", "")
            confirm = request.form.get("confirm_password", "")

            errors = []
            if len(full_name) < 2:
                errors.append("Please enter your full name.")
            if len(username) < 3:
                errors.append("Username must be at least 3 characters.")
            if len(password) < 4:
                errors.append("Password must be at least 4 characters.")
            if password != confirm:
                errors.append("Passwords do not match.")

            if not errors:
                db = database.get_db()
                if db.execute("SELECT id FROM users WHERE username = ?", (username,)).fetchone():
                    errors.append(f"Username '{username}' is already taken.")

            if errors:
                for e in errors:
                    flash(e, "error")
                return render_template("register.html", form=request.form)

            db = database.get_db()
            cur = db.execute(
                "INSERT INTO users (full_name, username, password_hash, created_at) VALUES (?, ?, ?, ?)",
                (full_name, username, generate_password_hash(password), database.now_iso()),
            )
            db.commit()
            session.clear()
            session["user_id"] = cur.lastrowid
            flash(f"Welcome, {full_name}. Let's record your income.", "success")
            return redirect(url_for("income"))

        return render_template("register.html", form={})

    @app.route("/login", methods=["GET", "POST"])
    def login():
        if g.user is not None:
            return redirect(url_for("dashboard"))
        if request.method == "POST":
            username = request.form.get("username", "").strip().lower()
            password = request.form.get("password", "")
            db = database.get_db()
            user = db.execute("SELECT * FROM users WHERE username = ?", (username,)).fetchone()
            if user is None or not check_password_hash(user["password_hash"], password):
                flash("Incorrect username or password.", "error")
                return render_template("login.html", username=username)
            session.clear()
            session["user_id"] = user["id"]
            return redirect(url_for("dashboard"))
        return render_template("login.html", username="")

    @app.route("/logout")
    def logout():
        session.clear()
        return redirect(url_for("landing"))

    @app.route("/demo-login/<username>")
    def demo_login(username):
        db = database.get_db()
        user = db.execute("SELECT * FROM users WHERE username = ?", (username,)).fetchone()
        if user is None:
            flash("Demo account not found.", "error")
            return redirect(url_for("landing"))
        session.clear()
        session["user_id"] = user["id"]
        return redirect(url_for("dashboard"))

    # ------------------------------------------------------------------ #
    # Authenticated pages
    # ------------------------------------------------------------------ #
    @app.route("/dashboard")
    @login_required
    def dashboard():
        ctx = build_context(g.user["id"])
        return render_template("dashboard.html", ctx=ctx)

    @app.route("/income", methods=["GET", "POST"])
    @login_required
    def income():
        if request.method == "POST":
            amount_raw = request.form.get("amount", "").strip()
            source = request.form.get("source", "").strip() or "Income"
            entry_date_raw = request.form.get("entry_date", "")

            errors = []
            try:
                amount = float(amount_raw)
                if amount <= 0:
                    errors.append("Amount must be greater than zero.")
            except ValueError:
                errors.append("Please enter a valid amount.")
                amount = None
            try:
                entry_date = _parse_date(entry_date_raw)
                if entry_date > datetime.today().date():
                    errors.append("Date cannot be in the future.")
            except ValueError:
                errors.append("Please enter a valid date.")
                entry_date = None

            if errors:
                for e in errors:
                    flash(e, "error")
            else:
                db = database.get_db()
                db.execute(
                    "INSERT INTO incomes (user_id, amount, source, entry_date, created_at) VALUES (?, ?, ?, ?, ?)",
                    (g.user["id"], amount, source, entry_date.isoformat(), database.now_iso()),
                )
                db.commit()
                flash(f"Recorded income of {Config.CURRENCY_SYMBOL} {amount:,.0f}.", "success")
                return redirect(url_for("income"))

        return render_template("income.html", incomes=fetch_incomes(g.user["id"]), form=request.form)

    @app.route("/income/delete/<int:income_id>", methods=["POST"])
    @login_required
    def delete_income(income_id):
        db = database.get_db()
        db.execute("DELETE FROM incomes WHERE id = ? AND user_id = ?", (income_id, g.user["id"]))
        db.commit()
        flash("Income entry deleted.", "success")
        return redirect(url_for("income"))

    @app.route("/expenses", methods=["GET", "POST"])
    @login_required
    def expenses():
        if request.method == "POST":
            amount_raw = request.form.get("amount", "").strip()
            description = request.form.get("description", "").strip()
            category_choice = request.form.get("category", "auto")
            entry_date_raw = request.form.get("entry_date", "")

            errors = []
            if not description:
                errors.append("Please enter a short description of the expense.")
            try:
                amount = float(amount_raw)
                if amount <= 0:
                    errors.append("Amount must be greater than zero.")
            except ValueError:
                errors.append("Please enter a valid amount.")
                amount = None
            try:
                entry_date = _parse_date(entry_date_raw)
                if entry_date > datetime.today().date():
                    errors.append("Date cannot be in the future.")
            except ValueError:
                errors.append("Please enter a valid date.")
                entry_date = None

            if errors:
                for e in errors:
                    flash(e, "error")
            else:
                category = (
                    categorization.categorize(description)
                    if category_choice == "auto" else category_choice
                )
                if category not in categorization.CATEGORIES:
                    category = "Other"
                db = database.get_db()
                db.execute(
                    "INSERT INTO expenses (user_id, amount, description, category, entry_date, created_at) "
                    "VALUES (?, ?, ?, ?, ?, ?)",
                    (g.user["id"], amount, description, category, entry_date.isoformat(), database.now_iso()),
                )
                db.commit()
                flash(f"Recorded {Config.CURRENCY_SYMBOL} {amount:,.0f} under '{category}'.", "success")
                return redirect(url_for("expenses"))

        return render_template("expenses.html", expenses=fetch_expenses(g.user["id"]), form=request.form)

    @app.route("/expenses/delete/<int:expense_id>", methods=["POST"])
    @login_required
    def delete_expense(expense_id):
        db = database.get_db()
        db.execute("DELETE FROM expenses WHERE id = ? AND user_id = ?", (expense_id, g.user["id"]))
        db.commit()
        flash("Expense deleted.", "success")
        return redirect(url_for("expenses"))

    @app.route("/api/categorize")
    @login_required
    def api_categorize():
        description = request.args.get("description", "")
        return jsonify({"category": categorization.categorize(description)})

    @app.route("/budgets", methods=["GET", "POST"])
    @login_required
    def budgets():
        if request.method == "POST":
            db = database.get_db()
            saved = 0
            for category in categorization.CATEGORIES:
                raw = request.form.get(f"limit_{category}", "").strip()
                if not raw:
                    continue
                try:
                    limit = float(raw)
                except ValueError:
                    flash(f"'{raw}' is not a valid budget for {category}.", "error")
                    continue
                if limit <= 0:
                    db.execute("DELETE FROM budgets WHERE user_id = ? AND category = ?", (g.user["id"], category))
                    continue
                db.execute(
                    "INSERT INTO budgets (user_id, category, monthly_limit) VALUES (?, ?, ?) "
                    "ON CONFLICT(user_id, category) DO UPDATE SET monthly_limit = excluded.monthly_limit",
                    (g.user["id"], category, limit),
                )
                saved += 1

            goal_label = request.form.get("goal_label", "").strip()
            goal_amount_raw = request.form.get("goal_amount", "").strip()
            goal_date = request.form.get("goal_date", "").strip() or None
            if goal_label and goal_amount_raw:
                try:
                    goal_amount = float(goal_amount_raw)
                    db.execute(
                        "INSERT INTO savings_goals (user_id, label, target_amount, target_date, created_at) "
                        "VALUES (?, ?, ?, ?, ?)",
                        (g.user["id"], goal_label, goal_amount, goal_date, database.now_iso()),
                    )
                except ValueError:
                    flash("Goal amount must be a valid number.", "error")

            db.commit()
            flash("Budgets updated.", "success")
            return redirect(url_for("budgets"))

        return render_template(
            "budgets.html", current_budgets=fetch_budgets(g.user["id"]), goal=fetch_goal(g.user["id"]),
        )

    @app.route("/advisor")
    @login_required
    def advisor():
        db = database.get_db()
        history = db.execute(
            "SELECT * FROM chat_messages WHERE user_id = ? ORDER BY id", (g.user["id"],)
        ).fetchall()
        ctx = build_context(g.user["id"])
        suggestions = chatbot.starter_suggestions(ctx)
        return render_template("advisor.html", history=history, suggestions=suggestions)

    @app.route("/report.pdf")
    @login_required
    def report_pdf():
        from .reports import generate_pdf_report

        ctx = build_context(g.user["id"])
        buf = generate_pdf_report(dict(g.user), ctx, currency=Config.CURRENCY_SYMBOL)
        filename = f"Kiasi_Report_{g.user['username']}.pdf"
        return send_file(buf, mimetype="application/pdf", as_attachment=True, download_name=filename)

    # ------------------------------------------------------------------ #
    # JSON API
    # ------------------------------------------------------------------ #
    @app.route("/api/chat", methods=["POST"])
    @login_required
    def api_chat():
        payload = request.get_json(silent=True) or {}
        message = (payload.get("message") or "").strip()
        if not message:
            return jsonify({"error": "Empty message."}), 400
        if len(message) > 500:
            return jsonify({"error": "Message is too long (500 characters max)."}), 400

        ctx = build_context(g.user["id"])
        pending = session.get("pending_intent")
        result = chatbot.answer(message, ctx, pending=pending)
        session["pending_intent"] = result.get("pending")

        db = database.get_db()
        db.execute(
            "INSERT INTO chat_messages (user_id, sender, message, created_at) VALUES (?, 'user', ?, ?)",
            (g.user["id"], message, database.now_iso()),
        )
        db.execute(
            "INSERT INTO chat_messages (user_id, sender, message, created_at) VALUES (?, 'advisor', ?, ?)",
            (g.user["id"], result["reply"], database.now_iso()),
        )
        db.commit()
        return jsonify({"reply": result["reply"]})

    @app.errorhandler(404)
    def not_found(_e):
        return render_template("error.html", code=404, message="Page not found."), 404

    @app.errorhandler(500)
    def server_error(_e):
        return render_template("error.html", code=500, message="Something went wrong on our end."), 500

    return app
