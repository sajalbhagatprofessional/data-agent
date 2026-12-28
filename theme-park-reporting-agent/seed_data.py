"""
This script creates fake data for the database using a fixed random seed
so gives same data all the time it runs. Dates are kept relavent to the
current date so the time frame changes with dates. All the data in the
database is made up and randomized.
"""

import random
import sqlite3
from datetime import date, timedelta
from pathlib import Path

DB_PATH = Path(__file__).with_name("ticketing.db")

SCHEMA = """
CREATE TABLE ticket_types (
    ticket_type_id INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    price_cents INTEGER NOT NULL
);
CREATE TABLE time_slots (
    slot_id INTEGER PRIMARY KEY,
    slot_date TEXT NOT NULL,
    start_time TEXT NOT NULL,
    capacity INTEGER NOT NULL
);
CREATE TABLE guests (
    guest_id INTEGER PRIMARY KEY,
    full_name TEXT NOT NULL,
    email TEXT NOT NULL,
    is_member INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE orders (
    order_id INTEGER PRIMARY KEY,
    guest_id INTEGER NOT NULL REFERENCES guests(guest_id),
    slot_id INTEGER NOT NULL REFERENCES time_slots(slot_id),
    channel TEXT NOT NULL,
    status TEXT NOT NULL,
    ordered_at TEXT NOT NULL
);
CREATE TABLE order_items (
    order_item_id INTEGER PRIMARY KEY,
    order_id INTEGER NOT NULL REFERENCES orders(order_id),
    ticket_type_id INTEGER NOT NULL REFERENCES ticket_types(ticket_type_id),
    quantity INTEGER NOT NULL,
    unit_price_cents INTEGER NOT NULL
);
CREATE TABLE admissions (
    admission_id INTEGER PRIMARY KEY,
    order_id INTEGER NOT NULL REFERENCES orders(order_id),
    checked_in_at TEXT,
    status TEXT NOT NULL
);
CREATE TABLE payments (
    payment_id INTEGER PRIMARY KEY,
    order_id INTEGER NOT NULL REFERENCES orders(order_id),
    method TEXT NOT NULL,
    amount_cents INTEGER NOT NULL,
    status TEXT NOT NULL
);
CREATE TABLE refunds (
    refund_id INTEGER PRIMARY KEY,
    order_id INTEGER NOT NULL REFERENCES orders(order_id),
    amount_cents INTEGER NOT NULL,
    reason TEXT NOT NULL
);
CREATE TABLE group_bookings (
    group_id INTEGER PRIMARY KEY,
    group_name TEXT NOT NULL,
    group_type TEXT NOT NULL,
    visit_date TEXT NOT NULL,
    headcount INTEGER NOT NULL,
    amount_cents INTEGER NOT NULL,
    paid INTEGER NOT NULL DEFAULT 0
);
"""


