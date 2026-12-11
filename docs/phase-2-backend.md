# Phase 2 backend status and remaining architecture

The news and reaction FastAPI adapter is implemented. See
[backend setup and the implemented REST contract](../backend/README.md).
The React/Vite/Tailwind/Recharts client is implemented against these routes; see
[frontend setup](../frontend/README.md). Streamlit is retained as a reference.

## Implemented boundaries

`backend/app/main.py` composes the application, configuration lifetime, safe error
responses and optional explicit CORS. `settings.py` and `profiles.py` own server-only
configuration and the immutable reviewed event registry. `schemas.py` defines strict
HTTP requests and typed, lossless outputs. Synchronous routers execute blocking
news and reaction collectors through FastAPI's threadpool; each reaction request
owns and closes its own HTTP transport. `src/` remains independent of the backend
and Streamlit. There is no database or import-time model loading.

Discovery exposes categories, current articles and reviewed event IDs. Unreviewed
articles explicitly require a server-reviewed profile. The reaction route uses
only existing official YouTube/Bluesky adapters, preserving the v2 collection
schema, event fingerprint, quality/review flags and partial-coverage semantics.
Readiness covers local source configuration and profiles, not sentiment artifacts
or remote provider availability. No credential probe consumes quota at startup.

## Deferred work

- A reviewed workflow for preparing new event profiles. Current seed profiles do
  not make every future news article immediately collectible.
- Hosted-operation requirements when deployment is requested: authentication,
  aggregate quota/rate control and potentially cancellable/background jobs.
- Provider-policy review before hosted aggregation or derived analytics.

Preserve original source counts, access failures and insufficient-data states in
future combined analysis. Never substitute a prediction for missing reaction data
or treat a heuristic eligibility flag as verified public opinion. The reference
Streamlit application and trusted ML artifacts remain unchanged.


## Implemented review-gated inference

`POST /api/v1/sentiment/analyze` resolves opaque collection IDs to bounded,
worker-local original batches. A per-request review acknowledgement and selected
IDs precede English validation and the unchanged binary model. This preserves
original quality/source flags and exposes skipped reasons with null sentiment.
There is no unrestricted free-text prediction endpoint or automatic collection-to-
prediction pipeline. See [the current contract](../backend/README.md) and
[validation results](sentiment-validation.md). Keep one worker until a shared
collection store is explicitly introduced for deployment.
