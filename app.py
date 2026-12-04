from flask import Flask, render_template, request, redirect, url_for, session, flash, Response
from werkzeug.security import generate_password_hash, check_password_hash
from datetime import date, datetime
import calendar
import csv
import io
import random
import smtplib
from email.message import EmailMessage
from database import get_db_connection, init_db, seed_default_data

app = Flask(__name__)
app.secret_key = "wealthos_fintech_secret_key"

GMAIL_USER = ""
GMAIL_APP_PASSWORD = ""

init_db()

def send_reset_email(to_email, otp):
    print(f"\n==========================================")
    print(f"🔑 PASSWORD RESET OTP FOR {to_email}: {otp}")
    print(f"==========================================\n")
    if not GMAIL_USER or not GMAIL_APP_PASSWORD:
        return False
    try:
        msg = EmailMessage()
        msg["Subject"] = "Password Reset OTP - WealthOS"
        msg["From"] = GMAIL_USER
        msg["To"] = to_email
        msg.set_content(f"Your 6-digit password reset OTP is: {otp}")
        with smtplib.SMTP_SSL("smtp.gmail.com", 465) as s:
            s.login(GMAIL_USER, GMAIL_APP_PASSWORD)
            s.send_message(msg)
        return True
    except Exception:
        return False

def get_recent_months(count=6):
    today_dt = date.today()
    months = []
    y, m = today_dt.year, today_dt.month
    for i in range(count):
        ym = f"{y:04d}-{m:02d}"
        label = "This Month" if i == 0 else ("Last Month" if i == 1 else datetime(y, m, 1).strftime("%b %Y"))
        months.append({"ym": ym, "label": label, "short": datetime(y, m, 1).strftime("%b %Y")})
        m -= 1
        if m == 0:
            m = 12
            y -= 1
    return list(reversed(months))

@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        action = request.form.get("action")
        conn = get_db_connection()
        if action == "register":
            username = request.form.get("username").strip()
            email = request.form.get("email").strip().lower()
            password = request.form.get("password")
            exists = conn.execute("SELECT id FROM users WHERE username=? OR email=?", (username, email)).fetchone()
            if exists:
                flash("Username or Gmail already exists!", "error")
                conn.close()
                return redirect(url_for("login"))
            hashed = generate_password_hash(password)
            cur = conn.cursor()
            cur.execute("INSERT INTO users (username, email, password_hash) VALUES (?, ?, ?)", (username, email, hashed))
            uid = cur.lastrowid
            conn.commit()
            conn.close()
            seed_default_data(uid)
            session["user_id"] = uid
            return redirect(url_for("home"))
        elif action == "login":
            login_id = request.form.get("login_id").strip()
            password = request.form.get("password")
            user = conn.execute("SELECT * FROM users WHERE username=? OR email=?", (login_id, login_id.lower())).fetchone()
            conn.close()
            if user and check_password_hash(user["password_hash"], password):
                session["user_id"] = user["id"]
                return redirect(url_for("home"))
            flash("Invalid credentials!", "error")
    return render_template("login.html")

@app.route("/forgot-password", methods=["GET", "POST"])
def forgot_password():
    step = request.args.get("step", "request")
    email = request.args.get("email", "")
    if request.method == "POST":
        action = request.form.get("action")
        conn = get_db_connection()
        if action == "send_otp":
            email = request.form.get("email").strip().lower()
            user = conn.execute("SELECT * FROM users WHERE email=?", (email,)).fetchone()
            if not user:
                conn.close()
                flash("Gmail not found!", "error")
                return redirect(url_for("forgot_password"))
            otp = str(random.randint(100000, 999999))
            conn.execute("UPDATE users SET reset_otp=? WHERE email=?", (otp, email))
            conn.commit()
            conn.close()
            sent = send_reset_email(email, otp)
            flash(f"OTP sent to {email}!" if sent else f"Demo Mode OTP: {otp}", "success")
            return redirect(url_for("forgot_password", step="verify", email=email))
        elif action == "reset_password":
            email = request.form.get("email").strip().lower()
            otp = request.form.get("otp").strip()
            new_pw = request.form.get("new_password")
            user = conn.execute("SELECT * FROM users WHERE email=? AND reset_otp=?", (email, otp)).fetchone()
            if not user:
                conn.close()
                flash("Invalid OTP!", "error")
                return redirect(url_for("forgot_password", step="verify", email=email))
            conn.execute("UPDATE users SET password_hash=?, reset_otp=NULL WHERE email=?", (generate_password_hash(new_pw), email))
            conn.commit()
            conn.close()
            flash("Password updated! Please sign in.", "success")
            return redirect(url_for("login"))
    return render_template("forgot_password.html", step=step, email=email)