def build_database(path: Path = DB_PATH, force: bool = False) -> Path:
    if path.exists() and not force:
        try:
            conn = sqlite3.connect(path)
            latest = conn.execute("SELECT MAX(slot_date) FROM time_slots").fetchone()[0]
            conn.close()
            if latest and date.fromisoformat(latest) >= date.today() + timedelta(days=7):
                return path
        except sqlite3.Error:
            pass
    if path.exists():
        path.unlink()

    rng = random.Random(42)
    conn = sqlite3.connect(path)
    try:
        conn.executescript(SCHEMA)
        # Prices are stored in cents so the floats and money dont confuse the math
        ticket_types = [(1, "Adult", 6500), (2, "Child", 4500),
                        (3, "Senior", 5500), (4, "Member", 0),
                        (5, "Fast Pass Add-on", 3000)]
        conn.executemany("INSERT INTO ticket_types VALUES (?, ?, ?)", ticket_types)

        first_names = ["Ava", "Liam", "Maya", "Noah", "Priya", "Ethan",
                       "Sofia", "Lucas", "Meera", "Owen", "Nina", "Caleb"]
        last_names = ["Patel", "Smith", "Garcia", "Brown", "Shah", "Miller",
                      "Johnson", "Lee", "Wilson", "Khan"]
        guests = []
        for guest_id in range(1, 601):
            name = f"{rng.choice(first_names)} {rng.choice(last_names)}"
            guests.append((guest_id, name, f"guest{guest_id}@example.com",
                           1 if rng.random() < 0.2 else 0))
        conn.executemany("INSERT INTO guests VALUES (?, ?, ?, ?)", guests)

        '''
        Data is meant to mimic the reality like weekends are made busier
        and keeping the dates stretch over a year allows us to experiment
        with wide range of time frames.
        '''
        start = date.today() - timedelta(days=400)
        slots = []
        slot_id = 0
        for offset in range(430):
            day = start + timedelta(days=offset)
            for start_time in ("09:00", "11:00", "13:00", "15:00", "17:00"):
                slot_id += 1
                capacity = 400 if day.weekday() >= 5 else 250
                slots.append((slot_id, day.isoformat(), start_time, capacity))
        conn.executemany("INSERT INTO time_slots VALUES (?, ?, ?, ?)", slots)

        order_id = item_id = admission_id = payment_id = refund_id = 0
        for sid, slot_date, start_time, capacity in slots:
            day = date.fromisoformat(slot_date)
            fill = rng.uniform(0.7, 1.0) if day.weekday() >= 5 else rng.uniform(0.25, 0.75)
            tickets_left = int(capacity * fill)
            while tickets_left > 0:
                quantity = min(tickets_left, rng.randint(1, 8))
                tickets_left -= quantity
                order_id += 1
                guest = rng.choice(guests)
                status = "cancelled" if rng.random() < 0.04 else "confirmed"
                channel = rng.choice(["online", "online", "online", "box_office", "partner"])
                # No orders from future so limiting the last order to past month
                ordered_day = day - timedelta(days=rng.randint(0, 30))
                if ordered_day > date.today():
                    ordered_day = date.today() - timedelta(days=rng.randint(0, 30))
                conn.execute(
                    "INSERT INTO orders VALUES (?, ?, ?, ?, ?, ?)",
                    (order_id, guest[0], sid, channel, status,
                     f"{ordered_day.isoformat()} 10:00:00"),
                )
                if guest[3] and rng.random() < 0.8:
                    chosen = [ticket_types[3]]
                else:
                    chosen = rng.sample(ticket_types[:3], k=rng.randint(1, 2))
                # Few guests add fast pass with regular admission tickets
                if rng.random() < 0.18:
                    chosen = chosen + [ticket_types[4]]
                total_cents = 0
                remaining = quantity
                for index, ticket in enumerate(chosen):
                    if ticket[0] == 5:
                        qty = max(1, quantity // 2)
                    elif index == len(chosen) - 1 or chosen[index + 1][0] == 5:
                        qty = remaining
                    else:
                        qty = max(1, remaining // 2)
                        remaining -= qty
                    item_id += 1
                    conn.execute(
                        "INSERT INTO order_items VALUES (?, ?, ?, ?, ?)",
                        (item_id, order_id, ticket[0], qty, ticket[2]),
                    )
                    total_cents += qty * ticket[2]
                payment_id += 1
                conn.execute(
                    "INSERT INTO payments VALUES (?, ?, ?, ?, ?)",
                    (payment_id, order_id, rng.choice(["card", "card", "card", "cash"]),
                     total_cents, "refunded" if status == "cancelled" else "paid"),
                )
                if status == "cancelled":
                    refund_id += 1
                    conn.execute(
                        "INSERT INTO refunds VALUES (?, ?, ?, ?)",
                        (refund_id, order_id, total_cents,
                         rng.choice(["guest cancelled", "weather", "duplicate order"])),
                    )
                elif day < date.today():
                    admission_id += 1
                    showed_up = rng.random() > 0.08
                    conn.execute(
                        "INSERT INTO admissions VALUES (?, ?, ?, ?)",
                        (admission_id, order_id,
                         f"{slot_date} {start_time}:00" if showed_up else None,
                         "checked_in" if showed_up else "no_show"),
                    )

        # School and company groups. I keep these in their own table because
        # group sales teams care about who is arriving, when, and whether they
        # have paid yet.
        '''
        I am keeping schools and other groups in their seperate table as they
        have a bit different record and sales has to keep track of their payments
        and who arrived and when.
        '''
        group_names = ["Lincoln High School", "Riverside Middle School",
                       "Acme Corp Outing", "City Youth Club",
                       "Northgate Church Group", "TechWorks Team Day"]
        for group_id in range(1, 61):
            visit = date.today() - timedelta(days=30) + timedelta(days=rng.randint(0, 59))
            headcount = rng.randint(20, 180)
            conn.execute(
                "INSERT INTO group_bookings VALUES (?, ?, ?, ?, ?, ?, ?)",
                (group_id, rng.choice(group_names),
                 rng.choice(["school", "corporate", "community"]),
                 visit.isoformat(), headcount, headcount * 4000,
                 1 if rng.random() < 0.75 else 0),
            )
        conn.commit()
    finally:
        conn.close()
    return path


if __name__ == "__main__":
    print(f"Demo database ready: {build_database(force=True)}")
