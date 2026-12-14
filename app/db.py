"""MySQL connection helpers for repositories and /healthz/db."""
import os

import pymysql
from pymysql.cursors import DictCursor


def connect(timeout: int = 5):
    required = ("MYSQL_HOST", "MYSQL_DATABASE", "MYSQL_USER", "MYSQL_PASSWORD")
    missing = [key for key in required if not os.environ.get(key)]
    if missing:
        raise RuntimeError("MySQL configuration is incomplete: " + ", ".join(missing))
    return pymysql.connect(
        host=os.environ["MYSQL_HOST"],
        port=int(os.environ.get("MYSQL_PORT", "3306")),
        database=os.environ["MYSQL_DATABASE"],
        user=os.environ["MYSQL_USER"],
        password=os.environ["MYSQL_PASSWORD"],
        connect_timeout=timeout,
        read_timeout=timeout,
        write_timeout=timeout,
        charset="utf8mb4",
        cursorclass=DictCursor,
        autocommit=False,
    )


def check_connection(timeout: int = 3) -> tuple[bool, str]:
    connection = None
    try:
        connection = connect(timeout)
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
            cursor.fetchone()
        return True, "ok"
    except Exception as exc:
        # Return a useful error class without exposing driver connection details.
        return False, type(exc).__name__
    finally:
        if connection is not None:
            connection.close()
