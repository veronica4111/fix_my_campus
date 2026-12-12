import hmac
import os
from functools import wraps

from flask import (Blueprint, abort, current_app, flash, jsonify, redirect,
                   render_template, request, session, url_for)

from .db import check_connection
from .demo_data import CATEGORIES, STATUSES
from .repository import RepositoryNotImplemented

bp = Blueprint("main", __name__)

ALLOWED_IMAGE_TYPES = {"image/jpeg", "image/png", "image/webp"}


def repo():
    return current_app.extensions["repository"]


def admin_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if not session.get("is_admin"):
            return redirect(url_for("main.admin_login", next=request.path))
        return view(*args, **kwargs)

    return wrapped


# ---- health -----------------------------------------------------------

@bp.get("/healthz")
def healthz():
    """Liveness only: does not touch the database. Used by the container health check."""
    return jsonify(status="ok")


@bp.get("/healthz/db")
def healthz_db():
    """Flask -> MySQL connectivity probe for deployment verification."""
    ok, detail = check_connection()
    return jsonify(status="ok" if ok else "error", detail=detail), (200 if ok else 503)


# ---- student / staff --------------------------------------------------

@bp.get("/")
def index():
    status = request.args.get("status", "")
    reports = repo().list_reports()
    counts = {s: sum(1 for r in reports if r["status"] == s) for s in STATUSES}
    counts["total"] = len(reports)
    if status in STATUSES:
        reports = [r for r in reports if r["status"] == status]
    return render_template("index.html", reports=reports, statuses=STATUSES,
                           active_status=status, counts=counts)


@bp.route("/reports/new", methods=["GET", "POST"])
def new_report():
    form = {}
    error = None
    if request.method == "POST":
        form = {k: request.form.get(k, "").strip()
                for k in ("title", "description", "category", "building", "room")}
        image = request.files.get("image")
        error = validate_report(form, image)
        if not error:
            try:
                report = repo().create_report(form, image if image and image.filename else None)
                return redirect(url_for("main.report_detail", report_id=report["id"], submitted=1))
            except RepositoryNotImplemented as exc:
                error = f"Your report was NOT saved. {exc}"
    return render_template("new_report.html", categories=CATEGORIES, form=form, error=error)


def validate_report(form, image):
    if len(form["title"]) < 5:
        return "Title must be at least 5 characters."
    if len(form["description"]) < 10:
        return "Description must be at least 10 characters."
    if form["category"] not in CATEGORIES:
        return "Choose a category."
    if not form["building"] or not form["room"]:
        return "Building and room are required."
    if image and image.filename and image.mimetype not in ALLOWED_IMAGE_TYPES:
        return "Image must be a JPG, PNG or WebP file."
    return None


@bp.get("/reports/<int:report_id>")
def report_detail(report_id):
    report = repo().get_report(report_id)
    if report is None:
        abort(404)
    return render_template("report_detail.html", report=report,
                           submitted=request.args.get("submitted") == "1")


# ---- admin ------------------------------------------------------------

@bp.route("/admin/login", methods=["GET", "POST"])
def admin_login():
    error = None
    if request.method == "POST":
        expected = os.environ.get("ADMIN_PASSWORD", "")
        supplied = request.form.get("password", "")
        if not expected:
            error = "Admin login is disabled: ADMIN_PASSWORD is not set on the server."
        elif hmac.compare_digest(supplied.encode(), expected.encode()):
            session["is_admin"] = True
            nxt = request.args.get("next", "")
            return redirect(nxt if nxt.startswith("/admin") else url_for("main.admin_dashboard"))
        else:
            error = "Incorrect password."
    return render_template("admin_login.html", error=error)


@bp.post("/admin/logout")
def admin_logout():
    session.clear()
    return redirect(url_for("main.index"))


@bp.get("/admin")
@admin_required
def admin_dashboard():
    status = request.args.get("status", "")
    reports = repo().list_reports()
    counts = {s: sum(1 for r in reports if r["status"] == s) for s in STATUSES}
    if status in STATUSES:
        reports = [r for r in reports if r["status"] == status]
    return render_template("admin_dashboard.html", reports=reports, counts=counts,
                           statuses=STATUSES, active_status=status)


@bp.route("/admin/reports/<int:report_id>", methods=["GET", "POST"])
@admin_required
def admin_report(report_id):
    report = repo().get_report(report_id)
    if report is None:
        abort(404)
    error = None
    if request.method == "POST":
        status = request.form.get("status", "")
        note = request.form.get("admin_update", "").strip()
        if status not in STATUSES:
            error = "Choose a valid status."
        elif len(note) > 300:
            error = "Update must be 300 characters or fewer."
        else:
            try:
                repo().update_status(report_id, status, note)
                flash("Status updated.")
                return redirect(url_for("main.admin_report", report_id=report_id))
            except RepositoryNotImplemented as exc:
                error = f"Status was NOT changed. {exc}"
    return render_template("admin_report.html", report=report, statuses=STATUSES, error=error)


@bp.app_errorhandler(404)
def not_found(_):
    return render_template("error.html", code=404, message="We couldn't find that page."), 404


@bp.app_errorhandler(413)
def too_large(_):
    return render_template("error.html", code=413, message="That upload is too large (5 MB max)."), 413