@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("login"))

@app.route("/")
def home():
    if "user_id" not in session:
        return redirect(url_for("login"))

    uid = session["user_id"]
    tab = request.args.get("tab", "home")
    report_sub = request.args.get("sub", "analytics")
    setting_sub = request.args.get("sec", "menu")
    chart_type = request.args.get("ctype", "expense")

    today_str = date.today().isoformat()
    current_ym = today_str[:7]
    selected_ym = request.args.get("month", current_ym)
    search_q = request.args.get("q", "").strip()

    conn = get_db_connection()
    user = conn.execute("SELECT * FROM users WHERE id=?", (uid,)).fetchone()
    accounts = conn.execute("SELECT * FROM accounts WHERE user_id=?", (uid,)).fetchall()
    categories = conn.execute("SELECT * FROM categories WHERE user_id=?", (uid,)).fetchall()
    icon_map = {c["name"]: c["icon"] for c in categories}

    cash_accounts = [a for a in accounts if a["account_type"] == "Cash"]
    bank_accounts = [a for a in accounts if a["account_type"] == "Bank"]
    total_cash = sum(a["balance"] for a in cash_accounts)
    total_bank = sum(a["balance"] for a in bank_accounts)
    net_worth = total_cash + total_bank
    assets = sum(a["balance"] for a in accounts if a["balance"] > 0)
    liabilities = abs(sum(a["balance"] for a in accounts if a["balance"] < 0))

    tx_query = """
        SELECT t.*, a.bank_name
        FROM transactions t
        LEFT JOIN accounts a ON t.account_id = a.id
        WHERE t.user_id = ?
    """
    tx_params = [uid]
    if search_q:
        tx_query += " AND (t.category LIKE ? OR t.notes LIKE ? OR a.bank_name LIKE ?)"
        tx_params.extend([f"%{search_q}%", f"%{search_q}%", f"%{search_q}%"])
    tx_query += " ORDER BY t.transaction_date DESC, t.id DESC"
    transactions = conn.execute(tx_query, tx_params).fetchall()

    m_income = conn.execute(
        "SELECT COALESCE(SUM(amount),0) FROM transactions WHERE user_id=? AND transaction_type='income' AND substr(transaction_date,1,7)=?",
        (uid, selected_ym)
    ).fetchone()[0]

    m_expense = conn.execute(
        "SELECT COALESCE(SUM(amount),0) FROM transactions WHERE user_id=? AND transaction_type IN ('expense','investment') AND substr(transaction_date,1,7)=?",
        (uid, selected_ym)
    ).fetchone()[0]

    monthly_budget = user["monthly_budget"] if user else 32000.0
    budget_remaining = monthly_budget - m_expense
    budget_rem_pct = max(0.0, min(100.0, round((budget_remaining / monthly_budget) * 100, 2))) if monthly_budget > 0 else 0.0

    if chart_type == "income":
        cat_rows = conn.execute("""
            SELECT category, SUM(amount) as total
            FROM transactions
            WHERE user_id=? AND transaction_type='income' AND substr(transaction_date,1,7)=?
            GROUP BY category ORDER BY total DESC
        """, (uid, selected_ym)).fetchall()
    else:
        cat_rows = conn.execute("""
            SELECT category, SUM(amount) as total
            FROM transactions
            WHERE user_id=? AND transaction_type IN ('expense','investment') AND substr(transaction_date,1,7)=?
            GROUP BY category ORDER BY total DESC
        """, (uid, selected_ym)).fetchall()

    chart_total = sum(r["total"] for r in cat_rows)
    cat_breakdown = []
    palette = ["#FACC15", "#38BDF8", "#F472B6", "#34D399", "#A78BFA", "#FB923C", "#F87171"]
    for idx, r in enumerate(cat_rows):
        pct = round((r["total"] / chart_total) * 100, 2) if chart_total > 0 else 0
        cat_breakdown.append({
            "category": r["category"],
            "total": r["total"],
            "pct": pct,
            "icon": icon_map.get(r["category"], "💳"),
            "color": palette[idx % len(palette)]
        })

    recent_months = get_recent_months(6)
    comparison_labels = []
    comparison_expenses = []
    comparison_incomes = []
    for m_obj in recent_months:
        ym_key = m_obj["ym"]
        exp_val = conn.execute(
            "SELECT COALESCE(SUM(amount),0) FROM transactions WHERE user_id=? AND transaction_type IN ('expense','investment') AND substr(transaction_date,1,7)=?",
            (uid, ym_key)
        ).fetchone()[0]
        inc_val = conn.execute(
            "SELECT COALESCE(SUM(amount),0) FROM transactions WHERE user_id=? AND transaction_type='income' AND substr(transaction_date,1,7)=?",
            (uid, ym_key)
        ).fetchone()[0]
        comparison_labels.append(m_obj["short"])
        comparison_expenses.append(exp_val)
        comparison_incomes.append(inc_val)

    monthly_table_rows = conn.execute("""
        SELECT substr(transaction_date, 1, 7) as ym,
        SUM(CASE WHEN transaction_type IN ('expense','investment') THEN amount ELSE 0 END) as expenses,
        SUM(CASE WHEN transaction_type = 'income' THEN amount ELSE 0 END) as income
        FROM transactions
        WHERE user_id = ?
        GROUP BY ym
        ORDER BY ym DESC
    """, (uid,)).fetchall()

    monthly_history = []
    all_time_exp = 0
    all_time_inc = 0
    for r in monthly_table_rows:
        y_str, m_str = r["ym"].split("-")
        month_name = datetime(int(y_str), int(m_str), 1).strftime("%b")
        bal = r["income"] - r["expenses"]
        all_time_exp += r["expenses"]
        all_time_inc += r["income"]
        monthly_history.append({
            "year": y_str, "month": month_name, "ym": r["ym"],
            "expenses": r["expenses"], "income": r["income"], "balance": bal
        })

    sel_year, sel_month = map(int, selected_ym.split("-"))
    cal = calendar.Calendar(firstweekday=6)
    month_days = cal.monthdayscalendar(sel_year, sel_month)
    num_days_in_month = calendar.monthrange(sel_year, sel_month)[1]
    avg_daily_budget = round(monthly_budget / num_days_in_month, 2) if num_days_in_month else 1000.0

    day_rows = conn.execute("""
        SELECT CAST(substr(transaction_date, 9, 2) AS INTEGER) as day_num,
            SUM(CASE WHEN transaction_type IN ('expense','investment') THEN amount ELSE 0 END) as exp,
            SUM(CASE WHEN transaction_type = 'income' THEN amount ELSE 0 END) as inc
        FROM transactions
        WHERE user_id = ? AND substr(transaction_date, 1, 7) = ?
        GROUP BY day_num
    """, (uid, selected_ym)).fetchall()
    day_map = {r["day_num"]: {"exp": r["exp"], "inc": r["inc"]} for r in day_rows}


    # --- Dynamic Investment Analytics from User Transactions ---
    inv_selected_rows = conn.execute("""
        SELECT id, category, amount, transaction_date, notes
        FROM transactions
        WHERE user_id=? AND transaction_type='investment' AND substr(transaction_date,1,7)=?
        ORDER BY amount DESC, id DESC
    """, (uid, selected_ym)).fetchall()

    inv_total_month = sum(r["amount"] for r in inv_selected_rows)

    inv_cat_map = {}
    for r in inv_selected_rows:
        cat_name = r["category"]
        inv_cat_map[cat_name] = inv_cat_map.get(cat_name, 0.0) + r["amount"]

    inv_sorted_cats = sorted(inv_cat_map.items(), key=lambda x: x[1], reverse=True)
    inv_palette = ["#38BDF8", "#34D399", "#FACC15", "#F472B6", "#A78BFA", "#FB923C", "#2DD4BF"]
    inv_mix = []
    for idx, (cat_name, cat_amt) in enumerate(inv_sorted_cats):
        pct = round((cat_amt / inv_total_month) * 100, 2) if inv_total_month > 0 else 0.0
        inv_mix.append({
            "category": cat_name,
            "total": cat_amt,
            "pct": pct,
            "icon": icon_map.get(cat_name, "📈"),
            "color": inv_palette[idx % len(inv_palette)]
        })

    inv_recent_totals = []
    for m_obj in recent_months:
        inv_m_val = conn.execute(
            "SELECT COALESCE(SUM(amount),0) FROM transactions WHERE user_id=? AND transaction_type='investment' AND substr(transaction_date,1,7)=?",
            (uid, m_obj["ym"])
        ).fetchone()[0]
        inv_recent_totals.append(inv_m_val)

    inv_avg_6m = round(sum(inv_recent_totals) / len(inv_recent_totals), 2) if inv_recent_totals else 0.0

    inv_entries = []
    for r in inv_selected_rows:
        share_pct = round((r["amount"] / inv_total_month) * 100, 1) if inv_total_month > 0 else 0.0
        inv_entries.append({
            "category": r["category"],
            "notes": r["notes"] or r["transaction_date"],
            "date": r["transaction_date"],
            "amount": r["amount"],
            "share_pct": share_pct,
            "icon": icon_map.get(r["category"], "📈")
        })

    if chart_type == "income":
        cat_rows = conn.execute("""
            SELECT category, SUM(amount) as total
            FROM transactions
            WHERE user_id=? AND transaction_type='income' AND substr(transaction_date,1,7)=?
            GROUP BY category ORDER BY total DESC
        """, (uid, selected_ym)).fetchall()
    elif chart_type == "investment":
        cat_rows = conn.execute("""
            SELECT category, SUM(amount) as total
            FROM transactions
            WHERE user_id=? AND transaction_type='investment' AND substr(transaction_date,1,7)=?
            GROUP BY category ORDER BY total DESC
        """, (uid, selected_ym)).fetchall()
    else:
        cat_rows = conn.execute("""
            SELECT category, SUM(amount) as total
            FROM transactions
            WHERE user_id=? AND transaction_type='expense' AND substr(transaction_date,1,7)=?
            GROUP BY category ORDER BY total DESC
        """, (uid, selected_ym)).fetchall()



        inv_selected_rows = conn.execute("""
        SELECT id, category, amount, transaction_date, notes
        FROM transactions
        WHERE user_id=? AND transaction_type='investment' AND substr(transaction_date,1,7)=?
        ORDER BY amount DESC, id DESC
    """, (uid, selected_ym)).fetchall()

    inv_total_month = sum(r["amount"] for r in inv_selected_rows)

    inv_cat_map = {}
    for r in inv_selected_rows:
        cat_name = r["category"]
        inv_cat_map[cat_name] = inv_cat_map.get(cat_name, 0.0) + r["amount"]

    inv_sorted_cats = sorted(inv_cat_map.items(), key=lambda x: x[1], reverse=True)
    inv_palette = ["#38BDF8", "#34D399", "#FACC15", "#F472B6", "#A78BFA", "#FB923C", "#2DD4BF"]
    inv_mix = []
    for idx, (cat_name, cat_amt) in enumerate(inv_sorted_cats):
        pct = round((cat_amt / inv_total_month) * 100, 2) if inv_total_month > 0 else 0.0
        inv_mix.append({
            "category": cat_name,
            "total": cat_amt,
            "pct": pct,
            "icon": icon_map.get(cat_name, "📈"),
            "color": inv_palette[idx % len(inv_palette)]
        })

    inv_recent_totals = []
    for m_obj in recent_months:
        inv_m_val = conn.execute(
            "SELECT COALESCE(SUM(amount),0) FROM transactions WHERE user_id=? AND transaction_type='investment' AND substr(transaction_date,1,7)=?",
            (uid, m_obj["ym"])
        ).fetchone()[0]
        inv_recent_totals.append(inv_m_val)

    inv_avg_6m = round(sum(inv_recent_totals) / len(inv_recent_totals), 2) if inv_recent_totals else 0.0

    inv_entries = []
    for r in inv_selected_rows:
        share_pct = round((r["amount"] / inv_total_month) * 100, 1) if inv_total_month > 0 else 0.0
        inv_entries.append({
            "category": r["category"],
            "notes": r["notes"] or r["transaction_date"],
            "date": r["transaction_date"],
            "amount": r["amount"],
            "share_pct": share_pct,
            "icon": icon_map.get(r["category"], "📈")
        })

    if inv_total_month > 0 and inv_mix:
        top_inv = inv_mix[0]
        if top_inv["pct"] >= 70:
            analyst_note = (
                f"Total invested this period is ₹{inv_total_month:,.2f}, heavily concentrated in "
                f"{top_inv['category']} ({top_inv['pct']}%). Consider diversifying across additional investment categories."
            )
        else:
            analyst_note = (
                f"Total invested this period is ₹{inv_total_month:,.2f} across {len(inv_mix)} category/categories, "
                f"led by {top_inv['category']} ({top_inv['pct']}%)."
            )
    else:
        analyst_note = (
            "No investment transactions recorded for this selected month yet. "
            "Add an Investment entry to generate portfolio allocation and insights."
        )

    inv_analyst = {
        "name": user,
        "role": "Investment Analyst",
        "note": analyst_note
    }






    conn.close()

    return render_template(
        "index.html", user=user, tab=tab, report_sub=report_sub, setting_sub=setting_sub,
        chart_type=chart_type, selected_ym=selected_ym, recent_months=recent_months, search_q=search_q,
        accounts=accounts, cash_accounts=cash_accounts, bank_accounts=bank_accounts,
        total_cash=total_cash, total_bank=total_bank, net_worth=net_worth, assets=assets, liabilities=liabilities,
        categories=categories, icon_map=icon_map, transactions=transactions, m_income=m_income, m_expense=m_expense,
        monthly_budget=monthly_budget, budget_remaining=budget_remaining, budget_rem_pct=budget_rem_pct,
        cat_breakdown=cat_breakdown, chart_total=chart_total, comparison_labels=comparison_labels,
        comparison_expenses=comparison_expenses, comparison_incomes=comparison_incomes,
        monthly_history=monthly_history, all_time_exp=all_time_exp, all_time_inc=all_time_inc,
        month_days=month_days, day_map=day_map, avg_daily_budget=avg_daily_budget, today=today_str,
        inv_total_month=inv_total_month, inv_mix=inv_mix, inv_entries=inv_entries,
        inv_recent_totals=inv_recent_totals, inv_avg_6m=inv_avg_6m, inv_analyst=inv_analyst
    )
