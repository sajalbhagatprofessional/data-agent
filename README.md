I used AI to format this readme and documentation files to improve the readability, but the idea architecture and code of this project are my own work.

# Theme Park Reporting Agent

A local, read-only reporting agent for a fictional theme park. You ask about ticket sales, entry-slot capacity, members, group bookings, or refunds in plain English. The app gives you a table and the exact SQL that produced it.

I only use the Python standard library here. You don't need to install packages, build the frontend, or set up a database server. Seven built-in questions work offline because their SQL is hand-written. Free-form questions are optional: an LLM drafts the SQL, but plain deterministic code decides whether that SQL is allowed to run.

> **Status:** my personal learning project, with synthetic data. I'm Sajal Bhagat. It runs on `127.0.0.1` for local use and demos. It is not a public or production service.

## What it does

- Answers seven built-in reporting questions with no internet access and no API key.
- Takes free-form questions when you configure a Gemini, Groq, or OpenRouter key.
- Tries LLM providers in order, so one dead free tier does not stop the app.
- Asks a follow-up for two known ambiguous cases instead of quietly guessing: revenue with no period, and "second quarter of the past year".
- Refuses requests to delete or change data before any LLM sees them.
- Sends every query through deterministic SQL validation and a read-only SQLite connection.
- Shows the answer source and the SQL that ran, even when a query is blocked or fails.
- Downloads three CSV reports with fixed shapes. It never generates report code and runs it.
- Builds its own synthetic SQLite database around the current date.

## Quick start

### Requirements

- Python 3.10 or newer
- A web browser
- Optional: a Gemini, Groq, or OpenRouter API key for free-form questions

### Run it

```bash
git clone https://github.com/sajalbhagatprofessional/theme-park-reporting-agent.git
cd theme-park-reporting-agent
```

On Windows, double-click `start.bat`, or run:

```bat
start.bat
```

On macOS or Linux:

```bash
./start.sh
```

You can start the server directly too:

```bash
python main.py          # Windows, depending on your Python setup
python3 main.py         # macOS or Linux
```

The app opens at <http://127.0.0.1:8765>. The first start creates `ticketing.db`. Later starts reuse it until it goes stale. Press `Ctrl+C` in the terminal to stop the server.

If you don't want a browser tab to open on its own, add `--no-browser`:

```bash
python3 main.py --no-browser
```

## Two modes

| Mode | API key needed? | What works |
| --- | --- | --- |
| Offline demo mode | No | The seven question buttons and all CSV reports |
| Free-form mode | Yes | Everything above, plus questions typed in your own words |

The banner at the top of the page tells you which mode is on. "Ready" means a key is present. It does not mean the key works or that the provider still has quota.

To turn on free-form questions, copy `.env.example` to `.env` and add at least one key:

```dotenv
GEMINI_API_KEY=your-key-here
GROQ_API_KEY=your-key-here
OPENROUTER_API_KEY=your-key-here
```

The client tries Gemini first, then Groq, then OpenRouter. Restart the server after you change keys. Never commit `.env`; it is already listed in `.gitignore`.

