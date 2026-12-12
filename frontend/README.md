# MediaLens React client — Electric Bento

React + TypeScript, Vite, Tailwind CSS, Motion and Recharts. Uses the existing FastAPI news
and official YouTube/Bluesky reaction endpoints. The Streamlit reference is retained.
The existing binary sentiment model is connected through an explicit, review-gated
FastAPI analysis action; it has not been retrained.

## Run locally

Use **Node 24 LTS** (Node 22.12+ also supported) and Python 3.12. The machine's
existing Node 22.11 is too old for this Vite version. Verification used a temporary
Node 24 runtime without replacing the system installation.

Start FastAPI from the repository root in one terminal:

```powershell
.\.venv-stabilization\Scripts\python -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8000
```

In another terminal, with a supported Node version:

```powershell
cd frontend
npm ci
npm run dev
```

Open <http://127.0.0.1:5173>. Vite proxies `/api` and `/health` to
`http://127.0.0.1:8000`; no CORS changes or frontend environment file are needed
for this local setup. Browser requests never go directly to platform APIs.

Optional: copy `frontend/.env.example` to `frontend/.env.local` to change
`API_PROXY_TARGET` for dev/preview, or `VITE_API_BASE_URL` for an explicitly separate
public API origin. Separate origins require `MEDIALENS_API_CORS_ORIGINS` on FastAPI.
Restart Vite after changing configuration. Keep YouTube keys and other platform
credentials in the **root server .env only**. Every `VITE_*` value is public.
Vite does not read the root credential file.

## Workflow

1. Browse six news categories or locally filter the currently fetched headlines.
   News comes from the live backend; no sample data is used as an application fallback.
2. Select an article marked Profile reviewed, or open Reviewed events. Current
   headlines without a server-reviewed profile explicitly show Profile required
   and cannot start collection. Reviewed registry entries may be older news.
3. Choose YouTube/Bluesky and optional bounded limits. Defaults are conservative:
   seven days, three videos, ten top-level comments/video and ten Bluesky posts.
   No source or invalid limits disable collection. Limits are maxima, not guarantees.
4. Collect deliberately. There are no automatic provider retries or background
   collection. Inputs lock during a request to prevent conflicting/duplicate jobs.
5. Inspect counts, source availability, the Recharts eligibility breakdown and
   original records. Filter by source, eligibility, review requirement or news/reposts.
   Lists paginate at twelve records. Empty filter views do not erase the batch.
6. Expand quality/source details or collection provenance for complete evidence,
   original fields, source diagnostics, event fingerprint and request metadata.
7. Read each eligible reaction and its context, tick its individual review checkbox,
   then choose Analyze reviewed reactions. English validation runs on the server.
   Positive/Negative labels and subset counts appear separately from collection
   quality; skipped records remain unlabeled with reasons. Changing selection
   clears the previous analysis so stale labels cannot describe a different selection.

Eligibility and human-review requirements remain independent. Eligible candidates
may need review. News relays, mixed content, reposts and uncertain records remain
available. No review flag does not mean a human has reviewed a record. Unknown
source counts stay unknown. Partial/blocked/failed batch responses are rendered
even when the API returns HTTP 429/502/503. The collection donut shows Bluesky-only retained-record eligibility; a separate
opt-in horizontal sentiment chart shows Positive/Negative counts only for the
reviewed, English-validated Bluesky subset, without confidence, consensus or
representativeness claims. YouTube stays available for collection and source
inspection; its records cannot be selected for derived analytics in this client.

Collection waits at most three minutes in the browser; the server may continue
working after a browser timeout/disconnection. The message explicitly explains
this and does not automatically retry. Simple discovery requests time out after
35 seconds. Refresh updates discovery only; it does not spend reaction API quota.

Public text is rendered as text, not HTML. Source links accept HTTP(S) only,
reject credentials and open with noopener/noreferrer. Keyboard tabs, visible focus,
a modal quality guide, reduced motion and narrow-screen layouts are supported.
No collected data is saved to browser local storage, analytics services or a database.

## Build and checks