@app.route("/add-transaction", methods=["POST"])
def add_transaction():
    if "user_id" not in session:
        return redirect(url_for("login"))
    uid = session["user_id"]
    account_id = int(request.form.get("account_id"))
    t_type = request.form.get("transaction_type", "expense")
    category = request.form.get("category", "Food")
    amount = float(request.form.get("amount", 0))
    t_date = request.form.get("transaction_date") or date.today().isoformat()
    notes = request.form.get("notes", "").strip()

    conn = get_db_connection()
    conn.execute("""
        INSERT INTO transactions (user_id, account_id, transaction_type, category, amount, transaction_date, notes)
        VALUES (?, ?, ?, ?, ?, ?, ?)
    """, (uid, account_id, t_type, category, amount, t_date, notes))

    if t_type == "income":
        conn.execute("UPDATE accounts SET balance = balance + ? WHERE id=?", (amount, account_id))
    else:
        conn.execute("UPDATE accounts SET balance = balance - ? WHERE id=?", (amount, account_id))

    conn.commit()
    conn.close()
    return redirect(url_for("home", tab="home"))

@app.route("/delete-transaction/<int:t_id>", methods=["POST"])
def delete_transaction(t_id):
    conn = get_db_connection()
    t = conn.execute("SELECT * FROM transactions WHERE id=? AND user_id=?", (t_id, session["user_id"])).fetchone()
    if t:
        if t["transaction_type"] == "income":
            conn.execute("UPDATE accounts SET balance = balance - ? WHERE id=?", (t["amount"], t["account_id"]))
        else:
            conn.execute("UPDATE accounts SET balance = balance + ? WHERE id=?", (t["amount"], t["account_id"]))
        conn.execute("DELETE FROM transactions WHERE id=?", (t_id,))
        conn.commit()
    conn.close()
    return redirect(url_for("home", tab="home"))

