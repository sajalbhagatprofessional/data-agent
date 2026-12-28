# Architecture

I built the Theme Park Reporting Agent as a small local web app. The control path is deterministic, with one optional LLM step. The model can draft SQL. It can't decide whether SQL is safe, run code, change data, or pick a report shape.

## System context

```mermaid
flowchart LR
    User[User in browser] -->|HTTP on 127.0.0.1:8765| Server[main.py]
    Server --> Agent[agent.py]
    Agent --> Safety[safety.py]
    Safety -->|read-only| DB[(ticketing.db)]
    Agent -->|fixed SQL| Reports[CSV reports]
    Agent -. optional free-form SQL draft .-> LLM[Gemini / Groq / OpenRouter]
    Seed[seed_data.py] -->|creates or rebuilds| DB
```

There are no third-party Python packages and no frontend build step. The server uses `http.server.ThreadingHTTPServer`. The browser UI is plain HTML, CSS, and JavaScript.

## Components

| Component | Responsibility | Does not do |
| --- | --- | --- |
| `static/index.html` | Page structure, seven question buttons, report links | Business logic |
| `static/app.js` | Sends questions, renders answer/source/table/SQL and follow-up buttons, loads mode status | SQL generation or validation |
| `main.py` | Local HTTP server, static files, JSON API, CSV download responses | Question interpretation |
| `agent.py` | Routing, write refusal, clarification, built-in SQL, LLM prompt, empty-result retry, fixed reports | Provider-specific HTTP details |
| `llm_client.py` | Loads `.env`, tries providers in order, returns provider name and reply text | SQL safety decisions |
| `safety.py` | SQL validation, read-only SQLite connection, authorizer, row/time limits | Business correctness checks |
| `seed_data.py` | Synthetic schema and data generation, stale-database rebuild | Reporting logic |
| `tests/test_agent.py` | Small regression suite for router, safety, built-in SQL, and CSV output | Browser or live-provider testing |

## Request lifecycle

For `POST /api/ask`, `agent.ask()` runs these steps in order:

1. **Get the database ready.** `build_database()` creates `ticketing.db` if it's missing. It rebuilds the file when its latest slot date is less than seven days in the future.
2. **Route export wording.** Questions with `export`, `csv`, `download`, or `report file` get instructions to use the fixed report links.
3. **Refuse write requests.** Questions with terms like `delete`, `update`, `insert`, `drop`, `remove all`, or `truncate` get a read-only refusal before any LLM call.
4. **Clarify known ambiguity.** Revenue with no period, and "second quarter of the past year", return follow-up options instead of SQL.
5. **Try a built-in question.** Keyword matches select hand-written SQL. They skip it when the question contains a time, ranking, customer, or similar modifier that makes the all-time built-in query unsafe to reuse.
6. **Ask an LLM if needed.** The prompt contains the schema, allowed status/channel values, business notes, today's date, computed date hints, and an instruction to return one read-only `SELECT` with a limit.
7. **Validate and execute.** `safety.run_read_only()` validates the SQL and runs it against a read-only SQLite connection.
8. **Retry one empty model result.** If model-written SQL returns no rows or only `NULL` values, the agent asks once for corrected SQL. It uses the retry only if that returns data.
9. **Return evidence.** The response includes the route, answer message, source, SQL, columns, and rows. Clarifications also include options.

The order matters. "export and delete orders as CSV" hits the export route. "delete all orders" gets refused as a write request. Neither path changes data.

## Routing design

### Export route

Export detection is keyword-based. It doesn't parse which report the user wants. The response points to the three fixed report buttons.

Generated reports would be more flexible. Here, the report SQL is reviewed in code, and it can't become arbitrary code execution.

### Built-in question route

`DEMO_QUESTIONS` in `agent.py` pairs keyword tuples with hand-written SQL. The first match wins.

The exact seven chip questions always use their hand-written SQL. Any other question skips built-in SQL when it has a scope-changing modifier, including:

