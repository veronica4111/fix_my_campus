"""MySQL connectivity check used by /healthz/db.

Reads connection settings from the environment (set via compose.yaml).
This is only a connectivity probe for deployment verification; it is not
the data layer.
"""
import os

import pymysql


def check_connection(timeout: int = 3) -> tuple[bool, str]:
    try:
        conn = pymysql.connect(
            host=os.environ.get("MYSQL_HOST", "db"),
            port=int(os.environ.get("MYSQL_PORT", "3306")),
            user=os.environ.get("MYSQL_USER", ""),
            password=os.environ.get("MYSQL_PASSWORD", ""),
            database=os.environ.get("MYSQL_DATABASE", ""),
            connect_timeout=timeout,
        )
        try:
            with conn.cursor() as cur:
                cur.execute("SELECT 1")
                cur.fetchone()
        finally:
            conn.close()
        return True, "ok"
    except Exception as exc:  # report the reason, never credentials
        return False, f"{type(exc).__name__}: {exc}"
