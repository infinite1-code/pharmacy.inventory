import os
import secrets
from datetime import date, timedelta
from functools import wraps
from flask import Flask, render_template, request, redirect, url_for, session, flash, abort
from werkzeug.security import check_password_hash, generate_password_hash
from database import get_db, init_db, log_action

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "dev-only-change-this-secret-key")
app.config["SESSION_COOKIE_HTTPONLY"] = True
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"

def csrf_token():
    if "_csrf" not in session:
        session["_csrf"] = secrets.token_hex(24)
    return session["_csrf"]

@app.context_processor
def inject_globals():
    return {"csrf_token": csrf_token, "today": date.today().isoformat()}

@app.before_request
def protect_post_requests():
    if request.method == "POST":
        token = request.form.get("_csrf")
        if not token or token != session.get("_csrf"):
            abort(400, description="Invalid or missing form security token. Refresh and try again.")

def admin_required(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        if not session.get("user_id"):
            flash("Please log in to access the administrator area.", "warning")
            return redirect(url_for("login", next=request.path))
        return fn(*args, **kwargs)
    return wrapper

def query_all(sql, params=()):
    conn = get_db()
    rows = conn.execute(sql, params).fetchall()
    conn.close()
    return rows

def query_one(sql, params=()):
    conn = get_db()
    row = conn.execute(sql, params).fetchone()
    conn.close()
    return row

def inventory_summary():
    today = date.today().isoformat()
    soon = (date.today() + timedelta(days=90)).isoformat()
    return {
        "medicine_count": query_one("SELECT COUNT(*) n FROM medicines WHERE is_active=1")["n"],
        "total_units": query_one("SELECT COALESCE(SUM(quantity_available),0) n FROM batches WHERE expiry_date >= ?", (today,))["n"],
        "low_batches": query_one("SELECT COUNT(*) n FROM batches WHERE quantity_available > 0 AND quantity_available <= reorder_level AND expiry_date >= ?", (today,))["n"],
        "expired_batches": query_one("SELECT COUNT(*) n FROM batches WHERE expiry_date < ? AND quantity_available > 0", (today,))["n"],
        "near_expiry": query_one("SELECT COUNT(*) n FROM batches WHERE expiry_date BETWEEN ? AND ? AND quantity_available > 0", (today, soon))["n"],
    }

@app.route("/")
def home():
    return redirect(url_for("dashboard"))

@app.route("/dashboard")
def dashboard():
    summary = inventory_summary()
    recent = query_all("""
        SELECT m.id, m.name, m.strength, m.dosage_form,
               COALESCE(SUM(CASE WHEN b.expiry_date >= date('now') THEN b.quantity_available ELSE 0 END),0) AS quantity,
               c.name AS category
        FROM medicines m
        LEFT JOIN batches b ON b.medicine_id=m.id
        LEFT JOIN categories c ON c.id=m.category_id
        WHERE m.is_active=1
        GROUP BY m.id
        ORDER BY m.name LIMIT 8
    """)
    return render_template("dashboard.html", summary=summary, medicines=recent)

@app.route("/medicines")
def medicines():
    search = request.args.get("q", "").strip()
    category = request.args.get("category", "").strip()
    sql = """
        SELECT m.*, c.name AS category, u.name AS unit,
        COALESCE(SUM(CASE WHEN b.expiry_date >= date('now') THEN b.quantity_available ELSE 0 END),0) AS quantity
        FROM medicines m
        LEFT JOIN categories c ON c.id=m.category_id
        LEFT JOIN units u ON u.id=m.unit_id
        LEFT JOIN batches b ON b.medicine_id=m.id
        WHERE m.is_active=1
    """
    params = []
    if search:
        sql += " AND (m.name LIKE ? OR m.generic_name LIKE ? OR m.brand_name LIKE ? OR m.barcode LIKE ?)"
        term = f"%{search}%"
        params.extend([term, term, term, term])
    if category.isdigit():
        sql += " AND m.category_id=?"
        params.append(int(category))
    sql += " GROUP BY m.id ORDER BY m.name"
    items = query_all(sql, params)
    categories = query_all("SELECT * FROM categories ORDER BY name")
    return render_template("medicines.html", medicines=items, categories=categories,
                           search=search, selected_category=category)

@app.route("/medicines/<int:medicine_id>")
def medicine_detail(medicine_id):
    medicine = query_one("""
        SELECT m.*, c.name AS category, u.name AS unit
        FROM medicines m LEFT JOIN categories c ON c.id=m.category_id
        LEFT JOIN units u ON u.id=m.unit_id
        WHERE m.id=? AND m.is_active=1
    """, (medicine_id,))
    if not medicine:
        abort(404)
    batches = query_all("""
        SELECT batch_number, expiry_date, quantity_available
        FROM batches WHERE medicine_id=? AND expiry_date >= date('now')
        ORDER BY expiry_date
    """, (medicine_id,))
    return render_template("medicine_detail.html", medicine=medicine, batches=batches)

@app.route("/admin/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        user = query_one("SELECT * FROM users WHERE username=?", (username,))
        if user and check_password_hash(user["password_hash"], password):
            session.clear()
            session["user_id"] = user["id"]
            session["username"] = user["username"]
            csrf_token()
            log_action(user["id"], "LOGIN", "Administrator logged in")
            return redirect(request.args.get("next") or url_for("admin_dashboard"))
        flash("Incorrect username or password.", "danger")
    return render_template("login.html")

@app.route("/admin/logout", methods=["POST"])
@admin_required
def logout():
    user_id = session.get("user_id")
    log_action(user_id, "LOGOUT", "Administrator logged out")
    session.clear()
    flash("You have been logged out.", "success")
    return redirect(url_for("dashboard"))

@app.route("/admin")
@admin_required
def admin_dashboard():
    summary = inventory_summary()
    expiring = query_all("""
        SELECT m.name, m.strength, b.batch_number, b.expiry_date, b.quantity_available
        FROM batches b JOIN medicines m ON m.id=b.medicine_id
        WHERE b.quantity_available > 0 AND b.expiry_date BETWEEN date('now') AND date('now','+90 days')
        ORDER BY b.expiry_date LIMIT 8
    """)
    logs = query_all("""
        SELECT a.*, u.username FROM audit_logs a LEFT JOIN users u ON u.id=a.user_id
        ORDER BY a.id DESC LIMIT 8
    """)
    return render_template("admin_dashboard.html", summary=summary, expiring=expiring, logs=logs)

@app.route("/admin/medicines")
@admin_required
def admin_medicines():
    items = query_all("""
        SELECT m.*, c.name AS category,
        COALESCE(SUM(b.quantity_available),0) AS quantity
        FROM medicines m LEFT JOIN categories c ON c.id=m.category_id
        LEFT JOIN batches b ON b.medicine_id=m.id
        GROUP BY m.id ORDER BY m.name
    """)
    return render_template("admin_medicines.html", medicines=items)

@app.route("/admin/medicines/add", methods=["GET", "POST"])
@admin_required
def add_medicine():
    categories = query_all("SELECT * FROM categories ORDER BY name")
    units = query_all("SELECT * FROM units ORDER BY name")
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        if not name:
            flash("Medicine name is required.", "danger")
            return render_template("medicine_form.html", medicine=None, categories=categories, units=units)
        conn = get_db()
        cur = conn.execute("""
            INSERT INTO medicines(name,generic_name,brand_name,category_id,strength,dosage_form,
                                  unit_id,manufacturer,barcode,description)
            VALUES(?,?,?,?,?,?,?,?,?,?)
        """, (name, request.form.get("generic_name","").strip(), request.form.get("brand_name","").strip(),
              request.form.get("category_id") or None, request.form.get("strength","").strip(),
              request.form.get("dosage_form","").strip(), request.form.get("unit_id") or None,
              request.form.get("manufacturer","").strip(), request.form.get("barcode","").strip(),
              request.form.get("description","").strip()))
        medicine_id = cur.lastrowid
        conn.commit()
        conn.close()
        log_action(session["user_id"], "ADD_MEDICINE", f"Added medicine ID {medicine_id}: {name}")
        flash("Medicine added. Now register its first batch.", "success")
        return redirect(url_for("add_batch", medicine_id=medicine_id))
    return render_template("medicine_form.html", medicine=None, categories=categories, units=units)

@app.route("/admin/medicines/<int:medicine_id>/edit", methods=["GET", "POST"])
@admin_required
def edit_medicine(medicine_id):
    medicine = query_one("SELECT * FROM medicines WHERE id=?", (medicine_id,))
    if not medicine:
        abort(404)
    categories = query_all("SELECT * FROM categories ORDER BY name")
    units = query_all("SELECT * FROM units ORDER BY name")
    if request.method == "POST":
        conn = get_db()
        conn.execute("""
            UPDATE medicines SET name=?,generic_name=?,brand_name=?,category_id=?,strength=?,
            dosage_form=?,unit_id=?,manufacturer=?,barcode=?,description=? WHERE id=?
        """, (request.form.get("name","").strip(), request.form.get("generic_name","").strip(),
              request.form.get("brand_name","").strip(), request.form.get("category_id") or None,
              request.form.get("strength","").strip(), request.form.get("dosage_form","").strip(),
              request.form.get("unit_id") or None, request.form.get("manufacturer","").strip(),
              request.form.get("barcode","").strip(), request.form.get("description","").strip(), medicine_id))
        conn.commit()
        conn.close()
        log_action(session["user_id"], "EDIT_MEDICINE", f"Edited medicine ID {medicine_id}")
        flash("Medicine details updated.", "success")
        return redirect(url_for("admin_medicines"))
    return render_template("medicine_form.html", medicine=medicine, categories=categories, units=units)

@app.route("/admin/medicines/<int:medicine_id>/archive", methods=["POST"])
@admin_required
def archive_medicine(medicine_id):
    conn = get_db()
    conn.execute("UPDATE medicines SET is_active=0 WHERE id=?", (medicine_id,))
    conn.commit()
    conn.close()
    log_action(session["user_id"], "ARCHIVE_MEDICINE", f"Archived medicine ID {medicine_id}")
    flash("Medicine archived. Historical batch records have been preserved.", "success")
    return redirect(url_for("admin_medicines"))


@app.route("/admin/medicines/<int:medicine_id>/delete", methods=["POST"])
@admin_required
def delete_medicine(medicine_id):
    """Permanently delete a medicine and its batch/stock-movement records."""
    conn = get_db()
    medicine = conn.execute("SELECT id, name FROM medicines WHERE id=?", (medicine_id,)).fetchone()
    if not medicine:
        conn.close()
        abort(404)

    try:
        batch_ids = [row["id"] for row in conn.execute(
            "SELECT id FROM batches WHERE medicine_id=?", (medicine_id,)
        ).fetchall()]
        if batch_ids:
            placeholders = ",".join("?" for _ in batch_ids)
            conn.execute(
                f"DELETE FROM stock_movements WHERE batch_id IN ({placeholders})",
                batch_ids
            )
        conn.execute("DELETE FROM batches WHERE medicine_id=?", (medicine_id,))
        conn.execute("DELETE FROM medicines WHERE id=?", (medicine_id,))
        conn.commit()
    except Exception:
        conn.rollback()
        conn.close()
        flash("The medicine could not be deleted. No changes were made.", "danger")
        return redirect(url_for("admin_medicines"))

    conn.close()
    log_action(
        session["user_id"],
        "DELETE_MEDICINE",
        f"Permanently deleted medicine: {medicine['name']} (ID {medicine_id}), including its batches and stock movement history"
    )
    flash("Medicine and its associated batches were permanently deleted.", "success")
    return redirect(url_for("admin_medicines"))

@app.route("/admin/medicines/<int:medicine_id>/batches")
@admin_required
def batches(medicine_id):
    medicine = query_one("SELECT * FROM medicines WHERE id=?", (medicine_id,))
    if not medicine:
        abort(404)
    rows = query_all("""
        SELECT b.*, s.name AS supplier FROM batches b
        LEFT JOIN suppliers s ON s.id=b.supplier_id
        WHERE b.medicine_id=? ORDER BY b.expiry_date
    """, (medicine_id,))
    return render_template("batches.html", medicine=medicine, batches=rows)

@app.route("/admin/medicines/<int:medicine_id>/batches/add", methods=["GET", "POST"])
@admin_required
def add_batch(medicine_id):
    medicine = query_one("SELECT * FROM medicines WHERE id=?", (medicine_id,))
    if not medicine:
        abort(404)
    suppliers = query_all("SELECT * FROM suppliers ORDER BY name")
    if request.method == "POST":
        try:
            qty = int(request.form.get("quantity_received", "0"))
            reorder = int(request.form.get("reorder_level", "0"))
            purchase = float(request.form.get("purchase_price") or 0)
            selling = float(request.form.get("selling_price") or 0)
            if qty < 0 or reorder < 0 or purchase < 0 or selling < 0:
                raise ValueError()
        except ValueError:
            flash("Enter valid non-negative quantities and prices.", "danger")
            return render_template("batch_form.html", medicine=medicine, suppliers=suppliers)
        batch_number = request.form.get("batch_number","").strip()
        expiry = request.form.get("expiry_date","")
        if not batch_number or not expiry:
            flash("Batch number and expiry date are required.", "danger")
            return render_template("batch_form.html", medicine=medicine, suppliers=suppliers)
        conn = get_db()
        try:
            cur = conn.execute("""
                INSERT INTO batches(medicine_id,batch_number,supplier_id,date_received,expiry_date,
                    quantity_received,quantity_available,reorder_level,purchase_price,selling_price)
                VALUES(?,?,?,?,?,?,?,?,?,?)
            """, (medicine_id, batch_number, request.form.get("supplier_id") or None,
                  request.form.get("date_received") or date.today().isoformat(), expiry,
                  qty, qty, reorder, purchase, selling))
            batch_id = cur.lastrowid
            conn.execute("""INSERT INTO stock_movements(batch_id,movement_type,quantity,note,user_id)
                            VALUES(?,?,?,?,?)""",
                         (batch_id, "STOCK_IN", qty, "Initial batch registration", session["user_id"]))
            conn.commit()
        except Exception:
            conn.rollback()
            flash("Could not save batch. Check that the batch number is unique for this medicine.", "danger")
            conn.close()
            return render_template("batch_form.html", medicine=medicine, suppliers=suppliers)
        conn.close()
        log_action(session["user_id"], "ADD_BATCH", f"Added batch {batch_number} for medicine ID {medicine_id}")
        flash("Batch registered successfully.", "success")
        return redirect(url_for("batches", medicine_id=medicine_id))
    return render_template("batch_form.html", medicine=medicine, suppliers=suppliers)

@app.route("/admin/batches/<int:batch_id>/adjust", methods=["POST"])
@admin_required
def adjust_batch(batch_id):
    try:
        change = int(request.form.get("quantity_change", "0"))
        if change == 0:
            raise ValueError()
    except ValueError:
        flash("Enter a non-zero whole-number stock adjustment.", "danger")
        return redirect(request.referrer or url_for("admin_dashboard"))
    conn = get_db()
    batch = conn.execute("SELECT * FROM batches WHERE id=?", (batch_id,)).fetchone()
    if not batch:
        conn.close()
        abort(404)
    new_qty = batch["quantity_available"] + change
    if new_qty < 0:
        conn.close()
        flash("Stock cannot be reduced below zero.", "danger")
        return redirect(url_for("batches", medicine_id=batch["medicine_id"]))
    conn.execute("UPDATE batches SET quantity_available=? WHERE id=?", (new_qty, batch_id))
    conn.execute("""INSERT INTO stock_movements(batch_id,movement_type,quantity,note,user_id)
                    VALUES(?,?,?,?,?)""",
                 (batch_id, "STOCK_IN" if change > 0 else "STOCK_OUT", abs(change),
                  request.form.get("note","Stock adjustment"), session["user_id"]))
    conn.commit()
    conn.close()
    log_action(session["user_id"], "ADJUST_STOCK", f"Batch ID {batch_id}: adjustment {change}")
    flash("Stock updated successfully.", "success")
    return redirect(url_for("batches", medicine_id=batch["medicine_id"]))

@app.route("/admin/change-password", methods=["GET", "POST"])
@admin_required
def change_password():
    if request.method == "POST":
        current = request.form.get("current_password","")
        new = request.form.get("new_password","")
        confirm = request.form.get("confirm_password","")
        user = query_one("SELECT * FROM users WHERE id=?", (session["user_id"],))
        if not check_password_hash(user["password_hash"], current):
            flash("Current password is incorrect.", "danger")
        elif len(new) < 10:
            flash("New password must be at least 10 characters.", "danger")
        elif new != confirm:
            flash("New passwords do not match.", "danger")
        else:
            conn = get_db()
            conn.execute("UPDATE users SET password_hash=? WHERE id=?",
                         (generate_password_hash(new), session["user_id"]))
            conn.commit()
            conn.close()
            log_action(session["user_id"], "CHANGE_PASSWORD", "Administrator changed password")
            flash("Password changed successfully.", "success")
            return redirect(url_for("admin_dashboard"))
    return render_template("change_password.html")

@app.errorhandler(404)
def not_found(error):
    return render_template("error.html", code=404, message="The page you requested was not found."), 404

@app.errorhandler(400)
def bad_request(error):
    return render_template("error.html", code=400, message=getattr(error, "description", "Bad request.")), 400

if __name__ == "__main__":
    init_db()
    app.run(debug=True)
