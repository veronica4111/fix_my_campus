import hmac
import os
from functools import wraps

from flask import (Blueprint, abort, current_app, flash, jsonify, redirect,
                   render_template, request, session, url_for)

from .db import check_connection
from .demo_data import CATEGORIES, STATUSES
from .repository import RepositoryError, RepositoryNotImplemented
from . import storage

bp = Blueprint("main", __name__)

ALLOWED_IMAGE_TYPES = {"image/jpeg", "image/png", "image/webp"}


def repo():
    return current_app.extensions["repository"]


def report_image_url(report):
    if report.get("image_key") and storage.is_configured():
        try:
            return storage.presigned_url(report["image_key"], expires=300)
        except Exception:
            current_app.logger.exception("Could not generate report photo URL")
    return None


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


@bp.get("/healthz/storage")
def healthz_storage():
    try:
        selected = storage.backend()
        configured = storage.is_configured()
    except Exception:
        current_app.logger.exception("Storage backend selection failed")
        selected = os.environ.get("STORAGE_BACKEND", "s3").strip().lower()
        configured = False
        ok = False
    else:
        ok = configured
        if configured:
            try:
                storage.check_backend()
            except Exception:
                current_app.logger.exception("Storage health check failed")
                ok = False
    return jsonify(backend=selected, configured=configured,
                   status="ok" if ok else "error"), (200 if ok else 503)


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
    categories = [row["name"] for row in repo().get_categories()]
    if request.method == "POST":
        form = {k: request.form.get(k, "").strip()
                for k in ("title", "description", "category", "building", "room")}
        image = request.files.get("image")
        error = validate_report(form, image, categories)
        if not error:
            try:
                report = repo().create_report(form, image if image and image.filename else None)
                if image and image.filename and not report.get("image_key"):
                    flash("Your report was saved, but its photo was not stored. Photo storage is unavailable or the upload failed.", "warning")
                return redirect(url_for("main.report_detail", tracking_code=report["tracking_code"], submitted=1))
            except RepositoryNotImplemented as exc:
                error = f"Your report was NOT saved. {exc}"
            except RepositoryError as exc:
                error = str(exc)
    return render_template("new_report.html", categories=categories, form=form, error=error)


def validate_report(form, image, categories=None):
    if len(form["title"]) < 5:
        return "Title must be at least 5 characters."
    if len(form["description"]) < 10:
        return "Description must be at least 10 characters."
    if form["category"] not in (CATEGORIES if categories is None else categories):
        return "Choose a category."
    if not form["building"] or not form["room"]:
        return "Building and room are required."
    if image and image.filename and image.mimetype not in ALLOWED_IMAGE_TYPES:
        return "Image must be a JPG, PNG or WebP file."
    return None


@bp.get("/reports/<tracking_code>")
def report_detail(tracking_code):
    report = repo().get_report_by_tracking_code(tracking_code)
    if report is None:
        abort(404)
    report = dict(report)
    report["image_url"] = report_image_url(report)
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
    report = dict(report)
    report["image_url"] = report_image_url(report)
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
                updated = repo().update_status(report_id, status, note)
                if updated is None:
                    abort(404)
                flash("Status updated.")
                return redirect(url_for("main.admin_report", report_id=report_id))
            except RepositoryNotImplemented as exc:
                error = f"Status was NOT changed. {exc}"
            except RepositoryError as exc:
                error = str(exc)
    history = repo().list_status_updates(report_id)
    return render_template("admin_report.html", report=report, statuses=STATUSES, error=error,
                           history=history or [])


@bp.app_errorhandler(404)
def not_found(_):
    return render_template("error.html", code=404, message="We couldn't find that page."), 404


@bp.app_errorhandler(413)
def too_large(_):
    return render_template("error.html", code=413, message="That upload is too large (5 MB max)."), 413


@bp.app_errorhandler(RepositoryError)
def repository_unavailable(error):
    """Turn uncaught storage failures into a clear service-unavailable page."""
    return render_template("error.html", code=503, message=str(error)), 503
