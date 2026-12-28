# Data model

Riverbend Adventure Park is a fictional theme park. I generate all the guests, orders, payments, refunds, and group bookings as synthetic data with `seed_data.py`, into a local SQLite database named `ticketing.db`.

This doc covers the schema, allowed values, date and money conventions, metric definitions, and generation rules. If the code and this doc disagree, the code is the current behavior. Update the doc in the same change.

## Entity relationships

```mermaid
erDiagram
    GUESTS ||--o{ ORDERS : places
    TIME_SLOTS ||--o{ ORDERS : "is booked by"
    ORDERS ||--|{ ORDER_ITEMS : contains
    TICKET_TYPES ||--o{ ORDER_ITEMS : "is sold as"
    ORDERS ||--o| ADMISSIONS : "may produce"
    ORDERS ||--|| PAYMENTS : "is paid by"
    ORDERS ||--o| REFUNDS : "may produce"
    GROUP_BOOKINGS {
        int group_id PK
        string group_name
        string group_type
        string visit_date
        int headcount
        int amount_cents
        int paid
    }
```

I kept `group_bookings` separate from individual orders on purpose. Ticket-type, channel, and daily-summary revenue leave group revenue out unless a query adds it explicitly.

## Tables

### `ticket_types`

Ticket products and their list prices.

| Column | Type | Meaning |
| --- | --- | --- |
| `ticket_type_id` | `INTEGER` | Primary key |
| `name` | `TEXT` | Display name |
| `price_cents` | `INTEGER` | List price in cents |

Seed values:

| ID | Name | Price |
| ---: | --- | ---: |
| 1 | Adult | $65.00 |
| 2 | Child | $45.00 |
| 3 | Senior | $55.00 |
| 4 | Member | $0.00 |
| 5 | Fast Pass Add-on | $30.00 |

A Fast Pass Add-on isn't an admission ticket, so it must not use up entry-slot capacity.

### `time_slots`

Timed-entry inventory.

| Column | Type | Meaning |
| --- | --- | --- |
| `slot_id` | `INTEGER` | Primary key |
| `slot_date` | `TEXT` | Visit date in `YYYY-MM-DD` format |
| `start_time` | `TEXT` | Entry time in `HH:MM` format |
| `capacity` | `INTEGER` | Admission capacity for the slot |

Each day has five slots: `09:00`, `11:00`, `13:00`, `15:00`, and `17:00`. Capacity is 250 on weekdays and 400 on weekends.

### `guests`

Synthetic guest records.

| Column | Type | Meaning |
| --- | --- | --- |
| `guest_id` | `INTEGER` | Primary key and stable guest identity |
| `full_name` | `TEXT` | Generated display name; names repeat |
| `email` | `TEXT` | Synthetic `guest{id}@example.com` address |
| `is_member` | `INTEGER` | `1` for member, `0` otherwise |

There are 600 guests. Different guests can share the same generated name, so group by `guest_id`, not `full_name`, when you total per guest.

### `orders`

One purchase for one guest and one entry slot.

| Column | Type | Meaning |
| --- | --- | --- |
| `order_id` | `INTEGER` | Primary key |
| `guest_id` | `INTEGER` | References `guests.guest_id` |
| `slot_id` | `INTEGER` | References `time_slots.slot_id` |
| `channel` | `TEXT` | Sales channel |
| `status` | `TEXT` | Order status |
| `ordered_at` | `TEXT` | Purchase timestamp in `YYYY-MM-DD HH:MM:SS` format |

Allowed values:

- `channel`: `online`, `box_office`, `partner`
- `status`: `confirmed`, `cancelled`

`ordered_at` is when the guest bought. `time_slots.slot_date` is the visit date. A revenue question has to say which date it means.

### `order_items`

Ticket lines within an order.

| Column | Type | Meaning |
| --- | --- | --- |
| `order_item_id` | `INTEGER` | Primary key |
| `order_id` | `INTEGER` | References `orders.order_id` |
| `ticket_type_id` | `INTEGER` | References `ticket_types.ticket_type_id` |
| `quantity` | `INTEGER` | Number of tickets or add-ons |
| `unit_price_cents` | `INTEGER` | Price charged per unit, in cents |

