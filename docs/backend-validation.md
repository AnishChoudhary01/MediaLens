# FastAPI backend implementation and validation

Date: 11 December 2026 (Asia/Kolkata). Scope: news and official YouTube/Bluesky
reaction collection, independently of the frontend. No commits or pushes made.

## Implemented functionality

- FastAPI application factory, local configuration lifetime, health routes,
  optional explicit CORS, safe error envelopes and generated request IDs.
- Category and current-news discovery; canonical URL-derived event IDs and
  explicit reviewed/required/unavailable profile status.
- Reviewed-event discovery and server-side immutable registry seeded from the
  five previously reviewed experiment profiles. Registry configuration is loaded
  once per application lifetime; no API accepts unreviewed profiles or credentials.
- Reaction collection with the existing service, bounded strict collection limits,
  synchronous routes using the framework threadpool and per-request session cleanup.
- Lossless typed schema-v2 responses. Original text, language evidence, quality
  evidence, review flags, excluded content buckets, source statuses, event
  fingerprints, counts and sanitized request diagnostics remain available.
- Empty, insufficient, partial, blocked and failed states retain their distinctions.
  Partial coverage stays explicit; unavailable counts remain null. Full failure
  responses keep the batch, with 429/503/502 HTTP mappings.
- Hash-locked backend dependency setup and root development lock updated without
  changing the existing model-compatible dependency versions.

## Automated checks: actual results

Final command: `.venv-stabilization/Scripts/python -m pytest -q`

**228 passed, 18 warnings in 75.58 seconds.** This includes 49 new API tests and
179 existing regression tests. No tests failed. Synthetic API fixtures exercise
real core processing; they are explicitly not presented as live provider results.
Network is denied during pytest by the existing test fixture.

Coverage includes discovery-to-collection, exact equality with the core batch,
JSON Schema validation, news-only insufficient data, empty data, partial failures,
missing/rejected credentials, rate limits, request budgets, network failures,
invalid output rejection, malformed JSON, strict input bounds/types, unknown
profiles, credential-safe errors/logging, session cleanup, degraded configuration,
canonical IDs, working-directory independence, CORS and OpenAPI discovery.

`python -m ruff check .`: **All checks passed.**

`python -m pip check`: **No broken requirements found.** Hash-locked dependency
installation completed successfully in the existing stabilization environment.
A separate fresh virtual environment was not installed for this phase.

Warnings: 17 existing Matplotlib/Pyparsing/noninteractive-notebook warnings, plus
one Starlette warning that its httpx TestClient integration is deprecated in favor
of httpx2. HTTP tests currently pass with the pinned httpx version; replacing this
test dependency can be handled separately. These are not runtime test failures.

## Actual local HTTP experiment

Started Uvicorn on loopback and exercised the application over real HTTP, using
local server-side credentials. Temporary server processes were stopped afterward.

| Workflow | Actual result |
| --- | --- |
| Liveness, readiness, categories, reviewed events, OpenAPI | HTTP 200 |
| Sports news, limit 5 | HTTP 200; five articles; 3.218 seconds |
| Each of india/world/business/sports/entertainment/tech, limit 1 | HTTP 200 with one article; 2.094–3.359 seconds per category |
| Collection for an unreviewed current article | HTTP 422 `event_profile_required` |
| Final OpenAPI 503 contract | Both error-envelope and collection-batch schemas present |
| Reviewed sports event, both sources | HTTP 200, `status=ok`; 7.344 seconds |

Reviewed event: “Gukesh loses crown, but not without a fight: How Sindarov survived
69-move test”. Limits: seven days, three videos, ten comments per video, ten posts.
This is one bounded live integration smoke test, not a representative evaluation
of all news categories or overall relevance accuracy.

| Measurement | Actual result |
| --- | --- |
| YouTube returned records | 21 comments from three videos/channels |
| Bluesky returned records | 10 posts |
| Total returned / unique nonempty retained | 31 / 30 |
| Removed | One empty record; no duplicate removal in this batch |
| Retained by platform | YouTube 21; Bluesky 9 |
| Eligible reaction candidates | 3, all YouTube |
| News relays / uncertain content | 6 / 21 |
| Records requiring review | 28 |
| Requested sources unavailable | 0; coverage_complete=true |
| Official source HTTP calls | Seven: four YouTube, three Bluesky (including probes) |

Bluesky's public.api.bsky.app probe returned 403; the official api.bsky.app fallback
returned 200 without authentication. The API retained this diagnostic and then
retrieved posts successfully. No app-password session was used. Provider access
can change; success here is not a guarantee for future requests.

All five initial current sports articles and each category's later first article
required a new reviewed profile. The API correctly declined to guess their event
identity. The live collection used an existing reviewed event from discovery.

The live response also passed `docs/reaction-batch.schema.json`. Three heuristic
candidates do not establish verified opinion or sentiment. Coverage complete only
means the requested collectors completed; it is not exhaustive public coverage.
Provider quota balances were not independently queried.

Local raw results and summaries are under ignored
`outputs/backend_smoke/2026-12-11/`: `reactions.json`, `summary.json`,
`final_discovery_checks.json` and discovery snapshots. These contain actual public
source text, are not committed fixtures, and should follow provider retention and
data-use requirements.

## Files and preservation checks

Added `backend/` application, router, settings, profile registry, typed schema,
reviewed profile configuration, setup guide and backend hash lock; added
`tests/test_backend.py` and this report.

Updated root `.env.example`, README, `docs/phase-2-backend.md`, pyproject packaging
and lint inclusion, `requirements.in` and the full requirements hash lock.

Compared file hashes with the pre-task baseline: all 47 tracked files under core,
Streamlit, models, notebooks and experiments are unchanged. Existing license and
attribution files were preserved. HEAD is unchanged; nothing was staged. The root
.env remains ignored and was not edited. A value-based scan of new code/config and
live JSON outputs found no configured credential values. Generated outputs remain
ignored. No frontend, sentiment endpoint, database, retraining or architectural
rewrite was added.

## Remaining limits and next phase

- Only reviewed registry entries can collect reactions. Preparing and maintaining
  profiles for new news remains a server-side manual task; no automatic event
  extraction or editorial workflow is claimed.
- Quality rules are heuristic; context matches may require review. This phase did
  not manually validate candidate intent or perform sentiment analysis.
- Provider availability, quotas, disabled comments and upstream HTML changes remain
  external constraints. Error paths were fault-tested; real quota exhaustion and
  invalid-key failures were not deliberately induced.
- Readiness validates local configuration, not remote provider availability, key
  permissions, ML artifacts or production deployment readiness.
- Requests are synchronous and bounded per call/request. There is no job queue,
  cancellation endpoint, aggregate quota enforcement, client authentication,
  persistent store or hosted deployment. Keep local loopback binding for now.
- Root ML pins are retained. The backend does not load the model at startup, and
  future sentiment/analysis routes need their own eligibility, review and language
  validation contract.
- The implemented HTTP contract is ready for a later React client. See
  [backend setup and API documentation](../backend/README.md) and
  [remaining architecture work](phase-2-backend.md).
