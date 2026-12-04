# Fundflow
A personal finance and investment tracker built with Python, Flask, and SQLite.
# FundFlow

A full-stack personal finance, expense, and investment tracking web application built with Python, Flask, and SQLite. Designed to separate daily burn-rate spending from long-term wealth building, FundFlow provides clean financial analytics, custom visual breakdowns, and a bank-statement reconciliation workflow.

---

## Features

- **Separated Financial Pillars:** Track **Income**, **Expenses**, **Savings**, and **Investments** independently so capital allocation doesn't distort your true daily burn rate.
- **Full Transaction CRUD:** Create, read, update, and delete transactions with date, description, category, and type filtering.
- **Interactive Financial Charts:** Dynamic category and cash-flow visualizations powered by Chart.js to monitor spending patterns at a glance.
- **Custom Themes & Responsive UI:** Clean, dark-mode-ready editorial interface built with custom CSS3 and vanilla JavaScript.

---

## Tech Stack

| Layer | Technologies |
| :--- | :--- |
| **Backend** | Python 3, Flask, Jinja2 |
| **Database** | SQLite, SQL |
| **Frontend** | HTML5, CSS3, Vanilla JavaScript, Chart.js |

---

## Project Structure

```text
fundflow/
├── app.py                  # Main Flask application & routes
├── reconcile_spending.py   # Bank CSV reconciliation utility
├── fundflow.db             # SQLite database (auto-generated on first run)
├── requirements.txt        # Python dependencies
├── static/
│   ├── css/                # Custom stylesheets & theme variables
│   └── js/                 # Chart configurations & client-side table filters
└── templates/
    └── index.html          # Main dashboard & transaction interface
