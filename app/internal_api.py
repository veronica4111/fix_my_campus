"""Internal JSON API used only by the MCP server (service-to-service).

The MCP server never touches MySQL. It calls these endpoints over the private
Compose network, and this module reuses the app's repository and validation so
business rules and permissions stay in one place.

Every request must carry the shared secret in the X-Internal-Secret header
(INTERNAL_API_SECRET in .env). If the variable is not set the API is disabled,
so the core application works exactly as before.
"""
import hmac
import os

from flask import Blueprint, current_app, jsonify, request

from .demo_data import STATUSES
from .repository import RepositoryError, RepositoryNotImplemented
from .routes import report_image_url, validate_report

internal_bp = Blueprint("internal", __name__, url_prefix="/internal")

FIELD_LIMITS = {"title": 120, "description": 2000, "building": 60, "room": 60}


def repo():
    return current_app.extensions["repository"]


@internal_bp.before_request
def require_secret():
    expected = os.environ.get("INTERNAL_API_SECRET", "")
    if not expected:
        return jsonify(error="not found"), 404          # API disabled
    supplied = request.headers.get("X-Internal-Secret", "")
    if not hmac.compare_digest(supplied.encode(), expected.encode()):
        return jsonify(error="unauthorized"), 401
    return None


@internal_bp.errorhandler(RepositoryError)
@internal_bp.errorhandler(RepositoryNotImplemented)
def storage_unavailable(error):
    return jsonify(error=str(error)), 503


def _iso(value):
    return value.isoformat(sep=" ") if hasattr(value, "isoformat") else value


def _public(report):
    """Report as safe JSON: no numeric id, no S3 key."""
    hidden = {"id", "image_key", "image_url", "category_id"}
    return {k: _iso(v) for k, v in dict(report).items() if k not in hidden}


@internal_bp.post("/reports")
def create_report():
    data = request.get_json(silent=True) or {}
    form = {k: str(data.get(k, "")).strip()
            for k in ("title", "description", "category", "building", "room")}
    for field, limit in FIELD_LIMITS.items():
        if len(form[field]) > limit:
            return jsonify(error=f"{field} must be {limit} characters or fewer."), 400
    categories = [row["name"] for row in repo().get_categories()]
    error = validate_report(form, None, categories)
    if error:
        return jsonify(error=error), 400
    report = repo().create_report(form, None)
    return jsonify(tracking_code=report["tracking_code"], status=report["status"]), 201


@internal_bp.get("/reports")
def list_reports():
    status = request.args.get("status", "")
    category = request.args.get("category", "")
    building = request.args.get("building", "")
    limit = max(1, min(request.args.get("limit", 20, type=int), 50))
    if status and status not in STATUSES:
        return jsonify(error="Invalid status."), 400
    rows = repo().list_reports()
    if status:
        rows = [r for r in rows if r["status"] == status]
    if category:
        rows = [r for r in rows if r["category"] == category]
    if building:
        rows = [r for r in rows if r["building"] == building]
    return jsonify(reports=[_public(r) for r in rows[:limit]])


@internal_bp.get("/reports/<tracking_code>")
def get_report(tracking_code):
    report = repo().get_report_by_tracking_code(tracking_code)
    if report is None:
        return jsonify(error="No report found for that tracking code."), 404
    out = _public(report)
    out["image_url"] = report_image_url(report)
    history = repo().list_status_updates(report["id"]) or []
    out["history"] = [{k: _iso(v) for k, v in dict(h).items()} for h in history]
    return jsonify(out)


@internal_bp.post("/reports/<tracking_code>/status")
def update_status(tracking_code):
    data = request.get_json(silent=True) or {}
    status = str(data.get("status", ""))
    note = str(data.get("comment", "")).strip()
    if status not in STATUSES:
        return jsonify(error="Choose a valid status."), 400
    if len(note) > 300:
        return jsonify(error="comment must be 300 characters or fewer."), 400
    report = repo().get_report_by_tracking_code(tracking_code)
    if report is None:
        return jsonify(error="No report found for that tracking code."), 404
    updated = repo().update_status(report["id"], status, note)
    if updated is None:
        return jsonify(error="No report found for that tracking code."), 404
    return jsonify(tracking_code=tracking_code, status=updated["status"])
