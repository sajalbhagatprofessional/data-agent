"""
Rules:
1. One statement only, and it has to start with SELECT or WITH.
2. No write keywords anywhere in the text.
3. The database file is opened read-only, so SQLite itself refuses writes.
4. An authorizer denies anything that is not a read.
5. Row and time limits, so one bad query cannot hang the app.

This script checks the query given by the AI based on some rules to ensure safty.
I planned to use AI as a judge first but it can be unreliable without specific skill
and context so I decided to set specific rules, it can be a good future improvement.
"""

import re
import sqlite3
import time
from pathlib import Path

BLOCKED = {
    "insert", "update", "delete", "drop", "alter", "create", "truncate",
    "replace", "attach", "detach", "pragma", "vacuum", "reindex",
}
MAX_ROWS = 100
TIME_LIMIT_SECONDS = 3


class UnsafeQuery(Exception):
    pass


def validate_sql(sql: str) -> str:
    cleaned = sql.strip().rstrip(";").strip()
    if not cleaned:
        raise UnsafeQuery("The model returned an empty query.")
    if ";" in cleaned:
        raise UnsafeQuery("Only one SQL statement is allowed.")
    first_word = re.split(r"\s+", cleaned.lower(), maxsplit=1)[0]
    if first_word not in {"select", "with"}:
        raise UnsafeQuery("Only SELECT queries are allowed.")
    words = set(re.findall(r"[a-z_]+", cleaned.lower()))
    blocked = words & BLOCKED
    if blocked:
        raise UnsafeQuery(f"Blocked keyword in query: {sorted(blocked)[0]}")
    return cleaned


def _authorizer(action, _arg1, _arg2, _db, _source):
    allowed = {
        sqlite3.SQLITE_SELECT,
        sqlite3.SQLITE_READ,
        sqlite3.SQLITE_FUNCTION,
        sqlite3.SQLITE_RECURSIVE,
    }
    return sqlite3.SQLITE_OK if action in allowed else sqlite3.SQLITE_DENY


def run_read_only(db_path: Path, sql: str, max_rows: int = MAX_ROWS) -> tuple[list[str], list[list]]:
    cleaned = validate_sql(sql)
    # I am using readonly mode so the AI can not write to database
    conn = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
    try:
        conn.set_authorizer(_authorizer)
        deadline = time.monotonic() + TIME_LIMIT_SECONDS
        conn.set_progress_handler(
            lambda: 1 if time.monotonic() > deadline else 0, 10_000
        )
        cursor = conn.execute(cleaned)
        columns = [d[0] for d in cursor.description or []]
        rows = [list(row) for row in cursor.fetchmany(max_rows)]
        return columns, rows
    finally:
        conn.close()
