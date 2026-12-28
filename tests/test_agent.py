"""My basic tests. Run with: python -m pytest tests -q
Or without pytest: python tests/test_agent.py
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from agent import _demo_sql, ask, report_csv, route
from safety import UnsafeQuery, validate_sql


def test_router():
    assert route("export the daily report as csv") == "etl"
    assert route("revenue by ticket type") == "sql"


def test_safety_blocks_writes():
    for bad in ("DELETE FROM orders", "SELECT 1; DROP TABLE orders",
                "UPDATE guests SET is_member = 1", "PRAGMA table_info(orders)"):
        try:
            validate_sql(bad)
        except UnsafeQuery:
            continue
        raise AssertionError(f"should have blocked: {bad}")


def test_safety_allows_select():
    assert validate_sql("SELECT COUNT(*) FROM orders").startswith("SELECT")


def test_demo_question_runs():
    result = ask("Show revenue by ticket type")
    assert result["rows"], "expected revenue rows"
    assert result["source"] == "built-in demo query"


def test_builtin_scope_guard():
    # The exact chip questions always keep their hand-written SQL.
    for question in (
            "Show revenue by ticket type",
            "Which time slots are closest to sold out?",
            "What is the no-show rate for members vs guests?",
            "What is the peak entry hour?",
            "Show upcoming group bookings",
            "Why do guests get refunds?",
            "Compare online vs box office channel revenue"):
        assert _demo_sql(question), question

    # A scope-changing modifier must not reuse an all-time built-in query.
    for question in (
            "weekend revenue by ticket type",
            "weekday revenue by ticket type",
            "revenue by ticket type on Saturdays",
            "revenue by ticket type by channel",
            "revenue by ticket type for online orders",
            "monthly revenue by ticket type",
            "no-show rate by entry hour",
            "peak entry hour on weekends",
            "school group bookings",
            "unpaid group bookings",
            "group bookings next month",
            "refund reasons for weather",
            "fullest time slots tomorrow",
            "channel revenue for online orders only",
            "revenue by ticket type in June",
            "revenue by ticket type before 2026-06-01",
            "how many group bookings are there"):
        assert _demo_sql(question) is None, question


def test_report_csv():
    csv_text = report_csv("daily_summary")
    assert csv_text.startswith("date,orders,tickets,revenue_dollars")


if __name__ == "__main__":
    test_router()
    test_safety_blocks_writes()
    test_safety_allows_select()
    test_demo_question_runs()
    test_builtin_scope_guard()
    test_report_csv()
    print("All tests passed.")