- Time scope: `last`, `next`, `tomorrow`, `weekend`, a named weekday or month, a quarter, or a year
- Granularity or extra grouping: `monthly`, `by channel`, `by entry hour`, or similar wording
- Filters and comparisons: `only`, `for`, `where`, `excluding`, `before`, `after`, or `more than`
- Ranking or a different aggregation: `top`, `highest`, `most`, `average`, or `how many`
- Entity or status filters: `school`, `unpaid`, `online`, `member`, `weather`, or similar wording

The guard exists because an all-time built-in query must not quietly answer a narrower question. "weekend revenue by ticket type" and "revenue by channel last month" go to the LLM instead of reusing all-time built-in SQL. When in doubt, the guard sends a question to the provider rather than risk a confident table for the wrong scope.

The trade-off is narrow language coverage. Keyword routing can miss a valid paraphrase, or match a phrase the user meant differently. The displayed source shows which path ran.

### Clarification route

Clarification is deterministic too. It currently covers:

| Trigger | Follow-up |
| --- | --- |
| Revenue with no period/grouping signal | Last 30 days or all time |
| Quarter plus "past year" or "last year" | Most recent April–June or previous calendar year April–June |

Each option contains a complete refined question with a `clarified:` marker. Selecting it submits that question through the same pipeline. The marker stops the same clarification from looping.

I added these rules after failures I saw in testing. They don't catch every ambiguous question.

## LLM integration

`llm_client.py` supports three OpenAI-compatible chat-completion endpoints:

| Order | Provider | Default model | Key variable |
| ---: | --- | --- | --- |
| 1 | Gemini | `gemini-3.5-flash-lite` | `GEMINI_API_KEY` |
| 2 | Groq | `openai/gpt-oss-20b` | `GROQ_API_KEY` |
| 3 | OpenRouter | `nvidia/nemotron-3-ultra-550b:free` | `OPENROUTER_API_KEY` |

For each configured provider, the client sends:

- A system prompt that describes the SQL task, schema, valid values, date meaning, and output format
- The user's question
- Temperature `0`

It strips Markdown code fences from the reply, then returns the provider name and the SQL text. Network errors, timeouts, and malformed provider responses move to the next provider. Each provider request has a 25-second timeout, so a free-form question can take noticeably longer when several providers fail slowly. An empty-result retry can repeat the provider sequence once.

The prompt includes computed date hints because definitions alone were not reliable. The code calculates the most recent completed April–June period, for example, and gives the model the exact dates. The prompt also tells the model to exclude future-dated orders.

The model doesn't see database rows. On an empty-result retry, it gets its previous SQL and a note that the query matched no rows.

## Safety and trust boundaries

### Trust boundary

The browser question is untrusted input. LLM output is untrusted input too. The trusted parts are my own code, fixed report SQL, hand-written built-in SQL, safety rules, and the local database file.

```text
Untrusted: user wording, LLM SQL
        ↓ deterministic validation
Trusted execution boundary: read-only SQLite connection
        ↓
Returned evidence: source, SQL, columns, rows
```

### Controls

`safety.py` applies these controls to built-in, report, and model-written SQL:

1. Reject empty SQL.
2. Allow only one statement.
3. Require the first word to be `SELECT` or `WITH`.
4. Block write and administration keywords anywhere in the statement.
5. Open SQLite with URI `mode=ro`.
6. Install an authorizer that allows `SELECT`, `READ`, `FUNCTION`, and `RECURSIVE` actions and denies the rest.
7. Abort execution after about three seconds using a progress handler.
8. Return at most 100 rows for questions and 1,000 rows for reports.

`agent.py` also refuses write requests before model generation. That improves the user experience: "delete all orders" gets a clear refusal instead of a model-written `SELECT` that dumps rows.

### What safety does not guarantee

- **Business correctness:** valid SQL can use the wrong date, status, join, or revenue definition.
- **Complete ambiguity handling:** I only handle two clarification patterns.
- **Data confidentiality from the user:** a read-only query can return any column in the synthetic database, including guest names and email addresses.
- **Provider privacy:** free-form questions and schema text leave the machine and go to the selected provider.
- **Production security:** there's no authentication, authorization, rate limiting, audit log, or TLS. The server is for localhost use.
- **Perfect keyword validation:** a blocked word inside a string literal can cause a false rejection. The read-only connection and authorizer are the stronger controls.

