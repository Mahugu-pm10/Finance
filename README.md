# Kiasi — AI-Powered Personal Finance Management Agent

*"Kiasi" is Swahili for "amount" / "moderation" - fitting for a budgeting assistant.*

A web application that behaves like an intelligent personal financial
advisor: a user records income and daily expenses, and Kiasi categorises
transactions automatically, analyses spending behaviour, flags unusual or
unnecessary expenditure, compares spending against budgets, forecasts
future expenses, and answers real questions about the user's own money -
always hedged as estimates, never as guarantees.

This is one of three independent applications in this assignment. It has its
own backend, frontend, dependencies and database, and runs completely on its
own.

## Why this is genuine decision support, not a CRUD dashboard

- **Automatic categorisation** (`backend/engine/categorization.py`):
  keyword-based matching against the transaction description (covering
  common Kenyan spending vocabulary - matatu fares, KPLC tokens, Naivas,
  M-Pesa-adjacent terms) assigns a category without the user doing it
  manually, with a live preview as you type and the ability to override it.
- **Two independent, complementary anomaly detectors**
  (`backend/engine/analysis.py`): one compares a category's spend this
  month against *that category's own historical average*, catching a
  gradually-rising pattern (demonstrated by the "Mercy" demo account);
  the other flags a single transaction that is a statistical outlier
  against that category's *own typical transaction size*, catching a
  one-off unusual purchase even with no prior-month history to compare
  against. A corner case worth knowing: with very few transactions in a
  category, a single large one can mathematically never be flagged by a
  z-score test regardless of how extreme it is - the chosen threshold
  (1.3, documented in the code) is deliberately set below that ceiling.
- **Rule-of-thumb benchmarking** (`backend/engine/recommendations.py`):
  spending-as-%-of-income thresholds and the well-known 50/30/20
  needs/wants/savings guideline give the user a reference point, always
  presented as a commonly-used guideline rather than a personalised
  verdict.
- **Transparent forecasting** (`backend/engine/predictor.py`): a trend
  through recorded months projects next month's expenses and savings
  capacity over a stated number of months, every output explicitly hedged
  as an estimate - the assignment specifically requires that financial
  predictions are never presented as guaranteed outcomes.
- **Conversational assistant with real follow-up questions**
  (`backend/engine/chatbot.py`): "Can I afford to buy a laptop next
  month?" has no price in it, so Kiasi asks for one and remembers it is
  waiting for an answer across the next message, rather than guessing a
  number.

The reasoning engine (`backend/engine/`) has **zero dependency on Flask or
the database** - see `tests/test_engine.py`, which exercises it directly.

## Features

- Account registration and login
- Income recording (amount, source, date) with full history
- Daily expense tracking with automatic categorisation (and manual override)
- Spending-by-category chart and full category breakdown
- Budget setting per category, with live over/warning/ok status
- Optional savings goal with estimated progress
- Unusual-spending and large-transaction alerts
- Next-month expense forecast with a stated confidence level
- 50/30/20 guideline comparison
- Downloadable PDF monthly financial summary report
- Interactive advisor chatbot that asks follow-up questions when it needs more information
- Three realistic seeded demo accounts (a mild deficit case, a healthy
  saver, and a sudden-spending-spike case)
- Server-side input validation with clear error messages throughout

## Project structure

```
personal-finance-management-agent/
├── backend/
│   ├── app.py                  Flask routes and application factory
│   ├── config.py
│   ├── database.py             SQLite connection handling and schema
│   ├── seed_data.py            Demo users + sample financial history
│   ├── reports.py              PDF report generation (ReportLab)
│   └── engine/
│       ├── categorization.py       Keyword-based expense categorisation
│       ├── analysis.py             Spending analysis, budgets, anomaly detection
│       ├── predictor.py            Expense/savings forecasting
│       ├── recommendations.py      Overspending flags, 50/30/20, savings plan
│       └── chatbot.py              Conversational finance assistant
├── frontend/
│   ├── templates/               Jinja2 HTML pages
│   └── static/css, static/js
├── tests/
│   └── test_engine.py           Standalone tests for the reasoning engine
├── instance/                     (SQLite database is created here at runtime)
├── run.py
├── requirements.txt
└── README.md
```

## Installation and running

Requires **Python 3.9+**.

```bash
cd personal-finance-management-agent

python3 -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate

pip install -r requirements.txt

python run.py
```

Then open **http://127.0.0.1:5003** in your browser. The database and three
demo accounts are created automatically on first run, with dates computed
relative to today so the "this month vs. history" features are always
meaningful, however long after this was built you run it.

### Running the automated tests

```bash
python -m unittest discover -s tests -v
```

27 tests cover categorisation, spending analysis, budget comparison, both
anomaly detectors, forecasting, recommendations, and the chatbot (including
the multi-turn "what does it cost?" follow-up flow).

## Demo accounts

Password for every demo account: **`demo123`**.

| Username | Name | Scenario |
|---|---|---|
| `mercy` | Mercy Njeri | 4 months of history; current month matches the assignment's own worked example almost exactly (income KSh 30,000; food KSh 12,000; transport KSh 8,000; entertainment KSh 7,000), with a rising entertainment trend that the unusual-spending detector catches, and three budget categories currently over limit |
| `brian` | Brian Otieno | Higher income, consistently within budget, healthy savings rate - the positive-reinforcement scenario |
| `alice` | Alice Wambui | A sudden entertainment spending spike with no prior-month baseline for that category - demonstrates the income-benchmark overspending check catching what the month-over-month detector structurally cannot |

## Example questions to ask the advisor chatbot

- "Can I afford to buy a laptop next month?" (try it with no price first - it will ask)
- "How much can I save in six months?"
- "Where is most of my money going?"
- "What's my savings rate?"
- "Am I over budget anywhere?"
- "What do you expect me to spend next month?"

## Design notes

- **SQLite** via the standard library (no ORM) - only Flask and ReportLab
  are third-party dependencies.
- **Currency is KSh (Kenyan Shillings)** throughout, matching the
  assignment's own example, but this is a single constant
  (`Config.CURRENCY_SYMBOL`) if a different currency label is wanted.
- **"Estimated available balance"** is calculated as total recorded income
  minus total recorded expenses - a simple, transparent proxy, not a bank
  balance integration.
- **Forecasts and projections never use the word "guaranteed"** and are
  always attached to a stated confidence level and the data they're based
  on, per the assignment's explicit requirement.

## Troubleshooting

- **Port already in use**: `PORT=5050 python run.py`.
- **Auto-categorisation guesses wrong**: pick the category manually from
  the dropdown - the keyword list in `categorization.py` is easy to extend.
- **Charts/fonts look plain**: Google Fonts and Chart.js load from a CDN,
  so an internet connection is needed in the browser (not on the server).