The [Development guide](docs/DEVELOPMENT.md#configuration) covers model overrides and which setting wins.

## Questions to try

Built-in questions:

- Revenue by ticket type
- Which time slots are closest to sold out?
- No-show rate for members vs guests
- Peak entry hour
- Upcoming group bookings
- Refund reasons
- Online vs box office channel revenue

Free-form examples, when an API key is configured:

- `Total revenue in the last 30 days`
- `Which ticket type sold the most tickets last month?`
- `Show weekend revenue by ticket type`
- `Give me the top 5 customers with maximum refund in second quarter of the past year`

The last example should ask which second quarter you mean before it runs. `Total revenue` by itself should ask whether you mean the last 30 days or all time.

A good question names the metric, the grouping, and the time period. The [User guide](docs/USER_GUIDE.md) has more examples, and it shows how to read a result.

## How it works

```mermaid
flowchart TD
    A[Question in browser] --> B{Export wording?}
    B -- Yes --> C[Point to fixed CSV reports]
    B -- No --> D{Write request?}
    D -- Yes --> E[Refuse: agent is read-only]
    D -- No --> F{Known ambiguity?}
    F -- Yes --> G[Ask follow-up with options]
    F -- No --> H{Built-in question?}
    H -- Yes --> I[Hand-written SQL]
    H -- No --> J[LLM drafts SQL]
    I --> K[Deterministic safety checks]
    J --> K
    K --> L[Read-only SQLite query]
    L --> M[Table + source + SQL shown]
```

The router is keyword-based, the reports are fixed, and the LLM gets one narrow job: draft a `SELECT` query. I kept the scope small so I can explain and test every path, and so the model never gets more reach than it needs.

For the full request lifecycle, design decisions, and trade-offs, read [Architecture](docs/ARCHITECTURE.md).

## Safety model

All safety controls are plain code and database settings:

1. Write requests are refused before an LLM is called.
2. Only one SQL statement is accepted.
3. The statement must start with `SELECT` or `WITH`.
4. Write and administration keywords such as `DELETE`, `UPDATE`, `DROP`, `ATTACH`, and `PRAGMA` are blocked.
5. SQLite opens the database with `mode=ro`, so the connection cannot write to the file.
6. A SQLite authorizer allows reads and functions, and denies other actions.
7. Queries have a three-second progress limit and a returned-row cap.
8. CSV reports use fixed SQL shapes. No generated Python or pandas code is executed.

These controls stop writes to the database. They don't prove that a model-written query asks the right business question. That's why the SQL is always on screen. Read [Architecture: safety and trust boundaries](docs/ARCHITECTURE.md#safety-and-trust-boundaries) before you point this at real data.

## CSV reports

| Report | Contents | Important definition |
| --- | --- | --- |
| Daily summary | Orders, tickets, and revenue by visit date | Confirmed orders only; future visit dates are excluded |
| Capacity by slot | The 1,000 fullest entry slots | Confirmed admission tickets only; Fast Pass add-ons do not consume entry capacity |
| Revenue by channel | Orders and paid revenue for online, box office, and partner channels | Confirmed orders with `payments.status = 'paid'` |

The capacity report stops at 1,000 rows on purpose. The synthetic database has 2,150 slots, so treat it as a "fullest slots" report, not a full export.

The metric definitions and how they differ are in [Data model](docs/DATA_MODEL.md#metric-definitions).

## Synthetic data

Riverbend Adventure Park is fictional. `seed_data.py` creates:

- 5 ticket types
- 600 synthetic guests
- 2,150 entry slots across 430 days: 400 days before the build date, the build date, and the following 29 days
- Roughly 90,000 orders, with the exact count depending on the weekday pattern around the build date
- Admissions, payments, refunds, and 60 group bookings

Money is stored as integer cents. The random seed is fixed, but the calendar hangs off the build date. Rebuild on another day and you get a different date window, and sometimes slightly different counts.

[Data model](docs/DATA_MODEL.md) has the schema, relationships, generation rules, and known data caveats.

## Documentation

| Document | Use it for |
| --- | --- |
| [User guide](docs/USER_GUIDE.md) | Running the app, asking good questions, reading results, downloading reports, troubleshooting |
| [Architecture](docs/ARCHITECTURE.md) | Request flow, component responsibilities, safety model, decisions, limitations |
| [Data model](docs/DATA_MODEL.md) | Tables, relationships, values, metric definitions, synthetic-data rules |
| [API reference](docs/API.md) | Local HTTP endpoints, request and response shapes, status codes |
| [Development guide](docs/DEVELOPMENT.md) | Configuration, tests, extending questions/reports/providers, contribution checklist |
| [Demo guide](docs/DEMO_GUIDE.md) | A five-minute walkthrough and likely questions |

## Project structure

```text
.
├── agent.py              # Routing, clarification, built-in SQL, reports
├── llm_client.py         # Provider fallback and .env loading
├── main.py               # Local HTTP server and API endpoints
├── safety.py             # SQL validation and read-only execution
├── seed_data.py          # Synthetic database schema and generator
├── start.bat             # Windows one-click start
├── start.sh              # macOS/Linux one-click start
├── static/
│   ├── index.html        # Page structure and question buttons
│   ├── app.js            # Browser requests and result rendering
│   └── style.css         # Page styling
├── tests/
│   └── test_agent.py     # Router, safety, built-in question, CSV tests
└── docs/                 # User, architecture, data, API, and developer docs
```

`ticketing.db` and `.env` are local runtime files and are not committed.

## Tests

Run the test script. It has no dependencies:

```bash
python tests/test_agent.py
```

On macOS or Linux, use `python3` if `python` isn't there. If you already have pytest installed, this works too:

```bash
python -m pytest tests -q
```

The automated tests are small on purpose. They cover routing, blocked writes, one allowed `SELECT`, one built-in question, and one CSV report. The [Development guide](docs/DEVELOPMENT.md#manual-verification-checklist) has the fuller manual checklist for browser, provider, clarification, refusal, and report behavior.

## Known limitations

- The server has no authentication, so it must stay on localhost. Do not expose it to a network or the public internet.
- Keyword routing is predictable, but narrow. Odd phrasing can miss a built-in question or trigger the wrong one.
- The clarification rules cover two known ambiguities. They don't cover every ambiguous business question.
- An LLM can write valid, read-only SQL that answers the wrong question. Check the SQL and filters that are shown.
- Provider availability, model behavior, and free-tier limits can change on the provider side.
- The synthetic schema is small. Real ticketing data would need stronger metric definitions, access control, audit logging, and database-specific performance work.
- There are no charts, no saved-question history, no user accounts, and no production deployment setup.

## Origin and design choices

This started as a tutorial-based rideshare data-agent exercise. I rebuilt the idea around theme park ticketing and changed the parts I did not trust:

- Generated pandas code executed with `exec()` became fixed CSV report shapes.
- A model judging SQL safety became deterministic validation plus a read-only database connection.
- A demo that depended on an LLM became seven offline questions, and I added free-form questions on top.
- Silent guessing on ambiguous dates became explicit follow-up options for the cases testing found.

I want to give the model a narrow job, limit what its output can do, and keep the result inspectable.

## Roadmap ideas

These are possible next steps, not commitments:

1. Add an evaluation set of natural-language questions with expected SQL semantics and result checks.
2. Add charts for capacity and revenue trends.
3. Add local question/SQL audit logging with an explicit retention choice.
4. Replace keyword routing with structured classification while keeping deterministic fallbacks.
5. Add a database adapter layer for PostgreSQL or SQL Server.
6. Add authentication, authorization, and deployment hardening before any non-local use.

## License

No license has been added yet. Until one is chosen, the code is publicly visible but not licensed for reuse.
