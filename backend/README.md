# MediaLens FastAPI backend

The backend adapts the stabilized `src.fetch_news` and `src.reactions` core. It does
not import Streamlit, load the sentiment model, predict sentiment, or persist user
requests. The reference Streamlit application remains unchanged.

## Setup and execution

Use Python 3.12. From the repository root, create a virtual environment and install:

```powershell
python -m venv .venv-backend
.\.venv-backend\Scripts\python -m pip install --require-hashes -r backend/requirements.txt
.\.venv-backend\Scripts\python -m pip install --no-deps -e .
.\.venv-backend\Scripts\python -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8000
```

The root hash-locked `requirements.txt` includes the backend, reference application,
and test tools. The existing `.venv-stabilization` environment can run the same
Uvicorn command. Editable install allows module execution from other directories.
Configuration paths resolve from the project root. Dependency locks preserve the
existing model-compatible scikit-learn 1.4.2 stack.

Copy root `.env.example` to `.env` only if `.env` does not already exist. Keep real
credentials local. `YOUTUBE_API_KEY` is required for YouTube; enable YouTube Data API
v3 and restrict the key to that API. Public Bluesky search tries official endpoints
without authentication. Access is provider-dependent; failures stay explicit.
Optional Bluesky app-password configuration is not automatically used by this API.
No platform credentials are accepted in HTTP requests or returned in responses.

`REACTIONS_REQUEST_TIMEOUT` defaults to 20 seconds per upstream call;
`REACTIONS_MAX_REQUESTS` defaults to 80 calls per reaction request. No automatic
retries or quota waits occur. The `requests` array reports sanitized request diagnostics; it does not claim to
be the provider's quota ledger. Check the provider console for authoritative usage.

`MEDIALENS_API_PROFILE_PATH` defaults to `backend/config/event_profiles.json`.
This is a seed registry of five previously reviewed events, not automatically
maintained live news. A server operator must review identity/event terms, queries,
exclusions and article URL before adding new entries. Restart to reload. Duplicate
canonical article URLs are rejected. `event_id` is a stable server-generated hash
of the canonical article URL; changing the event profile version changes its batch
fingerprint, not the event ID. Identity query parameters remain significant.

`MEDIALENS_API_CORS_ORIGINS` is empty by default. The React client uses a Vite
proxy locally, so it needs no CORS change. For a separately served client, an
explicit value such as `http://localhost:5173` enables that origin. Wildcards,
credentials and origin paths are rejected. This API currently has no client
authentication, global rate limiting or job queue; bind it to loopback for local
use. Provider budgets are per request, not an aggregate usage cap.

## HTTP contract

Interactive docs: <http://127.0.0.1:8000/docs>; schema: `/openapi.json`.

| Method | Path | Behavior |
| --- | --- | --- |
| GET | `/health/live` | Process is serving; no provider calls |
| GET | `/health/ready` | Registry and source configuration valid; no remote-health or ML readiness claim |
| GET | `/api/v1/news/categories` | Six supported categories |
| GET | `/api/v1/news?category=india&limit=5` | Current TOI articles, stable event IDs, profile status and version |
| GET | `/api/v1/events` | Reviewed events available for collection |
| POST | `/api/v1/reactions/search` | Official source collection and lossless quality batch |

News limits are decimal integers 1–100. Each article has `profile_status`:
`reviewed`, `required`, or `unavailable` (registry invalid). News collection does
not invent an event profile. An unknown event ID returns 422
`event_profile_required` before any provider request. Use `/api/v1/events` to
choose a reviewed event when current headlines have no reviewed profile.

Example body (replace the ID with one from discovery):

```json
{
  "event_id": "evt_ab4a9221a98d776e64183a5f",
  "sources": ["youtube", "bluesky"],
  "limits": {
    "days": 7,
    "videos_per_event": 3,
    "comments_per_video": 10,
    "posts_per_event": 10
  }
}
```

Defaults: both sources, seven days, five videos, 100 top-level comments per video,
100 posts. Bounds: days 1–30, videos 3–5, comments/posts 1–100. Booleans, numeric
strings, unknown fields, duplicate/unsupported sources and malformed IDs reject
with 422. Clients cannot submit arbitrary fetch URLs, profiles, credentials,
classification flags or model paths.

The response preserves schema 2.0 and rules `event-quality-v2`, including every
record's original text, source, language evidence, quality/review flags, event
fingerprint, source statuses, removal counts and sanitized request diagnostics.
See [the shared JSON schema](../docs/reaction-batch.schema.json) and
[quality interpretation](../docs/reaction-sources.md).

| HTTP | Batch status / meaning |
| --- | --- |
| 200 | `ok`, `empty`, `insufficient_reactions`, or `partial` |
| 429 | No usable batch; provider quota/rate limit or local request budget exhausted |
| 503 | No usable batch; missing credentials, rejected access or blocked source |
| 502 | No usable batch; other upstream failure |

Even non-200 collection outcomes return the full batch. Partial source failures
return 200 with `status=partial`; inspect `sources` and `counts.coverage_complete`.
An unavailable source has a null returned count, not a claim of zero reactions.
If multiple causes coexist without usable data, rate/quota takes precedence over
access errors, then other failures. Invalid configuration before collection uses
the error envelope instead. OpenAPI documents both possible 503 response shapes.

Collection candidates are heuristic, not verified opinions. `needs_review` remains
meaningful even for eligible context-based reactions. News relays, uncertain text
and other excluded content remain visible; callers must use `eligible_reaction`
and review flags rather than treating all returned records as reactions. Sentiment
prediction and combined analysis routes are deferred.

Errors use `{"error":{"code":"...","message":"...","details":[],"request_id":"..."}}`.
Each response has `X-Request-ID`. Validation responses omit raw input; unexpected
errors omit exception text from responses and logs. The live collectors already
sanitize diagnostic data. No API response cache, database or automatic data
retention is added. Apply provider policies before any hosted analytics workflow.

## Tests and live validation

```powershell
.\.venv-stabilization\Scripts\python -m pytest -q
.\.venv-stabilization\Scripts\python -m ruff check .
.\.venv-stabilization\Scripts\python -m pip check
```

API tests in `tests/test_backend.py` run actual core processing with explicitly
synthetic adapters and deny external network access. They verify discovery-to-
collection, lossless schema output, review flags, failure/empty/partial distinctions,
strict inputs, safe failures, CORS, configuration degradation and session cleanup.
Actual local-server results for this phase are summarized in
[backend-validation.md](../docs/backend-validation.md). Raw live data is stored only
under ignored `outputs/backend_smoke/2026-12-11/`; it is not a committed fixture.