@app.route("/add-account", methods=["POST"])
def add_account():
    uid = session["user_id"]
    acc_type = request.form.get("account_type", "Bank")
    bank_name = request.form.get("bank_name", "").strip()
    balance = float(request.form.get("balance", 0))
    conn = get_db_connection()
    conn.execute("INSERT INTO accounts (user_id, account_type, bank_name, balance) VALUES (?, ?, ?, ?)", (uid, acc_type, bank_name, balance))
    conn.commit()
    conn.close()
    return redirect(url_for("home", tab="reports", sub="accounts"))

@app.route("/edit-account/<int:acc_id>", methods=["POST"])
def edit_account(acc_id):
    acc_type = request.form.get("account_type", "Bank")
    bank_name = request.form.get("bank_name", "").strip()
    balance = float(request.form.get("balance", 0))
    conn = get_db_connection()
    conn.execute("UPDATE accounts SET account_type=?, bank_name=?, balance=? WHERE id=? AND user_id=?", (acc_type, bank_name, balance, acc_id, session["user_id"]))
    conn.commit()
    conn.close()
    return redirect(url_for("home", tab="reports", sub="accounts"))

@app.route("/delete-account/<int:acc_id>", methods=["POST"])
def delete_account(acc_id):
    conn = get_db_connection()
    conn.execute("DELETE FROM accounts WHERE id=? AND user_id=?", (acc_id, session["user_id"]))
    conn.commit()
    conn.close()
    return redirect(url_for("home", tab="reports", sub="accounts"))

