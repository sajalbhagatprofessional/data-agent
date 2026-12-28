# Demo guide

A five-minute walkthrough for showing the Theme Park Reporting Agent. It works even when no LLM provider is available.

## Before the demo

1. Start the app once with `start.bat` or `./start.sh`.
2. Confirm the page opens at <http://127.0.0.1:8765>.
3. Check the mode banner:
   - Offline demo mode is fine for the core walkthrough.
   - You only need free-form mode for typed questions.
4. Click each built-in question once to confirm the local database is ready.
5. Download one CSV report to confirm browser downloads work.
6. Keep the terminal visible or nearby, so you can stop and restart the server if needed.

Do not show `.env` or provider key values during the demo.

## Five-minute flow

### 1. Frame the problem (30 seconds)

Say:

> This is a reporting agent for a fictional theme park. A manager can ask questions about ticket sales, capacity, groups, and refunds in plain English instead of writing SQL or waiting for a custom report. The important part is that the SQL is always shown, so the number can be checked.

Point out the mode banner. Built-in questions work offline. Free-form questions are an extra that needs a provider key.

### 2. Revenue by ticket type (45 seconds)

Click **Revenue by ticket type**.

Point out:

- Tickets sold and revenue by Adult, Child, Senior, Member, and Fast Pass Add-on
- Member revenue is zero, because member tickets cost $0 in the synthetic data
- Source is `built-in demo query`
- **SQL that ran** shows confirmed orders and cents converted to dollars

Say:

> The query, filters, and source stay attached to every number.

### 3. Capacity (45 seconds)

Click **Fullest time slots**.

Point out:

- Entry date, start time, capacity, tickets sold, and percent full
- Weekend slots have larger capacity
- Fast Pass add-ons do not consume entry capacity

Say:

> Capacity is the operational question: which entry windows are closest to selling out, and where might staffing or guest communication need attention?

### 4. Group bookings (45 seconds)

Click **Group bookings**.

Point out:

- Upcoming school, corporate, and community groups
- Headcount and paid/unpaid status
- Group bookings are separate from individual ticket orders

Say:

> Group sales need a different view from individual orders: who is arriving, how many people, and whether they have paid.

### 5. When the date is unclear (60 seconds)

Type:

```text
total revenue
```

The app should ask whether you mean the last 30 days or all time. Select one option if free-form mode is ready. In offline mode, stop after showing the follow-up options. Explain that the refined question would go to the provider.

Then, if time allows, type:

```text
give top 5 customers with maximum refund in second quarter of the past year
```

The app should ask which second quarter you mean.

Say:

> On ambiguous dates, reporting tools often guess and give a confident wrong number. For the cases I found in testing, this agent asks first.

### 6. Fixed CSV report (45 seconds)

Download **Daily summary**.

Point out:

- One row per visit date
- Confirmed orders, tickets, and revenue
- The report shape is fixed in code

Say:

> My starting point generated report code and executed it. I removed that. A reporting agent should not run generated code just to produce a CSV. Fixed report shapes are less flexible, and I trust them more.

### 7. Read-only safety close (45 seconds)

Type:

```text
delete all orders
```

The app should refuse and show that no SQL ran.

Say:

> The agent is read-only by design. Write requests are refused before an LLM call, model SQL must pass deterministic validation, and SQLite opens the database read-only. Deleting business data belongs in a separate admin workflow with authorization and an audit log.

## Optional free-form question

If the banner shows a provider is ready and internet access is stable, ask:

```text
total revenue in the last 30 days
```

Check the SQL for:

- A recent date bound
- Confirmed orders
- Cents converted to dollars
- Provider name as the source

If the provider fails, don't debug keys live. Go back to a built-in question and explain the fallback design: core reporting does not depend on provider quota or Wi-Fi.

## Likely questions

### Is this really an agent?

It's a small reporting workflow: routing, clarification, fixed reports, and optional LLM SQL generation. I kept the scope narrow so I can explain and test every decision path.

### Why not let the LLM answer directly?

The database should calculate the number. The LLM drafts SQL, deterministic code validates it, SQLite runs it read-only, and the UI shows the query. That keeps the model away from arithmetic and data changes.

### Why keyword routing?

It's predictable, free, and easy to explain. The trade-off is narrower language coverage. A structured model router is a possible next step, but it would add another provider dependency and another failure mode.

### Why SQLite?

It runs anywhere with the Python standard library and one generated file. A production version would need a real database design, permissions, indexes, migrations, and dialect-specific SQL. I picked SQLite because this is a local project.

### What if the model writes bad SQL?

Unsafe SQL is blocked. Invalid SQL shows the database error. Valid SQL can still have the wrong business meaning. That's why the SQL and source are displayed, and why an evaluation set is the next quality step.

### Where did the data come from?

I made it up. `seed_data.py` generates a fictional park with a fixed random seed and a calendar anchored to the build date. Weekends are busier, members usually book member tickets, about 4% of orders cancel, and about 8% of past confirmed orders are no-shows.

### Why are there three LLM providers?

Free tiers run out and model availability changes. Gemini, Groq, and OpenRouter are tried in order. If all of them fail, built-in questions and reports still work.

### What would you build next?

An evaluation set first: representative questions with expected filters and result checks. Then charts, audit logging, and a metric layer. Shared or network use would need authentication and deployment hardening first.

## Demo failure plan

| Problem | Response |
| --- | --- |
| Browser does not open | Visit `http://127.0.0.1:8765` manually |
| Port already in use | Stop the earlier server with `Ctrl+C`, then restart |
| Offline banner | Use built-in questions and reports; explain the design choice |
| Provider question fails | Show the honest failure, then return to a built-in question |
| Empty result | Open the SQL and inspect the filter; do not invent an explanation |
| Stale group bookings | Restart after deleting `ticketing.db` to rebuild synthetic data |
| CSV does not download | Check browser download settings and use the report link again |

## What not to claim

- Do not claim the synthetic data represents a real park.
- Do not claim model-written SQL is always correct.
- Do not claim the app is production-ready or safe to expose on a network.
- Do not claim the capacity CSV contains every slot; it contains the 1,000 fullest.
- Do not claim "ready" status proves a key is valid or quota remains.