```powershell
npm run build
npm run preview
npm test
npx playwright install chromium
npm run test:e2e
npm run format:check
```

Build performs strict TypeScript checks and writes `dist/`. Recharts/results load
in a separate chunk after collection. `preview` also proxies local API requests;
it is a local build check, not a production hosting solution. For deployment,
serve the static build and route `/api` and `/health` to FastAPI through the same
origin, or build with a public API base and explicit backend CORS. FastAPI does
not automatically serve this frontend. Public hosting remains out of scope.

Vitest covers response/error handling, non-200 batch preservation, timeouts,
credential-free request bodies, URL/date safety and input limits. Playwright
covers the browser workflows with explicitly synthetic API fixtures in `tests/`.
These fixtures are not used by the application and are not live collection results.
The fixture batch was produced by the existing core with synthetic records.

Optional **live** smoke check (requires both servers, configured YouTube key and
provider quota; does real collection once):

```powershell
npm run test:live
```

This selects a reviewed event, uses the conservative UI defaults, exercises real
FastAPI and both provider adapters, checks filters/mobile overflow and captures
screenshots and actual public records under ignored `outputs/frontend_smoke/`.
It is separate from the repeatable mocked browser suite and never runs as part
of ordinary unit tests. Follow provider retention/data-use rules for local outputs.

See [validation results](../docs/frontend-validation.md) and
[backend setup and contract](../backend/README.md).

## Sentiment review and collection lifetime

The browser holds an opaque `X-Collection-ID` from collection; it submits only that
ID, selected reaction IDs and explicit review confirmation. Original source text and
quality flags cannot be replaced in analysis requests. Even an eligible record with
no automated review flag needs your explicit acknowledgement. Context matches can
be selected after reading their context; original Review required flags remain.

Language checks are conservative heuristics. Source Hindi/Hinglish/non-English hints,
non-Latin scripts, detected non-English text, recognized Romanized Hindi and short
or ambiguous text are skipped. This can reject valid English or miss unfamiliar
code switching. Read the resulting skip reasons; skipped does not mean Negative.

Collections live only in bounded server memory for up to 30 minutes, may be evicted
earlier and disappear on restart. Recollect if the server reports unavailable. A
legacy/missing collection header disables analysis with an explanation. There is
no automatic sentiment run, no bulk mark-all review and no automatic recollection.
Model failure preserves the displayed collection and review selection. Model labels
are sentiment, not agreement/fact verification. Existing artifact/runtime pins apply.

See [sentiment validation and limitations](../docs/sentiment-validation.md).

## Electric Bento design and policy boundary

The light Electric Bento system uses electric violet #5030E5, lime #C8F65D,
charcoal #18181B, lavender #E2D9FF, white cards and a #F4F3F8 canvas. Space Grotesk
headings/numbers and Inter body text are self-hosted through pinned Fontsource
packages. Their OFL notices ship under public/licenses. The lens mark, favicon
and editorial fallback artwork are original SVGs; illustrations are not article
photos. The current API provides neither article imagery nor publication dates,
so cards explicitly say publication time is unavailable.

Desktop navigation collapses; mobile navigation has a keyboard-contained drawer.
Motion handles restrained entry/stagger/counter interactions. Reduced-motion
preferences suppress transforms and chart animation; focus remains visible.

The frontend conservatively limits **derived analytics and prediction requests to
Bluesky**. YouTube collection, original records, quality flags and diagnostics are
still available. YouTube review controls are disabled with an explanation, and the
API client rejects YouTube/mixed-platform analysis selections before sending them.
No backend endpoint, model or API contract was changed. This is a client presentation
boundary, not a server-side policy authorization system or a claim that hosted
analytics have provider approval. Backend enforcement/authorization remains future
work if deployment is requested.

Existing sentiment browser fixtures now explicitly use synthetic Bluesky records
to test the permitted path. New tests cover the inspection-only YouTube path.
The application never imports those fixtures or displays fallback analytics.

See [the redesign report and actual validation](../docs/electric-bento-validation.md)
for modified files, dependencies, screenshots and limitations.
