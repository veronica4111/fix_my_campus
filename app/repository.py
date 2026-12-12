"""Data-access boundary between the frontend and the (not yet written) MySQL backend.

The frontend only talks to this interface. Today the only implementation is a
read-only DemoRepository over synthetic data. Write operations raise
NotImplementedError so the UI shows an honest "not implemented yet" message
instead of pretending to save anything.

The backend owner replaces DemoRepository with a MySQL-backed class that
implements the same four methods (see docs/API_CONTRACT.md) and returns it
from get_repository().
"""
from __future__ import annotations

from .demo_data import DEMO_REPORTS


class RepositoryNotImplemented(NotImplementedError):
    """Raised by operations that have no backend behind them yet."""


class DemoRepository:
    is_demo = True

    def list_reports(self) -> list[dict]:
        return sorted(DEMO_REPORTS, key=lambda r: r["created_at"], reverse=True)

    def get_report(self, report_id: int) -> dict | None:
        return next((r for r in DEMO_REPORTS if r["id"] == report_id), None)

    def create_report(self, data: dict, image=None) -> dict:
        raise RepositoryNotImplemented(
            "POST /api/reports (insert into MySQL, upload image to S3) is not implemented yet."
        )

    def update_status(self, report_id: int, status: str, admin_update: str) -> dict:
        raise RepositoryNotImplemented(
            "PATCH /api/reports/<id>/status (update MySQL row) is not implemented yet."
        )


def get_repository():
    return DemoRepository()