Don't connect this code to a real business database without a separate security design. At minimum, use a database account with read-only permissions, restrict visible tables and columns, add authentication and audit logging, and review how the provider handles data.

## Data flow and storage

`seed_data.py` owns the schema and synthetic data. `ticketing.db` is a generated local file, not source data. Git ignores it.

The database is rebuilt when:

- it doesn't exist
- it can't be read as the expected SQLite database
- its latest `time_slots.slot_date` is earlier than seven days after today

Running `python seed_data.py` forces a rebuild. The calendar is anchored to the build date, so don't treat values in examples or tests as permanent fixtures.

See [Data model](DATA_MODEL.md) for schema and generation details.

## API boundary

`main.py` exposes a small local HTTP API:

- `GET /` and static assets
- `GET /api/health`
- `GET /api/status`
- `POST /api/ask`
- `GET /api/report?name=...`

The [API reference](API.md) covers the endpoints in detail. This is a local application interface, not a versioned public API.

## Design decisions

### Plain code decides safety

A second model can be wrong, or the SQL it is judging can talk it into a wrong answer. Plain validation, a read-only connection, and a SQLite authorizer give repeatable behavior that I can test.

### Reports keep fixed shapes

My tutorial starting point generated pandas code and ran it. Generated code has a much larger blast radius than a `SELECT` query. Fixed CSV shapes are less flexible, and much easier to review.

### Offline built-in questions

The core experience shouldn't depend on Wi-Fi, provider quota, or a valid API key. Hand-written SQL covers the main reporting questions. The LLM adds breadth.

### Keyword routing

Keyword routing is limited, but it's fast, free, deterministic, and easy to explain. A structured model router would understand more phrasing. It would also add another provider dependency and another failure mode.

### One SQLite file

SQLite keeps setup to one generated file and works with the Python standard library. The schema is ordinary on purpose. A production move would still need dialect, indexing, permissions, concurrency, and migration work. Standard-looking SQL doesn't make it a drop-in database migration.

### Show the SQL

The SQL is part of the answer. It lets you check dates, filters, joins, grouping, and limits. Without it, you'd be trusting a number just because the interface looked confident.

### Ask when a date is unclear

A wrong date interpretation can look like a correct answer. For the ambiguous cases I found in testing, one follow-up question is cheaper than a confident wrong result.

## Failure behavior

| Failure | Behavior |
| --- | --- |
| No API keys | Built-in questions and reports work; free-form questions return a clear no-provider message |
| Provider timeout or error | Try the next configured provider |
| All providers fail | Return `source: "none"` with guidance |
| Unsafe model SQL | Block execution and show the SQL plus the safety reason |
| Invalid model SQL | Show the database error and SQL |
| Empty model result | Retry once with a correction prompt, then report no matching data if still empty |
| Unknown report name | HTTP 404 |
| Stale or unreadable demo database | Rebuild synthetic data |
| Port already in use | Server startup fails; stop the other process |

## Limitations and extension points

Current limitations:

- One fictional park and one synthetic schema
- No authentication, authorization, audit history, or saved questions
- No charts or natural-language result summary
- Narrow keyword routing and clarification coverage
- No automated live-provider evaluation
- No database indexes or production query-performance work
- No deployment configuration

Sensible extension points, in order:

1. **Evaluation set:** representative questions, expected filters, and result assertions for every provider/model change.
2. **Metric layer:** named, tested definitions for revenue, capacity, attendance, and refunds.
3. **Audit log:** question, source, SQL, row count, timestamp, and error state, with a retention policy.
4. **Charts:** render returned rows without changing the query pipeline.
5. **Structured routing:** classify intent with a schema-validated model response and deterministic fallback.
6. **Database adapter:** isolate SQLite-specific date functions and connection handling before adding another database.
7. **Access control:** required before any shared or network deployment.

See [Development guide](DEVELOPMENT.md) for how to extend the current code without weakening its safety rules.
