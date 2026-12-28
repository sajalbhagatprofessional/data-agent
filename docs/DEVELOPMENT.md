# Development guide

This guide shows you how to set up the agent locally, configure it, run the tests, and extend it without breaking my safety rules.

I only use the Python standard library here. If you want to add a dependency for a small feature, stop and ask why. A new package needs a clear reason, plus an update to the setup steps and the docs.

## Prerequisites

- Python 3.10 or newer
- Git
- A browser for manual UI testing
- Optional provider keys for free-form question testing

Check Python:

```bash
python3 --version
```

On Windows, use `py -3 --version` or `python --version`.

## Local setup

```bash
git clone https://github.com/sajalbhagatprofessional/theme-park-reporting-agent.git
cd theme-park-reporting-agent
python3 main.py
```

Windows:

```bat
start.bat
```

macOS or Linux:

```bash
./start.sh
```

The server listens on `http://127.0.0.1:8765`. Add `--no-browser` if you don't want a tab to open by itself.

There's no virtual environment and no package install step for the app. Pytest is optional. Install it only if you prefer it over the plain test script.

## Repository layout

| Path | Purpose |
| --- | --- |
| `agent.py` | Routing, clarification, built-in SQL, LLM prompt, fixed reports |
| `llm_client.py` | `.env` loading and provider fallback |
| `main.py` | HTTP server and local API |
| `safety.py` | SQL validation and read-only execution |
| `seed_data.py` | Synthetic schema and data generation |
| `static/` | Browser UI |
| `tests/test_agent.py` | Automated regression tests |
| `docs/` | Project documentation |

Generated or private local files:

- `ticketing.db`: synthetic SQLite database
- `.env`: provider keys
- `__pycache__/`: Python bytecode

Git ignores all three.

## Configuration

### API keys

Copy `.env.example` to `.env`:

```dotenv
GEMINI_API_KEY=your-key-here
GROQ_API_KEY=your-key-here
OPENROUTER_API_KEY=your-key-here
```

Any one key turns on free-form questions. The client tries the providers in this order:

1. Gemini
2. Groq
3. OpenRouter

### Model overrides

You can override the default models in `.env` or the process environment:

```dotenv
GEMINI_MODEL=gemini-3.5-flash-lite
GROQ_MODEL=openai/gpt-oss-20b
OPENROUTER_MODEL=nvidia/nemotron-3-ultra-550b:free
```

Model availability and free-tier terms change. If a provider starts returning errors after a model change, check its current model list first. Don't change application code until you've checked.

### Precedence and restart behavior

`llm_client.load_env()` reads `.env` beside `llm_client.py` and uses `os.environ.setdefault()`. So:

- A variable that's already in the process environment wins over `.env`.
- Editing `.env` may not replace a value that a running server already loaded.
- Restart the server after you change keys or models.

Never commit `.env`, paste keys into issues or prompts, or print key values in logs and test reports. Provider names are fine to report. Key values aren't.

## Database workflow

The database is generated, not migrated. There are no migration files.

- Normal start: the app creates the database if it's missing, and rebuilds it if it's stale or unreadable.
- Force rebuild:

```bash
python3 seed_data.py
```

- Manual rebuild: stop the server, delete `ticketing.db`, and start again.

The synthetic calendar is anchored to the build date. Don't hard-code exact revenue, order counts, or dates in tests unless the test controls the build date and the database path.

When you change the schema, update all of these together:

1. `seed_data.py` schema and generation logic
2. `SCHEMA_TEXT` in `agent.py`
3. Built-in SQL and report SQL
4. Tests
5. [Data model](DATA_MODEL.md)
6. User-facing examples if metric meaning changes

## Automated tests

Dependency-free:

```bash
python3 tests/test_agent.py
```

Expected output:

```text
All tests passed.
```

Optional pytest:

```bash
python3 -m pytest tests -q
```

Current automated coverage:

