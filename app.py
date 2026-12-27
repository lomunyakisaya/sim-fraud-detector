"""Flask entry point for the SIM Registration and Fraud Detection System."""

import os
import secrets

from flask import Flask, flash, redirect, render_template, request, send_file, url_for

from services import Main, RegistrationError, StorageError


app = Flask(__name__)
app.config["SECRET_KEY"] = os.environ.get("FLASK_SECRET_KEY") or secrets.token_hex(32)
system = Main()


def display_error(error):
    flash(str(error), "error")


@app.route("/")
def index():
    try:
        summary = system.dashboard_summary()
        recent_alerts = system.view_alerts()[:5]
        return render_template("index.html", summary=summary, recent_alerts=recent_alerts)
    except StorageError as error:
        return render_template(
            "index.html",
            summary={"customer_count": 0, "sim_count": 0, "active_count": 0, "alert_count": 0},
            recent_alerts=[],
            data_error=str(error),
        )


@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        customer_data = {
            "full_name": request.form.get("full_name", ""),
            "national_id": request.form.get("national_id", ""),
            "contact_number": request.form.get("contact_number", ""),
            "email": request.form.get("email", ""),
        }
        sim_data = {
            "sim_number": request.form.get("sim_number", ""),
            "provider": request.form.get("provider", ""),
        }
        try:
            result = system.register_sim(customer_data, sim_data)
            message = f"SIM {result['sim']['sim_number']} registered successfully."
            if result["existing_customer"]:
                message += " The existing customer profile was reused."
            flash(message, "success")
            return redirect(url_for("records"))
        except (RegistrationError, StorageError, ValueError, TypeError) as error:
            display_error(error)
    return render_template("register.html")


@app.route("/records")
def records():
    search_term = request.args.get("q", "")
    try:
        entries = system.view_records(search_term)
        return render_template("records.html", records=entries, search_term=search_term)
    except StorageError as error:
        display_error(error)
        return render_template("records.html", records=[], search_term=search_term)


@app.route("/alerts", methods=["GET", "POST"])
def alerts():
    if request.method == "POST":
        try:
            system.resolve_alert(
                request.form.get("alert_id", ""),
                request.form.get("decision", ""),
                request.form.get("administrator_name", "Administrator"),
            )
            flash("Fraud alert resolved and the decision was recorded.", "success")
            return redirect(url_for("alerts"))
        except (ValueError, TypeError, StorageError) as error:
            display_error(error)
    try:
        alert_entries = system.view_alerts()
    except StorageError as error:
        display_error(error)
        alert_entries = []
    return render_template("alerts.html", alerts=alert_entries)


@app.route("/reports", methods=["GET", "POST"])
def reports():
    try:
        report = system.generate_report()
    except StorageError as error:
        display_error(error)
        report = {
            "registration_count": 0,
            "provider_totals": {},
            "report_rows": [],
            "registration_path": None,
            "report_path": None,
        }
    if request.method == "POST" and report["registration_path"]:
        return send_file(
            report["registration_path"],
            mimetype="text/csv",
            as_attachment=True,
            download_name="sim_registration_records.csv",
        )
    return render_template("reports.html", report=report)


@app.errorhandler(404)
def page_not_found(_error):
    return render_template("404.html"), 404


if __name__ == "__main__":
    app.run(port="8000")
