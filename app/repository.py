"""Report storage boundary for the Flask application."""
from __future__ import annotations

import os
import secrets
import logging

from .db import connect
from .demo_data import CATEGORIES, DEMO_REPORTS
from . import storage

logger = logging.getLogger(__name__)


class RepositoryNotImplemented(NotImplementedError):
    """Raised by write methods in read-only demo mode."""


class RepositoryError(RuntimeError):
    """Sanitized storage error safe to show in the web application."""


class DemoRepository:
    is_demo = True

    def __init__(self):
        self._reports = [dict(r, tracking_code=secrets.token_urlsafe(18)) for r in DEMO_REPORTS]

    def get_categories(self):
        return [{"id": i + 1, "name": name} for i, name in enumerate(CATEGORIES)]

    def list_reports(self):
        return sorted(self._reports, key=lambda r: r["created_at"], reverse=True)

    def get_report(self, report_id):
        return next((r for r in self._reports if r["id"] == report_id), None)

    def get_report_by_tracking_code(self, tracking_code):
        return next((r for r in self._reports if secrets.compare_digest(r["tracking_code"], tracking_code)), None)

    def list_status_updates(self, report_id):
        report = self.get_report(report_id)
        return ([{"status": report["status"], "admin_comment": report.get("admin_update"),
                  "created_at": report["updated_at"]}] if report else None)

    def create_report(self, data, image=None):
        raise RepositoryNotImplemented("Demo reports cannot be saved.")

    def update_status(self, report_id, status, admin_update):
        raise RepositoryNotImplemented("Demo report status cannot be changed.")


class MySQLRepository:
    is_demo = False

    _SELECT_REPORT = """SELECT r.id, r.tracking_code, r.title, r.description, c.name AS category,
        r.category_id, r.building, r.room, r.status, r.image_key, r.created_at,
        r.updated_at, r.resolved_at, NULL AS image_url,
        (SELECT u.admin_comment FROM report_updates u WHERE u.report_id = r.id
         AND u.admin_comment IS NOT NULL AND u.admin_comment <> ''
         ORDER BY u.created_at DESC, u.id DESC LIMIT 1) AS admin_update
        FROM reports r JOIN categories c ON c.id = r.category_id"""

    @staticmethod
    def _run(operation, message):
        try:
            return operation()
        except RepositoryError:
            raise
        except Exception:
            raise RepositoryError(message) from None

    def get_categories(self):
        def query():
            with connect() as connection:
                with connection.cursor() as cursor:
                    cursor.execute("SELECT id, name FROM categories ORDER BY name")
                    return cursor.fetchall()
        return self._run(query, "Categories are temporarily unavailable.")

    def list_reports(self):
        def query():
            with connect() as connection:
                with connection.cursor() as cursor:
                    cursor.execute(self._SELECT_REPORT + " ORDER BY r.created_at DESC, r.id DESC")
                    return cursor.fetchall()
        return self._run(query, "Reports are temporarily unavailable. Please try again later.")

    def get_report(self, report_id):
        def query():
            with connect() as connection:
                with connection.cursor() as cursor:
                    cursor.execute(self._SELECT_REPORT + " WHERE r.id = %s", (report_id,))
                    return cursor.fetchone()
        return self._run(query, "Reports are temporarily unavailable. Please try again later.")

    def get_report_by_tracking_code(self, tracking_code):
        def query():
            with connect() as connection:
                with connection.cursor() as cursor:
                    cursor.execute(self._SELECT_REPORT + " WHERE r.tracking_code = %s", (tracking_code,))
                    return cursor.fetchone()
        return self._run(query, "Reports are temporarily unavailable. Please try again later.")

    def create_report(self, data, image=None):
        image_key = None
        if image is not None and storage.is_configured():
            try:
                image_key = storage.upload_report_image(image)
            except Exception:
                logger.exception("Could not upload report photo; saving report without it")

        def query():
            tracking_code = secrets.token_urlsafe(18)
            with connect() as connection:
                try:
                    with connection.cursor() as cursor:
                        cursor.execute("SELECT id FROM categories WHERE name = %s", (data["category"],))
                        category = cursor.fetchone()
                        if category is None:
                            raise RepositoryError("Choose a valid report category.")
                        cursor.execute(
                            "INSERT INTO reports (tracking_code, title, description, category_id, building, room, status, image_key) VALUES (%s, %s, %s, %s, %s, %s, %s, %s)",
                            (tracking_code, data["title"], data["description"], category["id"],
                             data["building"], data["room"], "Pending", image_key),
                        )
                        report_id = cursor.lastrowid
                        cursor.execute(
                            "INSERT INTO report_updates (report_id, status, admin_comment) VALUES (%s, %s, %s)",
                            (report_id, "Pending", None),
                        )
                    connection.commit()
                except Exception:
                    connection.rollback()
                    if image_key:
                        storage.delete_object(image_key)
                    raise
            report = self.get_report_by_tracking_code(tracking_code)
            if report is None:
                raise RepositoryError("The report was saved but could not be retrieved.")
            return report
        return self._run(query, "Your report could not be saved. Please try again later.")

    def update_status(self, report_id, status, admin_update):
        def query():
            with connect() as connection:
                try:
                    with connection.cursor() as cursor:
                        cursor.execute("SELECT id FROM reports WHERE id = %s FOR UPDATE", (report_id,))
                        if cursor.fetchone() is None:
                            return None
                        cursor.execute(
                            "UPDATE reports SET status = %s, resolved_at = CASE WHEN %s = 'Resolved' THEN COALESCE(resolved_at, CURRENT_TIMESTAMP) ELSE NULL END WHERE id = %s",
                            (status, status, report_id),
                        )
                        cursor.execute(
                            "INSERT INTO report_updates (report_id, status, admin_comment) VALUES (%s, %s, %s)",
                            (report_id, status, admin_update.strip() or None),
                        )
                    connection.commit()
                except Exception:
                    connection.rollback()
                    raise
            return self.get_report(report_id)
        return self._run(query, "The report update could not be saved. Please try again later.")

    def list_status_updates(self, report_id):
        def query():
            with connect() as connection:
                with connection.cursor() as cursor:
                    cursor.execute("SELECT id FROM reports WHERE id = %s", (report_id,))
                    if cursor.fetchone() is None:
                        return None
                    cursor.execute(
                        "SELECT status, admin_comment, created_at FROM report_updates WHERE report_id = %s ORDER BY created_at DESC, id DESC",
                        (report_id,),
                    )
                    return cursor.fetchall()
        return self._run(query, "Report history is temporarily unavailable.")


def get_repository():
    mysql_keys = ("MYSQL_HOST", "MYSQL_PORT", "MYSQL_DATABASE", "MYSQL_USER", "MYSQL_PASSWORD")
    database = os.environ.get("MYSQL_DATABASE")
    app_env = os.environ.get("APP_ENV", "development").strip().lower()
    has_partial_mysql_config = any(os.environ.get(key) for key in mysql_keys)
    if database:
        return MySQLRepository()
    if app_env == "production" or has_partial_mysql_config:
        raise RuntimeError("MYSQL_DATABASE is required for production or partially configured MySQL.")
    if app_env in {"development", "test"}:
        return DemoRepository()
    if os.environ.get("DEMO_MODE", "").strip().lower() in {"1", "true", "yes"}:
        return DemoRepository()
    raise RuntimeError("Configure MySQL or explicitly enable development demo mode.")
