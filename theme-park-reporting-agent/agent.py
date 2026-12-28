"""
This is my reporting agent.
every question will move this script in 3 stages.
1. router routes the question as it is an export request or a question about data
2. sql analyst writes query for the question and checks if it is safe or not and then run it
3. etl analyst builds fixed reports

I avoided using exec() to prevent AI from deleting anything from database

I have put some built in questions so demo goes smooth, even when there is no internet
"""

import csv
import io
import re
from datetime import date

from llm_client import ask_llm
from safety import UnsafeQuery, run_read_only
from seed_data import DB_PATH, build_database

SCHEMA_TEXT = """
ticket_types(ticket_type_id, name, price_cents)
time_slots(slot_id, slot_date, start_time, capacity)
guests(guest_id, full_name, email, is_member)
orders(order_id, guest_id, slot_id, channel, status, ordered_at)
order_items(order_item_id, order_id, ticket_type_id, quantity, unit_price_cents)
admissions(admission_id, order_id, checked_in_at, status)
payments(payment_id, order_id, method, amount_cents, status)
refunds(refund_id, order_id, amount_cents, reason)
group_bookings(group_id, group_name, group_type, visit_date, headcount, amount_cents, paid)
Notes: money is in cents, divide by 100.0 for dollars.
orders.status is 'confirmed' or 'cancelled'.
admissions.status is 'checked_in' or 'no_show'.
payments.status is 'paid' or 'refunded'. There is no 'completed' status.
channel is 'online', 'box_office', or 'partner'.
ticket_types names: Adult, Child, Senior, Member, Fast Pass Add-on.
group_bookings.paid is 1 or 0. group_type is school, corporate, community.
ordered_at is when the guest bought. slot_date is the visit date.
For revenue, count confirmed orders only. Use date('now', 'localtime')
for today, not UTC. Weekend means strftime('%w', slot_date) IN ('0','6').
Quarters: Q1 Jan-Mar, Q2 Apr-Jun, Q3 Jul-Sep, Q4 Oct-Dec. For a quarter of the past year, filter the date column to that year and those months explicitly, for example strftime('%Y', ordered_at) = '2026' AND strftime('%m', ordered_at) IN ('04','05','06'). Refunds join to guests through orders: refunds.order_id -> orders.guest_id -> guests.
"""

# The queries for the sample questions were hand written to keep functional when api keys fail
DEMO_QUESTIONS = [
    (("revenue by ticket", "revenue per ticket"),
     "SELECT t.name AS ticket_type, SUM(i.quantity) AS tickets_sold, "
     "ROUND(SUM(i.quantity * i.unit_price_cents) / 100.0, 2) AS revenue_dollars "
     "FROM order_items i JOIN ticket_types t ON t.ticket_type_id = i.ticket_type_id "
     "JOIN orders o ON o.order_id = i.order_id WHERE o.status = 'confirmed' "
     "GROUP BY t.name ORDER BY revenue_dollars DESC"),
    (("sold out", "fullest", "capacity"),
     "SELECT s.slot_date, s.start_time, s.capacity, SUM(i.quantity) AS tickets_sold, "
     "ROUND(100.0 * SUM(i.quantity) / s.capacity, 1) AS percent_full "
     "FROM time_slots s JOIN orders o ON o.slot_id = s.slot_id "
     "JOIN order_items i ON i.order_id = o.order_id "
     "WHERE o.status = 'confirmed' AND i.ticket_type_id != 5 "
     "GROUP BY s.slot_id ORDER BY percent_full DESC LIMIT 10"),
    (("no-show", "no show", "noshow"),
     "SELECT CASE WHEN g.is_member = 1 THEN 'member' ELSE 'guest' END AS guest_type, "
     "COUNT(*) AS orders, "
     "SUM(CASE WHEN a.status = 'no_show' THEN 1 ELSE 0 END) AS no_shows, "
     "ROUND(100.0 * SUM(CASE WHEN a.status = 'no_show' THEN 1 ELSE 0 END) / COUNT(*), 1) "
     "AS no_show_percent FROM admissions a "
     "JOIN orders o ON o.order_id = a.order_id "
     "JOIN guests g ON g.guest_id = o.guest_id GROUP BY guest_type"),
    (("peak", "busiest hour", "entry hour"),
     "SELECT s.start_time, COUNT(*) AS check_ins FROM admissions a "
     "JOIN orders o ON o.order_id = a.order_id "
     "JOIN time_slots s ON s.slot_id = o.slot_id "
     "WHERE a.status = 'checked_in' GROUP BY s.start_time ORDER BY check_ins DESC"),
    (("group", "school"),
     "SELECT group_name, group_type, visit_date, headcount, "
     "ROUND(amount_cents / 100.0, 2) AS amount_dollars, "
     "CASE WHEN paid = 1 THEN 'paid' ELSE 'unpaid' END AS payment "
     "FROM group_bookings WHERE visit_date >= date('now') "
     "ORDER BY visit_date LIMIT 15"),
    (("refund reason", "why do guests get refunds", "refunds by reason"),
     "SELECT reason, COUNT(*) AS refunds, "
     "ROUND(SUM(amount_cents) / 100.0, 2) AS refunded_dollars "
     "FROM refunds GROUP BY reason ORDER BY refunded_dollars DESC"),
    (("channel", "online vs", "box office"),
     "SELECT o.channel, COUNT(DISTINCT o.order_id) AS orders, "
     "ROUND(SUM(p.amount_cents) / 100.0, 2) AS revenue_dollars "
     "FROM orders o JOIN payments p ON p.order_id = o.order_id "
     "WHERE o.status = 'confirmed' AND p.status = 'paid' "
     "GROUP BY o.channel ORDER BY revenue_dollars DESC"),
]