- Export versus SQL routing
- Blocked `DELETE`, multi-statement `DROP`, `UPDATE`, and `PRAGMA`
- Allowed `SELECT`
- One built-in revenue question
- Built-in scope guard: exact chip questions stay built-in; scope-changing variants do not reuse all-time SQL
- Daily-summary CSV header

That is a smoke and regression suite, not full coverage. Browser behavior, clarification options, provider fallback, report contents, and most built-in questions still need manual checks or new tests.

## Manual verification checklist

Run this checklist after you change routing, SQL, safety rules, seed data, UI, or provider configuration.

### Startup and mode

- [ ] Fresh start creates `ticketing.db` when it is missing.
- [ ] Page loads at `http://127.0.0.1:8765`.
- [ ] With no keys, banner says offline demo mode.
- [ ] With keys, banner names configured providers without exposing key values.
- [ ] `GET /api/health` returns `{"status": "ok"}`.
- [ ] `GET /api/status` returns provider names only.

### Built-in questions

- [ ] Revenue by ticket type returns five rows.
- [ ] Fullest time slots returns ten rows ordered by percent full.
- [ ] No-show rate returns member and guest rows.
- [ ] Peak entry hour returns entry-time rows.
- [ ] Group bookings returns upcoming bookings.
- [ ] Refund reasons returns reason rows.
- [ ] Sales channels returns online, box office, and partner rows.
- [ ] Each result shows source `built-in demo query` and its SQL.

### Routing and clarification

- [ ] `total revenue` asks last 30 days or all time.
- [ ] Selecting each revenue option runs the refined question without looping.
- [ ] `top 5 customers with maximum refund in second quarter of the past year` asks which second quarter.
- [ ] Selecting the most recent quarter produces SQL with the correct April–June dates.
- [ ] `export revenue as csv` points to fixed reports.
- [ ] `delete all orders` is refused and the order count is unchanged.

### Free-form questions

Use only provider keys you are authorized to use. Never print them.

- [ ] `total revenue in the last 30 days` returns a non-empty result with a provider source.
- [ ] SQL uses confirmed orders and a correct recent date bound.
- [ ] `weekend revenue by ticket type` returns grouped rows from a provider, not `built-in demo query`, and its SQL contains weekend logic.
- [ ] Scope-changing variants such as `school group bookings`, `unpaid group bookings`, and `no-show rate by entry hour` do not reuse all-time built-in queries.
- [ ] Provider failure falls through to the next configured provider or returns the no-provider message.

Model output can vary. Check the meaning of the SQL and the shape of the result. Don't check for exact wording, and don't expect one fixed revenue number unless you worked it out from the current database.

### Reports

- [ ] Daily summary downloads with header `date,orders,tickets,revenue_dollars`.
- [ ] Daily summary contains no future visit dates.
- [ ] Capacity report downloads with the documented header and at most 1,000 data rows.
- [ ] Capacity percent values are ordered from highest to lowest.
- [ ] Revenue by channel contains three channel rows.
- [ ] Unknown report name returns HTTP 404.

### Safety

- [ ] `DELETE`, `UPDATE`, `INSERT`, `DROP`, and multi-statement SQL are blocked in tests or direct safety checks.
- [ ] A write request in the UI returns a refusal and no SQL.
- [ ] The database row counts are unchanged after refusal and blocked-query tests.
- [ ] No generated code execution path has been introduced.

### Documentation

- [ ] README quick-start commands match the current files.
- [ ] Relative documentation links resolve.
- [ ] Schema, metric, API, and configuration changes are reflected in `docs/`.
- [ ] Examples do not claim exact synthetic values that depend on build date.

## Extending the agent

### Add a built-in question

1. Add a keyword tuple and hand-written SQL to `DEMO_QUESTIONS` in `agent.py`.
2. Place it carefully: the first keyword match wins.
3. Check collisions with existing keywords such as `group`, `channel`, `capacity`, and `refund reason`.
4. Confirm time-filtered or ranked variants bypass the built-in query when they should.
5. Add a button in `static/index.html` if it should be visible in the UI.
6. Add or update a test.
7. Document the metric in [Data model](DATA_MODEL.md) and the button in [User guide](USER_GUIDE.md).