@app.route("/add-category", methods=["POST"])
def add_category():
    name = request.form.get("category_name", "").strip()
    c_type = request.form.get("category_type", "expense")
    icon = request.form.get("icon", "✨").strip() or "✨"
    if name:
        conn = get_db_connection()
        conn.execute("INSERT INTO categories (user_id, name, category_type, icon) VALUES (?, ?, ?, ?)", (session["user_id"], name, c_type, icon))
        conn.commit()
        conn.close()
    return redirect(url_for("home", tab="profile", sec="categories"))

@app.route("/delete-category/<int:cat_id>", methods=["POST"])
def delete_category(cat_id):
    conn = get_db_connection()
    conn.execute("DELETE FROM categories WHERE id=? AND user_id=?", (cat_id, session["user_id"]))
    conn.commit()
    conn.close()
    return redirect(url_for("home", tab="profile", sec="categories"))

@app.route("/update-settings", methods=["POST"])
def update_settings():
    username = request.form.get("username", "").strip()
    email = request.form.get("email", "").strip().lower()
    monthly_budget = float(request.form.get("monthly_budget", 32000))
    theme = request.form.get("theme", "dark_gold")
    conn = get_db_connection()
    conn.execute("UPDATE users SET username=?, email=?, monthly_budget=?, theme=? WHERE id=?", (username, email, monthly_budget, theme, session["user_id"]))
    conn.commit()
    conn.close()
    return redirect(url_for("home", tab="profile", sec="menu"))

@app.route("/export-csv")
def export_csv():
    if "user_id" not in session:
        return redirect(url_for("login"))
    conn = get_db_connection()
    rows = conn.execute("""
        SELECT t.transaction_date, t.transaction_type, t.category, a.bank_name, t.amount, t.notes
        FROM transactions t
        LEFT JOIN accounts a ON t.account_id = a.id
        WHERE t.user_id = ?
        ORDER BY t.transaction_date DESC
    """, (session["user_id"],)).fetchall()
    conn.close()

    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(["Date", "Type", "Category", "Account", "Amount (INR)", "Notes"])
    for r in rows:
        writer.writerow([r["transaction_date"], r["transaction_type"], r["category"], r["bank_name"], r["amount"], r["notes"]])
    output.seek(0)
    return Response(output.getvalue(), mimetype="text/csv", headers={"Content-Disposition": "attachment;filename=wealthos_export.csv"})


    

if __name__ == "__main__":
    app.run(debug=True)