REPORTS = {
    "daily_summary": (
        "SELECT s.slot_date AS date, COUNT(DISTINCT o.order_id) AS orders, "
        "SUM(i.quantity) AS tickets, "
        "ROUND(SUM(i.quantity * i.unit_price_cents) / 100.0, 2) AS revenue_dollars "
        "FROM time_slots s JOIN orders o ON o.slot_id = s.slot_id "
        "JOIN order_items i ON i.order_id = o.order_id "
        "WHERE o.status = 'confirmed' AND s.slot_date <= date('now', 'localtime') GROUP BY s.slot_date ORDER BY s.slot_date"
    ),
    "capacity_by_slot": DEMO_QUESTIONS[1][1].replace("LIMIT 10", "LIMIT 1000"),
    "revenue_by_channel": DEMO_QUESTIONS[6][1],
}


def route(question: str) -> str:
    """Simple router. Export words go to ETL, everything else to SQL.

    A model router is nicer, but this one never fails and I can explain
    every decision it makes. That trade is worth it for a demo.
    """
    text = question.lower()
    if any(word in text for word in ("export", "csv", "download", "report file")):
        return "etl"
    return "sql"


_CANONICAL_DEMO_QUESTIONS = {
    "show revenue by ticket type",
    "which time slots are closest to sold out",
    "what is the no show rate for members vs guests",
    "what is the peak entry hour",
    "show upcoming group bookings",
    "why do guests get refunds",
    "compare online vs box office channel revenue",
}

'''
Scope modifier lets the script decide when to use the LLM to write the query
so the general purpose preset queries are not used when the user wants
specific answers from the data.

'''
_SCOPE_MODIFIER_PATTERNS = (
    # Differen types of time scopes
    r"\b(last|next|previous|prior|recent|upcoming|tomorrow|yesterday|"
    r"today|tonight|quarter|weekends?|weekdays?|mondays?|tuesdays?|"
    r"wednesdays?|thursdays?|fridays?|saturdays?|sundays?)\b",
    r"\b(january|february|march|april|may|june|july|august|september|"
    r"october|november|december)\b",
    r"\b20\d{2}\b",
    r"\b\d+\s*(days?|weeks?|months?|years?)\b",
    # some other ways to group by time
    r"\b(daily|weekly|monthly|yearly|annual|annually|hourly)\b",
    r"\b(by|per|each)\s+(day|date|week|month|year|hour|channel|"
    r"entry hour|guest type)\b",
    # extra filters, comparisions and substitution
    r"\b(only|for|where|with|without|excluding|except|above|below|over|"
    r"under|between|before|after|since|until|from|during)\b",
    r"\b(more than|less than|at least|at most)\b",
    # different ways to aggregate and rank
    r"\b(top|highest|lowest|maximum|minimum|most|least|best|worst|"
    r"largest|smallest|closest|customer|customers|average|median|count|"
    r"how many)\b",
    # Different entities involved and considering their status
    r"\b(members?|guests?|online|box office|partner|schools?|corporate|"
    r"community|paid|unpaid|weather|duplicate|cancelled|confirmed|adult|"
    r"child|senior|fast pass)\b",
)


def _demo_sql(question: str) -> str | None:
    text = question.lower()
    normalized = re.sub(r"[^a-z0-9]+", " ", text).strip()
    if normalized not in _CANONICAL_DEMO_QUESTIONS and any(
            re.search(pattern, text)
            for pattern in _SCOPE_MODIFIER_PATTERNS):
        return None
    for keywords, sql in DEMO_QUESTIONS:
        if any(keyword in text for keyword in keywords):
            return sql
    return None


def _date_hints() -> str:
    today = date.today()
    # giving the context of the current date so model is not
    # confused when it is asked about relative time and date based questions
    q2_year = today.year if today.month >= 7 else today.year - 1
    return (
        f"Today is {today.isoformat()}. "
        f"The last 12 months start {(today.replace(year=today.year - 1)).isoformat()}. "
        f"'Second quarter of the past year' means {q2_year}-04-01 to "
        f"{q2_year}-06-30, use those exact dates. "
    )


