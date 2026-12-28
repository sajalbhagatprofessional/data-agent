# User guide

This guide shows you how to run the Theme Park Reporting Agent and how to read what it gives back. For implementation details, see [Architecture](ARCHITECTURE.md). For table and metric definitions, see [Data model](DATA_MODEL.md).

## Start and stop

All you need is Python 3.10 or newer and a browser. There's nothing to install.

- Windows: double-click `start.bat`.
- macOS or Linux: run `./start.sh`.
- Or start it directly: `python main.py` or `python3 main.py`.

The app opens in your browser at <http://127.0.0.1:8765>. Leave the terminal window open while you use it, and press `Ctrl+C` there when you're done.

The first start creates `ticketing.db`, a synthetic database for Riverbend Adventure Park. Every later start reuses that file. If the file has fewer than seven future days of entry slots left, the app rebuilds it around the current date. You don't need to do anything for that.

## Understand the mode banner

The banner near the top of the page tells you which mode you're in. It comes in two forms:

- **Offline demo mode:** no API key was found. The seven question buttons and CSV reports still work. If you type a free-form question, the app will say that no provider answered.
- **Free-form questions ready:** at least one API key is present. The banner lists the configured providers.

"Ready" only means that a key exists in the environment or in `.env`. It doesn't check that the key works, that the model name is right, that the provider is up, or that you have quota left. A typed question can still fail if every configured provider rejects it or times out.

## Use the built-in questions

The seven buttons run hand-written SQL and never call an LLM:

| Button | What it answers |
| --- | --- |
| Revenue by ticket type | Tickets sold and revenue for Adult, Child, Senior, Member, and Fast Pass Add-on tickets |
| Fullest time slots | The ten entry slots with the highest confirmed admission-ticket fill percentage |
| No-show rate | Member and guest no-show percentages for past confirmed orders with admission records |
| Peak entry hour | Checked-in admissions grouped by scheduled entry time |
| Group bookings | The next 15 upcoming group bookings, including headcount and payment status |
| Refund reasons | Refund count and refunded dollars by reason |
| Sales channels | Confirmed orders and paid revenue by online, box office, and partner channel |

These are the safest questions to demo when you don't have internet.

## Ask a free-form question

Type a question in the text box and select **Ask**. A good reporting question usually names:

1. **Metric:** revenue, tickets sold, orders, refunds, no-shows, capacity
2. **Grouping:** by ticket type, channel, date, guest type, entry hour
3. **Period:** last 30 days, last month, April to June 2026, weekends in May
4. **Filter:** confirmed orders, paid payments, members only, online channel
5. **Limit or ranking:** top 5, highest, lowest, closest to sold out

Examples:

```text
Total revenue in the last 30 days
Which ticket type sold the most tickets last month?
Show weekend revenue by ticket type for the last 90 days
How many confirmed orders came from the partner channel this month?
Which five guests received the largest refunds between 2026-04-01 and 2026-06-30?
What was the no-show rate by entry hour last month?
```

Exact dates are better than relative ones when the period matters. "Last month" could mean the previous calendar month or the last 30 days. The app only clarifies some ambiguous cases, so check the SQL.

## Answer a follow-up question

When the app isn't sure what you meant, it asks a follow-up instead of guessing. That happens in two cases right now:

- `Total revenue` with no period or grouping asks: **Last 30 days** or **All time in the database**?
- A question containing both a quarter and "past year" or "last year" asks which second quarter you mean.

Select an option and the app submits the refined question. The follow-up rules are deterministic and narrow. Ambiguous wording outside those two cases can still reach the LLM, so check the SQL in the result.

## Read the result

Every result shows some or all of these:

- **Answer:** a short status message. It may tell you how many rows were found, refuse a request, or explain that no data matched.
- **Source:** where the SQL came from, such as `built-in demo query`, `Gemini`, `Groq`, `OpenRouter`, or `router`.
- **Table:** the returned columns and rows. Empty cells are SQL `NULL` values.
- **SQL that ran:** the exact query sent to SQLite. It shows `(no SQL ran)` for a refusal, a clarification, or an export instruction.

