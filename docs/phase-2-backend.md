# Phase 2 proposal: FastAPI adapter and React client

This is a design contract, not an implemented backend. No FastAPI, React, Vite,
Tailwind, or Recharts application is added in Phase 1.

## Existing boundaries and coupling

Previously the Streamlit script directly called collectors and prediction, caught
Tweepy exceptions, and implicitly required model files at import time. Batch code
also executed on import. Core error types, explicit settings, lazy verified models,
safe collectors, and import-safe CLI functions now remove those coupling points.
The Streamlit reference continues to call the same public functions; it alone owns
widget selection, spinners, tables, and chart rendering.

The legacy core returns DataFrames for compatibility. The prepared `src.reactions`
service additionally exposes a JSON-friendly, versioned collection/quality contract
without wiring it into an application. See [reaction-sources.md](reaction-sources.md). FastAPI adapters should
convert them to typed records, not expose pandas objects or move UI concerns into
the core. No core module imports Streamlit. The notebook retains exploratory state
mappings/UI; its HTTP, article parsing, and timestamps use shared core helpers.

## Proposed layout

```text
backend/
  app/
    main.py                  # application factory, lifespan, CORS, error handlers
    dependencies.py          # settings and warmed model provider
    schemas/                 # Pydantic request/response models
      news.py
      reactions.py
      sentiment.py
      errors.py
    routers/
      health.py
      news.py
      reactions.py
      sentiment.py
      analysis.py            # thin orchestration of existing calls
    services/
      analysis.py            # collect -> validate -> predict -> counts
  tests/                     # API/contract tests; reuse core fixtures
src/                         # current reusable Python core, retained
frontend/                    # future React/Vite/Tailwind/Recharts client
```

Use synchronous routes/threadpool execution for the current blocking Requests,
Tweepy, and sklearn calls. Do not block an async event loop. Load and verify the
model once in application lifespan, per worker, before readiness succeeds. Keep
tokens server-side and configure CORS for explicit frontend origins. No database
is required for the existing workflow. Do not add persistence/authentication/jobs
unless a later phase explicitly requires them.

## REST contract (proposed v1)

All JSON. Labels are the case-sensitive enum `Positive | Negative`; Neutral and
Agree/Disagree are not valid values. A limit is an integer, not a boolean/string.

| Method and path | Request | Success |
| --- | --- | --- |
| `GET /health/live` | None | `200 {"status":"ok"}` |
| `GET /health/ready` | None | `200 {"status":"ready","model_id":"sentiment-v1"}` after verified load; otherwise 503 |
| `GET /api/v1/news/categories` | None | `200 {"categories":["india","world","business","sports","entertainment","tech"]}` |
| `GET /api/v1/news` | `category=india&limit=5`, limit 1–100 | `200 {"articles":[{"title":"...","link":"https://timesofindia.indiatimes.com/.../articleshow/123.cms"}],"count":1}` |
| `POST /api/v1/reactions/search` | `{"event_id":"server-issued-id","sources":["youtube","bluesky"]}`; bounded server-side limits | Schema-v2 collection batch with records, quality buckets, eligible count, source statuses and coverage flag; see reaction-sources.md |
| `POST /api/v1/sentiment/predict` | `{"texts":["I love this wonderful news"]}` | `200 {"results":[{"text":"I love this wonderful news","sentiment":"Positive"}],"counts":{"Positive":1,"Negative":0},"model_id":"sentiment-v1"}` |
| `POST /api/v1/analysis` | `{"event_id":"server-issued-id","sources":["youtube","bluesky"]}` | Later prediction only on eligible, language-compatible reaction candidates; preserve collection counts/statuses and report insufficient data explicitly |

Prediction uses the current 1–100 text / 10,000-character limits. Validate request
types strictly with Pydantic, then reuse core semantic/language validation. Do not
accept arbitrary fetch URLs or model paths from clients. Do not allow the frontend
to supply platform credentials, event verification flags, or unreviewed profiles.
Resolve the server-issued event ID to a reviewed profile; if none exists, reject
with an explicit event-profile-required validation error before collecting. News categories map to server-controlled URLs.

A successful collection with no fetched records is empty. Fetched news/uncertain
records without eligible candidates are insufficient_reactions. Blocked sources
have null returned counts; partial coverage must stay explicit. For combined
analysis, return no predictions when no eligible, reviewed, language-compatible
candidates exist; never represent access failures as zero public reaction.
Malformed or unsupported-language texts reject an explicit prediction batch
atomically. For analysis, validate collected texts before prediction; until an
explicit skipped-record contract is agreed, fail clearly rather than silently
discarding or assigning sentiments to rejected reactions. Partial upstream data
may be returned when the provider supplies usable reactions, but do not claim
the requested count was achieved. No confidence score is supplied by this model.

## Error envelope and mappings

```json
{"error":{"code":"invalid_input","message":"Text at index 0: Only English text is supported.","details":[]}}
```

| Core error/code | Proposed HTTP status | Meaning |
| --- | --- | --- |
| `ValidationError / invalid_input` | 422 | Invalid category, count, text, or language |
| `CredentialError / credentials_unavailable` | 503 | Requested source credentials missing/rejected or API access unavailable |
| `RateLimitError / upstream_rate_limited` | 429 | Requested source rate/quota exhausted |
| `CollectionError / upstream_unavailable` | 502 | Upstream HTTP, timeout, or invalid response |
| `ModelError / model_unavailable` | 503 | Missing/incompatible/corrupted model or failed inference |
| `ConfigurationError / configuration_error` | 503 | Invalid server setup |

Return sanitized messages. Never return tracebacks, authorization headers,
upstream response bodies, or internal artifact paths. Log a request identifier
and safe error code; avoid third-party HTTP debug logging. Provider authentication
failures are not frontend-user authentication failures.

## Phase 2 acceptance checks

1. Existing core suite passes in the pinned environment with bundled artifacts.
2. Add API tests for request validation, response schemas, all error mappings,
   empty results, and reaction -> real model -> sentiment counts using fixtures.
3. Verify readiness rejects missing/altered models and wrong runtime versions.
4. Add opt-in official YouTube/Bluesky source smoke checks without printing secrets.
   Enforce event-profile lookup and preserve relay/uncertain/creator-feedback buckets.
   Map empty, insufficient, blocked and partial collection outcomes explicitly.
5. Integrate React category/article selection, analysis state, errors, and Recharts
   against this contract; check browser workflows before retiring Streamlit.

Remaining product/model limits: binary English sentiment, heuristic language
detection, provider quotas and scraping changes, imperfect topic relevance, no
stance/truth assessment, and no claim of population-representative opinion.