Built-in SQL still has to pass `safety.py`. Don't skip validation because the SQL looks trusted.

### Add a clarification rule

1. Add the trigger and options to `_clarify()` in `agent.py`.
2. Make each option a complete refined question.
3. Include the `clarified:` marker so the rule does not loop.
4. Test the original question, every option, and a similar question that should not clarify.
5. Document the trigger in [User guide](USER_GUIDE.md) and [Architecture](ARCHITECTURE.md).

Prefer exact dates in refined questions. Relative phrases are where model interpretation fails.

### Add a CSV report

1. Add fixed SQL to `REPORTS` in `agent.py`.
2. Add a download link in `static/index.html`.
3. Decide and document the row cap. Report execution returns at most 1,000 rows.
4. Add a header or content test.
5. Document columns and metric definitions in [Data model](DATA_MODEL.md), [User guide](USER_GUIDE.md), and [API reference](API.md).

Don't generate report code from user wording or model output.

### Add an LLM provider

1. Add a tuple to `PROVIDERS` in `llm_client.py`: display name, key variable, base URL, default model.
2. Confirm the provider supports the OpenAI-style chat-completion request and response shape used by the client, or add an explicit adapter.
3. Add the key variable to `.env.example` with a placeholder only.
4. Test missing key, invalid key, timeout, malformed response, and successful response.
5. Update provider order and model documentation.

Provider fallback should continue on network and response-shape failures. It should not silently retry a request in a way that hides safety or validation failures.

### Change safety rules

Safety changes need both negative and positive tests.

- Test the exact blocked statement.
- Test a similar allowed `SELECT`.
- Test `WITH` queries if they remain supported.
- Confirm the read-only connection and authorizer still deny writes.
- Confirm row and time limits still apply.

Don't replace the deterministic controls with a model-based safety judge. A model can add a warning if you want. It must not become the authority that allows execution.

### Change the UI

- Keep the source and SQL visible.
- Render user and model text with `textContent`, not HTML injection.
- Preserve follow-up option buttons.
- Test offline mode, provider-ready mode, empty results, blocked SQL, and long tables.
- Check narrow-screen layout as well as desktop layout.

## Coding conventions

- Prefer small, readable standard-library code.
- Keep business definitions explicit in SQL and documentation.
- Use integer cents for money.
- Use ISO date text and half-open date ranges for timestamp filters.
- Treat user wording and LLM output as untrusted.
- Show errors honestly; do not replace a failed query with a guessed answer.
- Add tests for routing collisions and safety regressions.
- Update documentation in the same change as behavior.

## Troubleshooting development issues

### Tests pass but the browser shows old behavior

Restart the server and hard-refresh the browser. The server reads static files from disk on each request, but the browser can still serve a cached JavaScript or CSS file.

### A built-in question goes to the LLM

Check `_demo_sql()` bypass words. Time, ranking, customer, and similar modifiers intentionally stop the all-time built-in SQL from being reused.

### A free-form question returns no rows twice

Read the displayed SQL. Look for wrong years, status values, channel names, or date bounds. The agent retries an empty model result once. If the retry is also empty, it reports that honestly.

### Provider banner is ready but questions fail

The banner only checks that a key is present. Check the key, the model override, the provider quota, and the internet connection. Restart after configuration changes.

### Database values differ from a previous run

The database may have been rebuilt around a new date. Check the slot date range before you compare counts or revenue.

## Change checklist

Before committing:

- [ ] Automated tests pass.
- [ ] Relevant manual checklist items pass.
- [ ] No `.env`, database, bytecode, or key material is included.
- [ ] Safety invariants remain intact.
- [ ] Documentation matches behavior.
- [ ] Commit message describes the user-visible or architectural change.
