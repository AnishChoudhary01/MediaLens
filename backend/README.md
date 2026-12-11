# MediaLens FastAPI backend

The backend adapts the stabilized `src.fetch_news` and `src.reactions` core. It does
not import Streamlit or load artifacts at startup. Review-gated sentiment analysis
lazily uses the existing verified binary model. Collections are held briefly in a
bounded worker-local store; no durable database is added. Streamlit remains unchanged.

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
| POST | `/api/v1/reactions/search` | Official source collection and lossless quality batch; X-Collection-ID response header |
| POST | `/api/v1/sentiment/analyze` | Positive/Negative inference on reviewed, eligible English records from a stored collection |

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
analysis is opt-in through the review-gated endpoint below.

Errors use `{"error":{"code":"...","message":"...","details":[],"request_id":"..."}}`.
Each response has `X-Request-ID`. Validation responses omit raw input; unexpected
errors omit exception text from responses and logs. The live collectors already
sanitize diagnostic data. No API response cache or database is added; collection snapshots expire as described below. Apply provider policies before any hosted analytics workflow.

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


## Review-gated sentiment analysis

Collect first, read `X-Collection-ID`, inspect eligible records and their original
context, then POST `/api/v1/sentiment/analyze`:

```json
{
  "collection_id": "the-32-character-ID-from-the-header",
  "review_confirmed": true,
  "reviewed_reactions": [{"platform": "youtube", "reaction_id": "an-ID-from-this-collection"}]
}
```

The ID is an opaque, ephemeral capability. Keep it with the current collection;
do not publish/log it. Separate-origin clients can read it through the explicit
CORS exposed headers. The original schema-v2 collection body is unchanged.

The request accepts IDs and a strict boolean review acknowledgement, never text,
quality flags, sentiment labels or model paths. Every selected ID must belong to
the stored collection. An acknowledgement is required for nonempty selections.
No automatic/no-review-flag state substitutes for the operator's review. This is a
local per-request acknowledgement, not an authenticated multi-user approval system.

The server preserves the original batch and evaluates each record separately:

1. Noneligible content stays unlabeled (`not_eligible`). News relays, mixed content,
   uncertain records and unrelated material cannot be promoted by client review.
2. Eligible but unselected records stay unlabeled (`not_reviewed`).
3. Selected eligible records pass conservative English checks: existing semantic,
   script and langid validation; source language hints; at least four cleaned words;
   and abstention on recognized Romanized Hindi cues. Hindi, other languages,
   obvious Hinglish, invalid text and ambiguous/short input are excluded. Language
   heuristics can miss unfamiliar code switching or reject valid English; acceptance
   is not proof of monolingual English.
4. Only accepted texts reach the unchanged TF-IDF/LinearSVC model in chunks of at
   most 100. Existing checksum/runtime verification and Positive/Negative mapping
   remain in force. No retraining, confidence score, Neutral or agreement label.

Response: `collection_id`, `status` (`ok` or `insufficient_data`), `model_id`,
`policy_version`, `generated_at`, unchanged `batch`, per-ID `outcomes`, and `counts`
(total, eligible, reviewed, analyzed, skipped, Positive, Negative). Every outcome
has status, nullable sentiment/reason, review confirmation/time and English
validation state. Original `needs_review` and other flags are never overwritten.
Reviewed/eligible counts can overlap and skipped records are never Negative by
fallback. Counts describe the analyzed subset, not public consensus.

An empty accepted subset returns HTTP 200 `insufficient_data`, without model I/O.
A foreign ID or malformed/unconfirmed selection returns 422. Expired/evicted/missing
collections return 404 `collection_unavailable`; collect again. Artifact/runtime or
inference failures return safe 503 `model_unavailable` with no partial predictions.
No generic free-text prediction endpoint bypasses this policy.

Snapshots use opaque random IDs, expire after 30 minutes and are bounded to 20
entries / 20 MB of serialized data per worker. Expired entries are pruned on store
access. Restarting loses them; capacity eviction can remove them sooner. An
oversized collection still returns its normal batch but gets no analysis ID.
Run a **single worker** for this local phase; multiple workers need a shared store
or sticky routing before deployment. Reviews/results are not durably persisted.
Liveness/readiness still check source/profile configuration, not model readiness;
model loading is lazy, so artifact failures are reported when analysis is requested.

See [sentiment implementation and actual validation](../docs/sentiment-validation.md).
