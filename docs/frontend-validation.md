# React frontend implementation and validation

This records the collection-only frontend phase. The subsequent review-gated
sentiment implementation is documented in [sentiment-validation.md](sentiment-validation.md).

11 December 2026, Asia/Kolkata. React/Vite/Tailwind/Recharts now connect to the
existing FastAPI news and reaction endpoints. No commit or push was made.

## Implemented

- Responsive news desk with six backend-provided categories, current headlines,
  local headline filtering, refresh, article links and explicit profile status.
- Reviewed-event discovery and selection. Unreviewed headlines cannot start
  collection; existing registry entries are clearly described as potentially older news.
- YouTube/Bluesky source selection and validated collection bounds. Conservative
  defaults: seven days, three videos, ten comments per video, ten Bluesky posts.
- Explicit collection action, loading states, duplicate-submit protection and locked
  selection/settings while collecting. There is no automatic reaction collection.
- Results retaining original text, independent eligibility/review flags, content
  type, event relevance, language evidence, context/source URLs and source diagnostics.
- Counts distinguish returned, retained, eligible and review-needed records. Null
  totals remain unknown. Review and eligibility counts may overlap.
- Recharts stacked bars describe retained-record eligibility by platform. There
  are no sentiment, confidence, consensus or invented trend charts.
- Source/quality filters, twelve-record pagination, expandable full record/quality
  evidence, source diagnostics and collection provenance/fingerprint.
- Empty, insufficient, partial, blocked, quota and network states remain visible.
  Full batch responses survive HTTP 429/502/503; error envelopes include request IDs.
- Safe text rendering and HTTP(S)-only source links; visible focus, keyboard tabs,
  modal quality guide, reduced-motion handling and desktop/mobile layouts.
- Platform credentials stay in the existing server environment. Frontend local
  requests use the Vite proxy; root .env is not loaded by Vite. No browser storage,
  analytics, database, sentiment inference or model retraining was added.

## Actual automated results

| Check | Result |
| --- | --- |
| Production build (`npm run build`) | Passed; strict TypeScript and Vite build |
| Vitest | 23 tests passed |
| Chromium development-server workflows | 13 tests passed in 31.7 seconds |
| Production-preview collection/mobile workflows | Two selected browser cases passed |
| FastAPI regression (`pytest tests/test_backend.py -q`) | 49 passed in 9.44 seconds |
| Prettier format check | All matched files passed |
| npm dependency audit | Zero reported vulnerabilities at validation time |

Unit tests cover non-200 quality-batch preservation, missing quality rejection,
structured/network/non-JSON errors, timeout without retry, request body/credential
handling, collection bounds, dates and safe URLs.

Browser cases cover discovery and category requests, profile gating, local search,
collection limits and double submit, quality/review evidence, filtering, pagination,
partial/insufficient/empty/blocked/rate-limited states, error recovery, unsafe public
text/URLs, mobile overflow, keyboard tabs, modal dismissal and focus restoration.
The two production-preview checks verify the built lazy results/chart chunk and
mobile workflow, rather than relying only on Vite's development transform.

Repeatable browser tests mock only API boundaries with explicitly synthetic
fixtures; these are not live feasibility measurements. The fixture batch was
produced by the actual core with synthetic records. No such fixtures are imported
by the application. Chromium is the browser tested; Firefox and WebKit were not run.
The existing model/notebook test suite was not rerun for this frontend-only change;
the 49 directly relevant API tests were rerun.

Build chunks: approximately 250 kB entry JavaScript / 79 kB gzip, 427 kB lazy
results/Recharts chunk / 122 kB gzip, and 26 kB CSS / 7 kB gzip. Generated files,
node_modules, traces and test reports remain ignored. Node 24.24.0 was used via a
temporary npm-provided runtime; the system Node 22.11.0 was not replaced. Use Node
24 LTS for normal setup. The package lock preserves the tested dependency graph.

Known tool warnings: the existing Starlette httpx TestClient deprecation remains
in the API tests; Playwright emits a harmless NO_COLOR/FORCE_COLOR notice. Neither
caused a test failure. There is no separate ESLint configuration: strict TypeScript
and a pinned Prettier format check cover the current frontend static checks.

## Actual live browser-to-provider workflow

The independent live script used a real Chromium page, the Vite proxy, real FastAPI
and the existing official YouTube/Bluesky adapters. No routes were mocked. It loaded
six current India articles and five reviewed events, selected the reviewed sports
event, collected with the conservative defaults, verified filtering and mobile
layout, and saved public results/screenshots only under ignored outputs.

Event: “Gukesh loses crown, but not without a fight: How Sindarov survived 69-move
test”. The tested current headlines required new reviewed profiles; the collection
used an existing reviewed event, preserving the backend's safety boundary.

| Measurement | Actual result |
| --- | --- |
| Reaction HTTP / batch status | 200 / ok |
| YouTube / Bluesky returned | 20 comments / 10 posts |
| Total returned / retained nonempty | 30 / 29 |
| Removed | One empty record |
| Eligible candidates | Two |
| News relays / uncertain content | Six / 21 |
| Review required | 27 records, overlapping candidates |
| Source coverage | Both requested collectors completed; not exhaustive public coverage |
| Browser runtime errors | None |
| Mobile horizontal overflow at 390px | None |

The initial smoke script measured 6.656 seconds from collection click through UI
checks/screenshots; this includes follow-up work and is not isolated API latency.
The maintained live script now measures reaction HTTP time separately. Numbers are
one bounded snapshot, not a relevance benchmark or representative opinion sample.
Provider results and ordering can change between runs.

Actual outputs: `outputs/frontend_smoke/2026-12-11T13-17-03.914Z/` contains
`summary.json`, `reaction-batch.json`, desktop news/selection/results images and
mobile images. Screenshots were visually inspected. They are local inspection
artifacts, not source-controlled fixtures; retain/delete provider text according
to applicable source policies.

## Files and preserved scope

Added the independent `frontend/` package, TypeScript schemas/client, application,
collection/results components, Tailwind/custom styles, favicon, unit/browser tests,
explicit live smoke script, package lock and setup documentation.

Updated root README, phase-2 status, backend setup wording and .gitignore to exclude
frontend generated reports/build metadata while allowing its credential-free
.env.example. Existing backend implementation, src core, Streamlit application,
model artifacts, notebooks, experiments and prior tests were preserved. License
and attribution files were retained. Hash checks confirmed all 75 protected tracked
files were unchanged; HEAD is unchanged and nothing is staged. A value-based
credential scan passed across 26 frontend source/build and live JSON artifacts.
Both the synthetic fixture and actual live batch validate against the shared
reaction JSON schema. The root .env remains ignored, while the credential-free
frontend .env.example can be tracked. No changes were staged or committed.

## Remaining limits

- New articles need reviewed server profiles. There is no automatic profile
  preparation or editorial approval feature in this frontend.
- Quality and language flags are heuristic. Eligible is not human-verified; no
  review flag is not a human approval. No sentiment is inferred.
- The browser waits three minutes for collection. The server can continue after
  timeout/disconnection; the UI explains this and does not automatically retry.
- Provider access/quota limits and news-site changes remain external constraints.
  Failure modes were mocked rather than deliberately exhausting quotas or changing keys.
- No client authentication, aggregate quota controls, background job system,
  history/persistence or public deployment was added. Development servers bind
  to loopback. A later hosted setup needs explicit static hosting/API routing.

See [frontend setup](../frontend/README.md) and
[backend contract](../backend/README.md) for commands and configuration.
