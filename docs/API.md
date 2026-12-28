# API reference

I kept the HTTP API small. It only serves the local browser UI. It isn't a versioned public API, and there's no authentication. The server binds to `127.0.0.1:8765`, so keep it off any network.

Base URL:

```text
http://127.0.0.1:8765
```

## Endpoint summary

| Method | Path | Purpose |
| --- | --- | --- |
| `GET` | `/` | Browser UI |
| `GET` | `/index.html` | Browser UI |
| `GET` | `/static/style.css` | Stylesheet |
| `GET` | `/static/app.js` | Browser JavaScript |
| `GET` | `/api/health` | Process health check |
| `GET` | `/api/status` | Configured LLM provider names |
| `POST` | `/api/ask` | Ask a reporting question |
| `GET` | `/api/report?name={report}` | Download a fixed CSV report |

Unknown paths return HTTP `404` with a plain-text body.

## `GET /api/health`

Returns a fixed health response. It doesn't check the database or the LLM providers.

Response:

```http
HTTP/1.1 200 OK
Content-Type: application/json
```

```json
{"status": "ok"}
```

Example:

```bash
curl http://127.0.0.1:8765/api/health
```

## `GET /api/status`

Returns the names of LLM providers with a non-empty API-key environment variable after `.env` loading.

Response with no keys:

```json
{"llm_providers_ready": []}
```

Response with Gemini and Groq keys present:

```json
{"llm_providers_ready": ["Gemini", "Groq"]}
```

Provider order is always Gemini, Groq, OpenRouter. A provider shows up here only when its key is present. The endpoint doesn't validate the key, check quota, or call the provider.

Example:

```bash
curl http://127.0.0.1:8765/api/status
```

## `POST /api/ask`

Asks one reporting question.

### Request

```http
POST /api/ask HTTP/1.1
Content-Type: application/json
```

```json
{"question": "Show revenue by ticket type"}
```

Example:

```bash
curl -X POST http://127.0.0.1:8765/api/ask \
  -H "Content-Type: application/json" \
  -d '{"question":"Show revenue by ticket type"}'
```

On Windows PowerShell, use `curl.exe` if `curl` resolves to the PowerShell alias.

### Response fields

| Field | Type | Meaning |
| --- | --- | --- |
| `route` | string | `sql`, `etl`, or `clarify` |
| `answer` | string | Execution status, refusal, clarification prompt, or guidance |
| `sql` | string or `null` | SQL that ran or was blocked; `null` when no SQL ran |
| `columns` | array of strings | Result column names |
| `rows` | array of arrays | Result values in column order |
| `source` | string | `built-in demo query`, provider name, `router`, or `none` |
| `options` | array, optional | Follow-up choices for clarification responses |

Successful built-in response, abbreviated:

```json
{
  "route": "sql",
  "answer": "Found 5 row(s). The SQL is shown below so you can check exactly what ran.",
  "sql": "SELECT t.name AS ticket_type, ...",
  "columns": ["ticket_type", "tickets_sold", "revenue_dollars"],
  "rows": [
    ["Adult", 123456, 8024640.0]
  ],
  "source": "built-in demo query"
}
```

The values above are illustrative. Synthetic data changes with the build date.

### Clarification response

Ambiguous questions can return follow-up options instead of rows:

```json
{
  "route": "clarify",
  "answer": "Quick check: revenue for which period?",
  "sql": null,
  "columns": [],
  "rows": [],
  "source": "router",
  "options": [
    {
      "label": "Last 30 days",
      "question": "total revenue clarified: last 30 days"
    },
    {
      "label": "All time in the database",
      "question": "total revenue clarified: all time"
    }
  ]
}
```

To continue, send the selected option's `question` value in another `POST /api/ask` request.

### Export response

Export wording doesn't create a custom report through this endpoint:

```json
{
  "route": "etl",
  "answer": "Use one of the report buttons below to download a CSV. Reports are fixed shapes on purpose, so nothing generated ever runs as code.",
  "sql": null,
  "columns": [],
  "rows": [],
  "source": "router"
}
```

Use `GET /api/report` for the fixed CSV reports.

### Read-only refusal

Write requests return HTTP `200` with a refusal body:

```json
{
  "route": "sql",
  "answer": "This agent is read-only, so it cannot change or delete data. That is by design.",
  "sql": null,
  "columns": [],
  "rows": [],
  "source": "router"
}
```

### No provider available

A free-form question with no working provider also returns HTTP `200`:

```json
{
  "route": "sql",
  "answer": "No LLM provider answered, and this is not one of the built-in demo questions. Try a demo question, or check the API keys in .env.",
  "sql": null,
  "columns": [],
  "rows": [],
  "source": "none"
}
```

### Blocked or invalid SQL

Blocked and invalid model-written SQL both return HTTP `200`. The body holds an explanatory `answer`, the attempted `sql`, empty `columns` and `rows`, and the provider as `source`.

Don't treat HTTP `200` alone as proof that a query succeeded. Check `route`, `source`, `answer`, `columns`, and `rows`.

### Malformed request body

Right now the server catches JSON parsing and question-processing errors and returns HTTP `200` with a smaller body:

```json
{
  "answer": "Something went wrong: Expecting value: line 1 column 1 (char 0)",
  "sql": null,
  "columns": [],
  "rows": []
}
```

This response can omit `route` and `source`, so clients should handle missing optional fields. A future revision should return a client-error status for malformed JSON, but that's not what the server does today.

### Empty or missing question

The server treats a missing `question` as an empty string, and that doesn't match a built-in question. With no provider it returns the no-provider response. With a provider configured, the empty question can still go to the provider. Validate non-empty input on the client before sending.

## `GET /api/report`

Downloads one fixed CSV report.

### Query parameter

| Parameter | Required | Allowed values |
| --- | --- | --- |
| `name` | Yes | `daily_summary`, `capacity_by_slot`, `revenue_by_channel` |

Example:

```bash
curl -OJ "http://127.0.0.1:8765/api/report?name=daily_summary"
```

### Successful response

```http
HTTP/1.1 200 OK
Content-Type: text/csv
Content-Disposition: attachment; filename="daily_summary.csv"
```

Report columns:

| Report | Columns | Row behavior |
| --- | --- | --- |
| `daily_summary` | `date,orders,tickets,revenue_dollars` | One row per visit date up to the local current date |
| `capacity_by_slot` | `slot_date,start_time,capacity,tickets_sold,percent_full` | 1,000 fullest slots, highest percent full first |
| `revenue_by_channel` | `channel,orders,revenue_dollars` | One row per sales channel |

CSV line endings follow Python's `csv` module default and may appear as CRLF in downloaded files.

### Unknown report

An unknown or missing report name returns:

```http
HTTP/1.1 404 Not Found
Content-Type: text/plain
```

```text
Unknown report
```

## Static files

`GET /` and `GET /index.html` return the browser UI. The UI loads:

- `/static/style.css`
- `/static/app.js`

Other paths return HTTP `404` with `Not found`.

## Security and compatibility notes

- There's no authentication or authorization.
- There's no CORS policy for cross-origin browser apps.
- The server doesn't strictly enforce the request content type, but clients should send `application/json`.
- There is no API version prefix.
- Response fields may change as my personal project evolves.
- Free-form responses depend on external provider availability and model behavior.
- Don't expose this API beyond localhost unless you add authentication, authorization, rate limiting, TLS, audit logging, and a database account with least-privilege read access.
