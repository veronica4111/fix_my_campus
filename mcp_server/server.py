"""FixMyCampus MCP server.

Step 4: bearer-token authentication with two roles.
  student token -> create_report, get_report_status
  admin token   -> everything (also search_reports, update_report_status)
A request without a valid token is rejected with HTTP 401 before any tool runs.

Logic mirrors the Flask app (app/repository.py) so both behave the same.
"""
from __future__ import annotations

import contextvars
import hmac
import json
import os
import secrets
import sys
from datetime import datetime
from typing import Literal

import pymysql
from pymysql.cursors import DictCursor
from mcp.server.fastmcp import FastMCP

Status = Literal["Pending", "In Progress", "Resolved"]
Category = Literal["Electricity", "Furniture", "Air Conditioning", "Cleaning", "Other"]

mcp = FastMCP(
    "fixmycampus",
    instructions=(
        "FixMyCampus maintenance reports. Students create reports and check one "
        "report by its tracking code. Admins search reports and change status."
    ),
    host="0.0.0.0",
    port=int(os.environ.get("MCP_PORT", "8000")),
    stateless_http=True,
)

# ---------------------------------------------------------------- database

def connect():
    return pymysql.connect(
        host=os.environ["MYSQL_HOST"],
        port=int(os.environ.get("MYSQL_PORT", "3306")),
        database=os.environ["MYSQL_DATABASE"],
        user=os.environ["MYSQL_USER"],
        password=os.environ["MYSQL_PASSWORD"],
        connect_timeout=5, read_timeout=5, write_timeout=5,
        charset="utf8mb4", cursorclass=DictCursor, autocommit=False,
    )


_SELECT_REPORT = """SELECT r.id, r.tracking_code, r.title, r.description,
    c.name AS category, r.building, r.room, r.status, r.image_key,
    r.created_at, r.updated_at, r.resolved_at
    FROM reports r JOIN categories c ON c.id = r.category_id"""


def _clean(row: dict) -> dict:
    """Make a DB row JSON-friendly (datetimes -> text). Never return image_key."""
    out = {}
    for key, value in row.items():
        if key == "image_key":
            continue
        out[key] = value.isoformat(sep=" ") if isinstance(value, datetime) else value
    return out


def _image_url(image_key: str | None) -> str | None:
    """Short-lived (5 min) link to the photo, same as the Flask app."""
    if not image_key or not os.environ.get("S3_BUCKET"):
        return None
    try:
        import boto3
        from botocore.config import Config

        client = boto3.client(
            "s3", region_name=os.environ.get("AWS_REGION", "us-east-1"),
            config=Config(signature_version="s3v4"),
        )
        return client.generate_presigned_url(
            "get_object",
            Params={"Bucket": os.environ["S3_BUCKET"], "Key": image_key},
            ExpiresIn=300,
        )
    except Exception:
        return None


def _text(value: str, field: str, min_len: int, max_len: int) -> str:
    value = (value or "").strip()
    if not (min_len <= len(value) <= max_len):
        raise ValueError(f"{field} must be {min_len}-{max_len} characters.")
    return value


# ---------------------------------------------------------------- security
# Tokens come from environment variables (never from the code or Git).

STUDENT_TOKEN = os.environ.get("MCP_STUDENT_TOKEN", "")
ADMIN_TOKEN = os.environ.get("MCP_ADMIN_TOKEN", "")
_role: contextvars.ContextVar[str | None] = contextvars.ContextVar("role", default=None)


def _check_token_config() -> None:
    for name, value in (("MCP_STUDENT_TOKEN", STUDENT_TOKEN), ("MCP_ADMIN_TOKEN", ADMIN_TOKEN)):
        if len(value) < 24:
            sys.exit(f"{name} must be set and at least 24 characters long.")
    if hmac.compare_digest(STUDENT_TOKEN.encode(), ADMIN_TOKEN.encode()):
        sys.exit("MCP_STUDENT_TOKEN and MCP_ADMIN_TOKEN must be different.")


def _role_for(token: str) -> str | None:
    # Constant-time comparison. Check admin first so the roles never overlap.
    if hmac.compare_digest(token.encode(), ADMIN_TOKEN.encode()):
        return "admin"
    if hmac.compare_digest(token.encode(), STUDENT_TOKEN.encode()):
        return "student"
    return None


def require_role(*allowed: str) -> None:
    """Called at the top of every tool. Fails closed if no role is known."""
    if _role.get() not in allowed:
        raise PermissionError("This tool requires an admin token.")