def _llm_sql(question: str, correction: str = "") -> tuple[str, str] | None:
    result = ask_llm(
        "You write SQLite SELECT queries for a theme park reporting database. "
        "Reply with one SQL query only, no explanation, no markdown. "
        "Read-only: SELECT only. Always LIMIT to at most 50 rows. "
        + _date_hints() +
        "'Past year' and 'last year' mean the last 12 months from today, "
        "not the previous calendar year, unless a year is named. "
        "Always add an upper bound so future-dated rows are excluded: "
        "ordered_at <= datetime('now', 'localtime').\n"
        f"Schema:\n{SCHEMA_TEXT}",
        question + correction,
    )
    if result is None:
        return None
    provider, reply = result
    sql = re.sub(r"```(?:sql)?|```", "", reply).strip()
    return provider, sql


def _clarify(question: str) -> dict | None:
    text = question.lower()
    if "clarified:" in text:
        return None
    today = date.today()

    if ("past year" in text or "last year" in text) and "quarter" in text:
        q2_year = today.year if today.month >= 7 else today.year - 1
        return {
            "route": "clarify",
            "answer": "Quick check before I run this: which second quarter?",
            "sql": None, "columns": [], "rows": [], "source": "router",
            "options": [
                {"label": f"April to June {q2_year} (most recent)",
                 "question": question + f" clarified: use {q2_year}-04-01 to {q2_year}-06-30"},
                {"label": f"April to June {q2_year - 1} (previous calendar year)",
                 "question": question + f" clarified: use {q2_year - 1}-04-01 to {q2_year - 1}-06-30"},
            ],
        }

    if "revenue" in text and not any(word in text for word in (
            "last", "month", "week", "quarter", "year", "today",
            "channel", "ticket", "weekend", "day", "202")):
        return {
            "route": "clarify",
            "answer": "Quick check: revenue for which period?",
            "sql": None, "columns": [], "rows": [], "source": "router",
            "options": [
                {"label": "Last 30 days",
                 "question": question + " clarified: last 30 days"},
                {"label": "All time in the database",
                 "question": question + " clarified: all time"},
            ],
        }

    return None


def ask(question: str) -> dict:
    build_database()
    if route(question) == "etl":
        return {
            "route": "etl",
            "answer": "Use one of the report buttons below to download a CSV. "
                      "Reports are fixed shapes on purpose, so nothing "
                      "generated ever runs as code.",
            "sql": None, "columns": [], "rows": [], "source": "router",
        }

    # Write requests get a plain refusal. If "delete all orders" goes to a
    # model, it can come back as a SELECT that dumps rows on screen. Nothing
    # gets deleted, but it looks wrong. This agent is read-only, so say so.
    if any(word in question.lower() for word in
           ("delete", "update ", "insert", "drop ", "remove all", "truncate")):
        return {
            "route": "sql",
            "answer": "This agent is read-only, so it cannot change or "
                      "delete data. That is by design.",
            "sql": None, "columns": [], "rows": [], "source": "router",
        }

    '''
    When the questions are not clear, the agent asks a follow up to have
    a clear context, with different options so the users can get the answers
    that they exactly want.
    '''
    clarify = _clarify(question)
    if clarify is not None:
        return clarify

    sql = _demo_sql(question)
    source = "built-in demo query"
    if sql is None:
        llm_result = _llm_sql(question)
        if llm_result is None:
            return {
                "route": "sql",
                "answer": "No LLM provider answered, and this is not one of "
                          "the built-in demo questions. Try a demo question, "
                          "or check the API keys in .env.",
                "sql": None, "columns": [], "rows": [], "source": "none",
            }
        source, sql = llm_result

    try:
        columns, rows = run_read_only(DB_PATH, sql)
        if (not rows or all(v is None for row in rows for v in row)) \
                and source != "built-in demo query":
            retry = _llm_sql(
                question,
                correction=(
                    f"\nYour previous SQL returned no rows: {sql}\n"
                    "A filter value or year is probably wrong. "
                    "Check the dates against the hints and try again."
                ),
            )
            if retry is not None:
                retry_source, retry_sql = retry
                retry_columns, retry_rows = run_read_only(DB_PATH, retry_sql)
                if retry_rows and not all(
                        v is None for row in retry_rows for v in row):
                    source, sql = retry_source, retry_sql
                    columns, rows = retry_columns, retry_rows
    except UnsafeQuery as error:
        return {
            "route": "sql",
            "answer": f"That query was blocked by the safety rules: {error}",
            "sql": sql, "columns": [], "rows": [], "source": source,
        }
    except Exception as error:  # shows when the model gives bad SQL
        return {
            "route": "sql",
            "answer": f"The query failed to run: {error}",
            "sql": sql, "columns": [], "rows": [], "source": source,
        }

    if not rows or all(value is None for row in rows for value in row):
        answer = ("The query ran but matched no data. Check the SQL below, "
                  "a filter value may not exist in this database.")
    else:
        answer = (f"Found {len(rows)} row(s). The SQL is shown below so "
                  "you can check exactly what ran.")
    return {
        "route": "sql",
        "answer": answer,
        "sql": sql, "columns": columns, "rows": rows, "source": source,
    }


def report_csv(name: str) -> str:
    build_database()
    if name not in REPORTS:
        raise KeyError(f"Unknown report: {name}")
    columns, rows = run_read_only(DB_PATH, REPORTS[name], max_rows=1000)
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(columns)
    writer.writerows(rows)
    return buffer.getvalue()
