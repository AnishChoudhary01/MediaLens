# Review-gated sentiment: implementation and validation

11 December 2026, Asia/Kolkata. The existing sentiment-v1 TF-IDF/LinearSVC model
is connected to FastAPI and React. No training, artifact changes, commits or pushes
were performed by this implementation.

## Resulting workflow

Collect news reactions as before. The unchanged schema-v2 batch comes with an
opaque X-Collection-ID header. The React results view offers an individual review
checkbox only on eligible candidates. Reading the reaction/context and explicitly
selecting that checkbox is required even when the automated needs_review flag is
false. Choosing Analyze reviewed reactions submits IDs and review confirmation,
never replacement text, flags or model paths.

FastAPI resolves those IDs against the original server-side collection. Noneligible
and unselected records are excluded. Reviewed eligible records undergo conservative
English validation; only accepted originals reach the existing predictor, in chunks
of at most 100. Every record remains in the returned original batch. Separate
outcomes contain Positive/Negative or null sentiment plus a skip reason, review
acknowledgement/time and English validation state. Source/quality/language flags
are not cleared or replaced by a prediction or review.

The UI shows subset totals, a separate sentiment chart, per-record labels or skip
reasons, and model/policy provenance. Changing the selection clears old analysis;
duplicate requests are blocked while processing. Model errors retain the original
collection and review selection. No unchecked records are automatically reviewed,
no bulk mark-all is added and no sentiment is automatically inferred on collection.

## Architecture and contracts

- `src/sentiment_analysis.py`: UI/framework-independent policy, skip reasons,
  synchronized English validation/inference, chunking and strict binary output checks.
- `backend/app/collections.py`: thread-safe, copy-isolated original JSON snapshots,
  random 32-character capability IDs, 30-minute expiry, at most 20 collections and
  20 MB serialized data. Expired snapshots are pruned on access; no durable storage.
- Existing reaction router: preserves body contract and adds X-Collection-ID header.
- `backend/app/routers/sentiment.py`: POST /api/v1/sentiment/analyze with strict
  request/response schemas. Foreign IDs and forged body fields cannot replace
  original records. There is no unrestricted text-prediction endpoint.
- Runtime composition injects the store/analyzer for tests. Inference is lazy;
  source discovery/collection does not require the ML model to load successfully.
- React API/client/types/results integrate the opaque ID, review action, binary
  response checks, skipped outcomes and unchanged collection flags.

HTTP outcomes: 200 with ok or insufficient_data; 422 for invalid/unconfirmed/foreign
selection; 404 collection_unavailable for expired/evicted/missing snapshots;
503 model_unavailable for artifact/runtime/inference failure. A failed multi-chunk
request returns no partial predictions. No accepted records means no model call.
Readiness continues to describe source/profile configuration, not model readiness.
Separate-origin CORS exposes X-Collection-ID and X-Request-ID.

## Language policy and meaning of review

The model's existing validate_text checks nonempty/length/meaningful content,
non-Latin script and langid English detection. The analysis adapter additionally
abstains on non-English/conflicting source hints, fewer than four cleaned words
and recognized Romanized Hindi cues. Known Hindi, obvious Hinglish, other languages,
malformed text and ambiguous short records are skipped, not assigned Negative.
Original language evidence remains intact; validation results are separate.

Language detection and cue lists are heuristic. Some valid English can be rejected
and unfamiliar code switching can pass. Accepted means accepted by this versioned
policy, not a linguistic certainty guarantee. Review acknowledgement is an operator
assertion for that request, not an authenticated human identity, durable editorial
audit or proof of author intent. Eligible context matches may be selected after
reviewing their context while the original needs_review=true remains visible.

## Actual test results

| Check | Actual result |
| --- | --- |
| Full Python suite | 262 passed, 18 warnings, 80.06 seconds |
| New sentiment/store/API Python cases | 34 passed, included in full suite |
| Frontend unit tests | 31 passed |
| Chromium browser workflows | 17 passed |
| Production-preview sentiment browser cases | Four passed, 18.0 seconds |
| Strict TypeScript + Vite production build | Passed |
| Ruff and Prettier format check | All checks passed |
| pip dependency check | No broken requirements |

