
import os
from datetime import date
from functools import wraps

from flask import (
    Flask, render_template, request,
    redirect, url_for, session, flash, abort
)

from database import (
    init_db, get_db, get_all_drugs,
    get_drug, get_batches, get_all_batches
)

app = Flask(
    __name__,
    template_folder="templates",
    static_folder="public",
    static_url_path="/static"
)

app.secret_key = os.environ.get(
    "SECRET_KEY", "change-this-secret-key-before-deployment"
)

ADMIN_USERNAME = os.environ.get("ADMIN_USERNAME", "admin")
ADMIN_PASSWORD = os.environ.get("ADMIN_PASSWORD", "admin123")

init_db()


# -----------------------------
# HELPERS
# -----------------------------

def admin_required(function):
    @wraps(function)
    def wrapper(*args, **kwargs):
        if not session.get("admin_logged_in"):
            return redirect(url_for("admin_login"))

        return function(*args, **kwargs)

    return wrapper


def expiry_status(expiry_date):
    try:
        expiry = date.fromisoformat(expiry_date)
        days_left = (expiry - date.today()).days

        if days_left < 0:
            return "expired"

        elif days_left <= 30:
            return "critical"

        elif days_left <= 60:
            return "warning"

        return "safe"

    except (ValueError, TypeError):
        return "unknown"


@app.context_processor
def inject_helpers():
    return {
        "expiry_status": expiry_status,
        "today": date.today()
    }


# -----------------------------
# PUBLIC DASHBOARD
# -----------------------------

@app.route("/")
def dashboard():

    drugs = get_all_drugs()

    return render_template(
        "dashboard.html",
        drugs=drugs
    )


# -----------------------------
# PUBLIC DRUG DETAILS
# -----------------------------

@app.route("/drugs/<int:drug_id>")
def drug_details(drug_id):

    drug = get_drug(drug_id)

    if drug is None:
        abort(404)

    batches = get_batches(drug_id)

    return render_template(
        "drug_details.html",
        drug=drug,
        batches=batches
    )


# -----------------------------
# ADMIN LOGIN
# -----------------------------

@app.route("/admin/login", methods=["GET", "POST"])
def admin_login():

    if session.get("admin_logged_in"):
        return redirect(url_for("admin_dashboard"))

    if request.method == "POST":

        username = request.form.get("username", "")
        password = request.form.get("password", "")

        if username == ADMIN_USERNAME and password == ADMIN_PASSWORD:

            session["admin_logged_in"] = True

            flash("Welcome back, Administrator.", "success")

            return redirect(url_for("admin_dashboard"))

        flash("Incorrect username or password.", "error")

    return render_template("admin_login.html")


@app.route("/admin/logout", methods=["POST"])
def admin_logout():

    session.clear()

    return redirect(url_for("dashboard"))


# -----------------------------
# ADMIN DASHBOARD
# -----------------------------

@app.route("/admin")
@admin_required
def admin_dashboard():

    drugs = get_all_drugs()
    batches = get_all_batches()

    return render_template(
        "admin_dashboard.html",
        drugs=drugs,
        batches=batches
    )


# -----------------------------
# ADD DRUG
# -----------------------------

@app.route("/admin/drugs/add", methods=["POST"])
@admin_required
def add_drug():

    name = request.form.get("name", "").strip()

    if not name:
        flash("Medicine name is required.", "error")
        return redirect(url_for("admin_dashboard"))

    with get_db() as db:

        db.execute("""
            INSERT INTO drugs (
                name,
                generic_name,
                brand_name,
                category,
                strength,
                dosage_form,
                description
            )
            VALUES (?, ?, ?, ?, ?, ?, ?)
        """, (
            name,
            request.form.get("generic_name", "").strip(),
            request.form.get("brand_name", "").strip(),
            request.form.get("category", "").strip(),
            request.form.get("strength", "").strip(),
            request.form.get("dosage_form", "").strip(),
            request.form.get("description", "").strip()
        ))

        db.commit()

    flash("Medicine added successfully.", "success")

    return redirect(url_for("admin_dashboard"))


# -----------------------------
# UPDATE DRUG
# -----------------------------

@app.route("/admin/drugs/<int:drug_id>/update", methods=["POST"])
@admin_required
def update_drug(drug_id):

    name = request.form.get("name", "").strip()

    if not name:
        flash("Medicine name cannot be empty.", "error")
        return redirect(url_for("admin_dashboard"))

    with get_db() as db:

        cursor = db.execute("""
            UPDATE drugs SET
                name = ?,
                generic_name = ?,
                brand_name = ?,
                category = ?,
                strength = ?,
                dosage_form = ?,
                description = ?
            WHERE id = ?
        """, (
            name,
            request.form.get("generic_name", "").strip(),
            request.form.get("brand_name", "").strip(),
            request.form.get("category", "").strip(),
            request.form.get("strength", "").strip(),
            request.form.get("dosage_form", "").strip(),
            request.form.get("description", "").strip(),
            drug_id
        ))

        db.commit()

        if cursor.rowcount == 0:
            abort(404)

    flash("Medicine information updated.", "success")

    return redirect(url_for("admin_dashboard"))