An order can hold admission tickets and a Fast Pass Add-on line. For historical order revenue, use `unit_price_cents`, not the current `ticket_types.price_cents`.

### `admissions`

Check-in outcome for a past confirmed order.

| Column | Type | Meaning |
| --- | --- | --- |
| `admission_id` | `INTEGER` | Primary key |
| `order_id` | `INTEGER` | References `orders.order_id` |
| `checked_in_at` | `TEXT` or `NULL` | Check-in timestamp; `NULL` for a no-show |
| `status` | `TEXT` | `checked_in` or `no_show` |

There's at most one admission row per order, not one per ticket. So no-show and peak-entry metrics count orders. They don't count individual guests.

### `payments`

One payment record per order.

| Column | Type | Meaning |
| --- | --- | --- |
| `payment_id` | `INTEGER` | Primary key |
| `order_id` | `INTEGER` | References `orders.order_id` |
| `method` | `TEXT` | `card` or `cash` |
| `amount_cents` | `INTEGER` | Order total in cents |
| `status` | `TEXT` | `paid` or `refunded` |

There's no `completed` payment status. Confirmed orders have `paid` payments, and cancelled orders have `refunded` payments.

### `refunds`

Full refund record for a cancelled order.

| Column | Type | Meaning |
| --- | --- | --- |
| `refund_id` | `INTEGER` | Primary key |
| `order_id` | `INTEGER` | References `orders.order_id` |
| `amount_cents` | `INTEGER` | Refunded amount in cents |
| `reason` | `TEXT` | Refund reason |

Allowed reasons:

- `guest cancelled`
- `weather`
- `duplicate order`

To find the guest for a refund, join `refunds.order_id` to `orders.order_id`, then `orders.guest_id` to `guests.guest_id`.

### `group_bookings`

School, corporate, and community group visits.

| Column | Type | Meaning |
| --- | --- | --- |
| `group_id` | `INTEGER` | Primary key |
| `group_name` | `TEXT` | Generated group name; names repeat |
| `group_type` | `TEXT` | `school`, `corporate`, or `community` |
| `visit_date` | `TEXT` | Visit date in `YYYY-MM-DD` format |
| `headcount` | `INTEGER` | Expected guests |
| `amount_cents` | `INTEGER` | Booking amount in cents |
| `paid` | `INTEGER` | `1` if paid, `0` if unpaid |

There are 60 group bookings. Each amount is the headcount multiplied by $40. Group bookings don't create individual orders, payments, admissions, or order items.

## Money and date conventions

### Money

- Store money as integer cents.
- Convert to dollars with `/ 100.0`, not `/ 100`, so SQLite performs decimal division.
- Round displayed dollar values to two decimal places where appropriate.
- Member tickets cost $0, so a high member ticket count doesn't mean member revenue.

### Dates and times

- Dates use ISO `YYYY-MM-DD` text, which sorts correctly as text.
- Timestamps use `YYYY-MM-DD HH:MM:SS` text.
- `ordered_at` is the purchase time.
- `slot_date` is the visit date.
- `checked_in_at` is the admission time for checked-in orders.
- Use `date('now', 'localtime')` for the local calendar date. Plain `date('now')` is UTC and can be one day ahead during a local evening.
- For a whole-day range, prefer a half-open interval such as `>= '2026-04-01' AND < '2026-07-01'`. A condition such as `<= '2026-06-30'` excludes timestamps later on June 30.

Generated `ordered_at` values use `10:00:00` on the order date. The seed avoids future order dates, but a database rebuilt before 10:00 local time can still contain orders timestamped later that morning. In this synthetic dataset, date-level questions are more reliable than hour-level purchase questions.

## Metric definitions

Each built-in question can use a different source table. These definitions are part of how my code behaves, so don't change them casually.

### Revenue by ticket type

Source: `order_items` joined to `ticket_types` and `orders`.

- Confirmed orders only
- Revenue: `SUM(quantity * unit_price_cents) / 100.0`
- Includes Fast Pass Add-on revenue
- Member revenue is $0 because the member ticket price is $0
- All dates in the database

### Capacity and percent full

Source: `time_slots`, `orders`, and `order_items`.

- Confirmed orders only
- Admission tickets only; `ticket_type_id = 5` Fast Pass Add-ons are excluded
- Percent full: `100.0 * admission tickets sold / slot capacity`
- Built-in question returns the ten fullest slots across past and future dates
- CSV report returns the 1,000 fullest slots, not all 2,150 slots