The existing 18 Python warnings are Matplotlib/Pyparsing/noninteractive notebook
notices plus Starlette's httpx TestClient deprecation. Browser tooling emits a
NO_COLOR/FORCE_COLOR notice. These did not cause failures.

New Python coverage includes real artifact inference, Positive and Negative output,
review/eligibility/language exclusions, exact original-batch preservation, chunking
at 100, unsupported model labels/output order failures, safe model-unavailable
handling (including an actually missing configured artifact path), malformed/unconfirmed/forged requests, platform-specific identity checks,
collection expiry/size/capacity/copy isolation/concurrency and CORS header exposure.
The real-model test predicted Positive for “I love this wonderful news” and Negative
for “I hate this awful news”; Hindi/Hinglish/Spanish/short/source-conflicting synthetic
records remained unlabeled. Synthetic source fixtures are explicitly test data.

Frontend checks cover ID-only requests, missing-quality/binary/review response
rejection, model errors, no automatic review, unchanged flags alongside labels,
selection-change invalidation, language exclusion/insufficient-data states, mobile
layout and prior collection workflows. Mocked browser cases are separate from the
actual live experiment below. Production-preview checks exercise the built results
chunk and sentiment chart. No Firefox/WebKit suite was run.

## Actual live browser-to-provider-to-model check

A real Chromium page used the Vite proxy and FastAPI to collect the reviewed chess
event “Gukesh loses crown, but not without a fight: How Sindarov survived 69-move
test”. No collection or prediction response was mocked.

| Measurement | Actual result |
| --- | --- |
| YouTube / Bluesky returned | 10 comments / 10 posts |
| Returned / retained nonempty | 20 / 19; one empty record removed |
| Eligible candidates | Two |
| Candidates explicitly selected after inspection | One |
| Analyzed | One |
| Positive / Negative | 1 / 0 |
| Skipped | 18: 17 not_eligible, one not_reviewed |
| Original batch / quality flags | Exactly unchanged |
| Browser runtime errors / 390px overflow | None / none |

For this test the agent read both candidates' original text, video context and
quality evidence, selected the explicitly Gukesh-directed English message, and
left the pronoun-only candidate unselected because its reference was less explicit.
This was an agent's test review, not a claim that the end user or an authenticated
human approved it. The selected record's needs_review=true flag stayed unchanged.
The bundled model returned Positive. No Negative live result was invented to fill
a chart. Negative output was verified separately with actual model execution in
the synthetic English regression case.

Local actual outputs under ignored
`outputs/sentiment_smoke/2026-12-11T13-40-09.915Z/` include the original batch,
review candidates/selection/notes, complete analysis, summary and desktop/mobile
screenshots. Screenshots were visually inspected. These are one bounded integration
snapshot, not an accuracy benchmark or representative public-opinion measurement.
No model accuracy claim, confidence estimate or Neutral label was introduced.

## Remaining operational limits

Use one backend worker: snapshot storage is worker-local and restarts lose IDs.
Multiple-worker/public hosting needs shared storage or sticky routing plus the
existing deferred authentication/aggregate-quota controls. Snapshots can be evicted
before 30 minutes; an oversized batch receives no analysis ID but collection still
returns normally. Browser reload does not persist review state. These are explicit
local-phase limits, not a new durable review-management system.

Only the existing artifact/runtime checks are used; model domain/accuracy and
English/code-switching limitations remain. Provider access and news extraction
limitations remain unchanged. No retraining or model-generation commands were run.
The original preprocessing/predictor, model files, Streamlit reference and existing
source adapters were preserved. Hash checks confirmed all 19 protected baseline
files were unchanged; HEAD is unchanged and nothing is staged. A credential-value
scan passed across 29 changed/new source, build and live JSON artifacts. Both the
actual analysis DTO and its nested batch JSON schema validated successfully. Existing uncommitted frontend work was retained.

See [backend contract](../backend/README.md) and [frontend usage](../frontend/README.md).