The answer text is not a summary of the business result. It mostly reports execution status. The table and the SQL are the things to inspect.

Before you trust a free-form answer, check:

- Does the date filter match the period you asked for?
- Does revenue count only confirmed orders, and paid payments where it should?
- Is money divided by `100.0` to turn cents into dollars?
- Does a capacity question leave out the Fast Pass Add-on?
- Is the grouping what you intended?
- Is there a `LIMIT` that could hide rows?

## Download CSV reports

Use the three report links at the bottom of the page:

| Report | File | Contents |
| --- | --- | --- |
| Daily summary | `daily_summary.csv` | One row per visit date up to today: confirmed orders, tickets, revenue |
| Capacity by slot | `capacity_by_slot.csv` | The 1,000 fullest slots: date, start time, capacity, tickets sold, percent full |
| Revenue by channel | `revenue_by_channel.csv` | Confirmed orders and paid revenue by sales channel |

Typing "export revenue as CSV" doesn't generate a custom file. The router sends you back to these fixed reports. That's on purpose: the report shapes are reviewed code, not generated code.

## What the agent will not do

The agent is read-only. It refuses questions like these:

```text
Delete all orders
Update every guest to member
Insert a new ticket type
Drop the refunds table
```

Real deletion or correction of business data belongs in a separate admin workflow, with authorization, backups, typed confirmation, an audit log, and soft delete where that fits.

The agent also can't:

- Change prices, capacity, bookings, or guest records
- Send email or messages
- Browse the web
- Explain a result beyond showing its source, table, and SQL
- Guarantee that model-written SQL means what you asked

## Troubleshooting

### The page does not open

Look at the terminal for the local address. It should print:

```text
Riverbend Adventure Park reporting agent: http://127.0.0.1:8765
```

If the browser didn't open by itself, go to that address manually. You can also start the server without a browser:

```bash
python3 main.py --no-browser
```

### Python is not found

Install Python 3.10 or newer and reopen the terminal. On Windows, `start.bat` tries the `py` launcher first and then `python`. On macOS or Linux, check that `python3 --version` works.

### Port 8765 is already in use

Another copy of the app may be running already. Press `Ctrl+C` in its terminal to stop it, then start this copy again. The port is fixed in `main.py`, and there's no command-line option to change it.

### The banner says offline demo mode

No provider key was found. Check these four things:

1. The file is named `.env`, not `.env.txt`.
2. It sits beside `main.py`.
3. It contains at least one of `GEMINI_API_KEY`, `GROQ_API_KEY`, or `OPENROUTER_API_KEY`.
4. You restarted the server after editing it.

The built-in questions and reports should still work.

### A free-form question says no provider answered

The key may be invalid, your free-tier quota may be used up, a provider may be down, a model name may be out of date, or there may be no internet connection. The app tries each configured provider in order and then reports the failure. Try a built-in question to confirm that the local app and database still work.

### The query ran but matched no data

The SQL may be filtering on a year, status, channel, or ticket type that doesn't exist in the synthetic data. Open **SQL that ran** and read the filters. For example, payment status is `paid` or `refunded`; there is no `completed` status.

### The query was blocked

The safety layer rejected the model-written SQL. Usual reasons: more than one statement, a statement that doesn't start with `SELECT` or `WITH`, or a blocked keyword. Rephrase the question as a reporting question. Don't try to get around the safety rules.

### Group bookings or dates look stale

Stop the server, delete `ticketing.db`, and start again. The app rebuilds the synthetic database around the current date. Deleting that file only removes generated demo data. It doesn't touch my code or `.env`.

### The capacity CSV does not contain every slot

That's expected. The database has 2,150 slots and the report returns the 1,000 fullest. It's meant to show where the pressure points are, not to export the whole slot table.

## Privacy note

The data I ship is synthetic. Built-in questions and CSV reports stay on your machine. A free-form question and the database schema go to the configured LLM provider so it can draft SQL. Don't paste real guest, payment, or business data into a question unless you've checked that provider's terms and your own data rules.