Capacity counts tickets sold for the slot. It doesn't count checked-in admissions.

### No-show rate

Source: `admissions`, `orders`, and `guests`.

- Past confirmed orders with admission records
- Grouped by member versus guest
- Rate: no-show admission rows divided by all admission rows in the group
- Order-level, not ticket-level or guest-level

### Peak entry hour

Source: `admissions`, `orders`, and `time_slots`.

- Checked-in admission rows only
- Grouped by scheduled `start_time`
- Order-level count, not number of individual guests checked in

### Upcoming group bookings

Source: `group_bookings`.

- Visit date on or after the current UTC date in the built-in SQL
- Ordered by visit date
- Returns 15 rows
- Shows paid or unpaid status

### Refund reasons

Source: `refunds`.

- All refund rows
- Count and refunded dollars grouped by reason
- In the generated data, refunds correspond to cancelled orders and refund the full order amount

### Revenue by channel

Source: `orders` joined to `payments`.

- Confirmed orders only
- Paid payments only
- Revenue: `SUM(payments.amount_cents) / 100.0`
- Grouped by `online`, `box_office`, and `partner`

### Daily summary report

Source: `time_slots`, `orders`, and `order_items`.

- Grouped by visit date, not purchase date
- Confirmed orders only
- Future visit dates excluded using the local date
- Tickets include every order-item quantity, including Fast Pass Add-ons
- Revenue uses order-item quantity multiplied by unit price

That's why the daily ticket count and the capacity ticket count differ. The daily summary includes add-ons, and capacity leaves them out.

### Free-form revenue

I don't enforce one revenue definition for free-form questions. The LLM gets told to count confirmed orders only. It can still calculate revenue from `order_items` or `payments`, and it can pick purchase date or visit date when your question doesn't say which. Check the SQL before you compare a free-form result with a built-in one.

## Synthetic generation rules

`seed_data.py` uses `random.Random(42)` and builds data around the current local date:

- Slot window: 400 days before build date through 29 days after build date
- Slots: 430 days × 5 entry times = 2,150
- Capacity: 250 on weekdays, 400 on weekends
- Target fill: 25–75% of capacity on weekdays, 70–100% on weekends
- Guests: 600, with about 20% marked as members
- Order size: 1–8 admission tickets before any Fast Pass add-on quantity is calculated
- Channels: online is weighted more heavily than box office or partner
- Cancellation rate: about 4%
- Member behavior: members usually receive Member tickets
- Fast Pass: about 18% of orders add Fast Passes
- Payments: mostly card, sometimes cash; one payment per order
- Refunds: cancelled orders receive a full refund
- Admissions: past confirmed orders receive one admission row; about 8% are no-shows
- Group bookings: 60 bookings with visit dates from 30 days before through 29 days after build date

Order dates normally fall zero to 30 days before the visit slot. For future slots, the generator spreads order dates across the previous 30 days. It doesn't put every advance order on the build date.

A fixed random seed doesn't make every rebuild identical. The calendar anchor moves, weekday and weekend patterns shift, and exact order counts can change. Rebuilding on the same date with the same code should give the same sequence.

## Database lifecycle

- `ticketing.db` is created beside `seed_data.py`.
- The app reuses an existing database while its latest slot date is at least seven days in the future.
- The app rebuilds missing, unreadable, or stale databases.
- `python seed_data.py` forces a rebuild.
- It's safe to delete `ticketing.db` while the server is stopped. It only holds generated data.
- The file is ignored by Git and should not be committed.

## Known data caveats

- Guest names and group names repeat; use IDs for identity.
- Admission data is one row per order, not per guest or ticket.
- Group bookings are disconnected from orders and payments.
- Refunds are always full-order refunds for cancelled orders; partial refunds are not modeled.
- There are no taxes, discounts, fees, memberships table, price history, or multi-park dimensions.
- Foreign keys are declared in the schema, but SQLite foreign-key enforcement is not enabled by the generator.
- There are no secondary indexes. The dataset is small enough for local reporting, but this is not a production schema.
- I kept the synthetic patterns simple on purpose. Don't use this data to make real business claims.