# -----------------------------
# DELETE DRUG
# -----------------------------

@app.route("/admin/drugs/<int:drug_id>/delete", methods=["POST"])
@admin_required
def delete_drug(drug_id):

    with get_db() as db:

        cursor = db.execute(
            "DELETE FROM drugs WHERE id = ?",
            (drug_id,)
        )

        db.commit()

        if cursor.rowcount == 0:
            abort(404)

    flash("Medicine and associated batches deleted.", "success")

    return redirect(url_for("admin_dashboard"))


# -----------------------------
# ADD BATCH
# -----------------------------

@app.route("/admin/drugs/<int:drug_id>/batches/add", methods=["POST"])
@admin_required
def add_batch(drug_id):

    drug = get_drug(drug_id)

    if drug is None:
        abort(404)

    batch_number = request.form.get("batch_number", "").strip()
    expiry_date = request.form.get("expiry_date", "")

    try:
        quantity = int(request.form.get("quantity", ""))
        if quantity < 0:
            raise ValueError
    except ValueError:
        flash("Enter a valid non-negative quantity.", "error")
        return redirect(url_for("admin_dashboard"))

    if not batch_number or not expiry_date:
        flash("Batch number and expiry date are required.", "error")
        return redirect(url_for("admin_dashboard"))

    try:
        date.fromisoformat(expiry_date)
    except ValueError:
        flash("Enter a valid expiry date.", "error")
        return redirect(url_for("admin_dashboard"))

    with get_db() as db:

        db.execute("""
            INSERT INTO batches (
                drug_id,
                batch_number,
                quantity,
                supplier,
                date_received,
                expiry_date,
                storage_conditions
            )
            VALUES (?, ?, ?, ?, ?, ?, ?)
        """, (
            drug_id,
            batch_number,
            quantity,
            request.form.get("supplier", "").strip(),
            request.form.get("date_received", ""),
            expiry_date,
            request.form.get("storage_conditions", "").strip()
        ))

        db.commit()

    flash("Batch added successfully.", "success")

    return redirect(url_for("admin_dashboard"))


# -----------------------------
# UPDATE BATCH
# -----------------------------

@app.route("/admin/batches/<int:batch_id>/update", methods=["POST"])
@admin_required
def update_batch(batch_id):

    batch_number = request.form.get("batch_number", "").strip()
    expiry_date = request.form.get("expiry_date", "")

    try:
        quantity = int(request.form.get("quantity", ""))
        if quantity < 0:
            raise ValueError
    except ValueError:
        flash("Enter a valid non-negative quantity.", "error")
        return redirect(url_for("admin_dashboard"))

    if not batch_number or not expiry_date:
        flash("Batch number and expiry date are required.", "error")
        return redirect(url_for("admin_dashboard"))

    try:
        date.fromisoformat(expiry_date)
    except ValueError:
        flash("Enter a valid expiry date.", "error")
        return redirect(url_for("admin_dashboard"))

    with get_db() as db:

        cursor = db.execute("""
            UPDATE batches SET
                batch_number = ?,
                quantity = ?,
                supplier = ?,
                date_received = ?,
                expiry_date = ?,
                storage_conditions = ?
            WHERE id = ?
        """, (
            batch_number,
            quantity,
            request.form.get("supplier", "").strip(),
            request.form.get("date_received", ""),
            expiry_date,
            request.form.get("storage_conditions", "").strip(),
            batch_id
        ))

        db.commit()

        if cursor.rowcount == 0:
            abort(404)

    flash("Batch information updated.", "success")

    return redirect(url_for("admin_dashboard"))


# -----------------------------
# DELETE BATCH
# -----------------------------

@app.route("/admin/batches/<int:batch_id>/delete", methods=["POST"])
@admin_required
def delete_batch(batch_id):

    with get_db() as db:

        cursor = db.execute(
            "DELETE FROM batches WHERE id = ?",
            (batch_id,)
        )

        db.commit()

        if cursor.rowcount == 0:
            abort(404)

    flash("Batch deleted successfully.", "success")

    return redirect(url_for("admin_dashboard"))


# -----------------------------
# RUN APPLICATION
# -----------------------------

if __name__ == "__main__":
    app.run(debug=True)