class BearerAuth:
    """ASGI middleware: no valid 'Authorization: Bearer <token>' -> HTTP 401."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":          # lifespan etc. pass straight through
            return await self.app(scope, receive, send)

        headers = {k.decode().lower(): v.decode() for k, v in scope["headers"]}
        header = headers.get("authorization", "")
        scheme, _, token = header.partition(" ")
        role = _role_for(token.strip()) if scheme.lower() == "bearer" and token.strip() else None

        if role is None:
            reason = "missing" if not header else "invalid"
            print(f"AUTH REJECTED ({reason} token) {scope['method']} {scope['path']}", flush=True)
            body = json.dumps({"error": "unauthorized",
                               "detail": "Missing or invalid bearer token."}).encode()
            await send({"type": "http.response.start", "status": 401, "headers": [
                (b"content-type", b"application/json"),
                (b"www-authenticate", b'Bearer realm="fixmycampus"'),
                (b"content-length", str(len(body)).encode()),
            ]})
            await send({"type": "http.response.body", "body": body})
            return

        reset = _role.set(role)
        try:
            await self.app(scope, receive, send)
        finally:
            _role.reset(reset)


# ------------------------------------------------------------------- tools

@mcp.tool()
def create_report(
    title: str,
    description: str,
    category: Category,
    building: str,
    room: str,
) -> dict:
    """Create a new maintenance report with status Pending.

    Returns the tracking_code. The student must keep it: it is the only way
    to look the report up again.
    """
    require_role("student", "admin")
    title = _text(title, "title", 5, 120)
    description = _text(description, "description", 10, 2000)
    building = _text(building, "building", 1, 60)
    room = _text(room, "room", 1, 60)

    tracking_code = secrets.token_urlsafe(18)
    with connect() as conn:
        try:
            with conn.cursor() as cur:
                cur.execute("SELECT id FROM categories WHERE name = %s", (category,))
                cat = cur.fetchone()
                if cat is None:
                    raise ValueError("Unknown category.")
                cur.execute(
                    "INSERT INTO reports (tracking_code, title, description, "
                    "category_id, building, room, status) "
                    "VALUES (%s, %s, %s, %s, %s, %s, 'Pending')",
                    (tracking_code, title, description, cat["id"], building, room),
                )
                cur.execute(
                    "INSERT INTO report_updates (report_id, status, admin_comment) "
                    "VALUES (%s, 'Pending', NULL)",
                    (cur.lastrowid,),
                )
            conn.commit()
        except Exception:
            conn.rollback()
            raise
    return {"tracking_code": tracking_code, "status": "Pending"}


@mcp.tool()
def get_report_status(tracking_code: str) -> dict:
    """Get one report, its photo link and its update history, by tracking_code."""
    require_role("student", "admin")
    tracking_code = _text(tracking_code, "tracking_code", 1, 32)
    with connect() as conn, conn.cursor() as cur:
        cur.execute(_SELECT_REPORT + " WHERE r.tracking_code = %s", (tracking_code,))
        report = cur.fetchone()
        if report is None:
            raise ValueError("No report found for that tracking code.")
        cur.execute(
            "SELECT u.status, u.admin_comment, u.created_at FROM report_updates u "
            "JOIN reports r ON r.id = u.report_id WHERE r.tracking_code = %s "
            "ORDER BY u.created_at DESC, u.id DESC",
            (tracking_code,),
        )
        history = [_clean(row) for row in cur.fetchall()]
    result = _clean(report)
    result["image_url"] = _image_url(report["image_key"])
    result["history"] = history
    return result


@mcp.tool()
def search_reports(
    status: Status | None = None,
    category: Category | None = None,
    building: str | None = None,
    limit: int = 20,
) -> list[dict]:
    """(Admin) List reports, newest first, optionally filtered. Max 50 rows."""
    require_role("admin")
    limit = max(1, min(int(limit), 50))
    where, params = [], []
    if status:
        where.append("r.status = %s")
        params.append(status)
    if category:
        where.append("c.name = %s")
        params.append(category)
    if building:
        where.append("r.building = %s")
        params.append(_text(building, "building", 1, 60))
    sql = _SELECT_REPORT
    if where:
        sql += " WHERE " + " AND ".join(where)
    sql += " ORDER BY r.created_at DESC, r.id DESC LIMIT %s"
    params.append(limit)
    with connect() as conn, conn.cursor() as cur:
        cur.execute(sql, params)
        return [_clean(row) for row in cur.fetchall()]


@mcp.tool()
def update_report_status(
    tracking_code: str,
    status: Status,
    comment: str = "",
) -> dict:
    """(Admin) Change a report's status and add an optional short comment."""
    require_role("admin")
    tracking_code = _text(tracking_code, "tracking_code", 1, 32)
    comment = (comment or "").strip()
    if len(comment) > 300:
        raise ValueError("comment must be 300 characters or fewer.")
    with connect() as conn:
        try:
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT id FROM reports WHERE tracking_code = %s FOR UPDATE",
                    (tracking_code,),
                )
                row = cur.fetchone()
                if row is None:
                    raise ValueError("No report found for that tracking code.")
                cur.execute(
                    "UPDATE reports SET status = %s, resolved_at = CASE "
                    "WHEN %s = 'Resolved' THEN COALESCE(resolved_at, CURRENT_TIMESTAMP) "
                    "ELSE NULL END WHERE id = %s",
                    (status, status, row["id"]),
                )
                cur.execute(
                    "INSERT INTO report_updates (report_id, status, admin_comment) "
                    "VALUES (%s, %s, %s)",
                    (row["id"], status, comment or None),
                )
            conn.commit()
        except Exception:
            conn.rollback()
            raise
    return {"tracking_code": tracking_code, "status": status}


def build_app():
    """The MCP app wrapped in the authentication middleware."""
    return BearerAuth(mcp.streamable_http_app())


if __name__ == "__main__":
    import uvicorn

    _check_token_config()
    uvicorn.run(build_app(), host="0.0.0.0", port=int(os.environ.get("MCP_PORT", "8000")))