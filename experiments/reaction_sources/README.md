# Independent YouTube / Bluesky collection feasibility

This directory is a standalone CPU-only experiment. It does not modify the core,
load the sentiment model, classify sentiment, retrain anything, or integrate an
API into Streamlit. It uses official HTTP APIs through Requests, not scraping or
browser automation. The only imported application code is the existing read-only
TOI headline/timestamp collector used to obtain experiment inputs.

## Setup and credentials

The existing `.venv-stabilization` already contains the required packages. For a
separate Python 3.12 environment, install this directory's `requirements.txt`.
It lists Requests, python-dotenv, langid, numpy, and BeautifulSoup; no GPU or large
sentiment/transformer package is used. `langid` is only a local language-identification
heuristic. Use the main hash-locked environment to reproduce the tested versions
of all transitive dependencies. Pytest is needed only for offline unit tests.

Add entries from this directory's [.env.example](.env.example) to the **existing
repository-root `.env`**. Do not overwrite existing settings or put real secrets
in the example. Process variables take precedence over the file; interpolation
is disabled. No keys, passwords, request headers/bodies, session tokens, or full
key-bearing request URLs are persisted in experimental output.

YouTube setup:

1. Create/select a project in [Google Cloud Console](https://console.cloud.google.com/).
2. Enable **YouTube Data API v3**.
3. Create an API key and restrict it to YouTube Data API v3; use an appropriate
   application restriction for your execution environment.
4. Set `YOUTUBE_API_KEY` in the root `.env`. Do not share the key in chat.
5. Use the project's free API quota. This code does not enable billing, buy quota,
   or call any paid scraping service. It stops on credential/quota failures.

Observed Bluesky access in the actual experiment:

- `https://public.api.bsky.app/xrpc/app.bsky.feed.searchPosts`: HTTP 403.
- `https://api.bsky.app/xrpc/app.bsky.feed.searchPosts`: HTTP 200 without login.
- These are both [official Bluesky API hosts](https://bsky.network/docs/rate-limits/).
  The collectors probe them explicitly; no private or unofficial endpoint is used.
- If both stop allowing public search, pause and request legitimate credentials.
  A free Bluesky account can create a revocable **app password** at
  [App Passwords](https://bsky.app/settings/app-passwords). Configure
  `BLUESKY_HANDLE` and `BLUESKY_APP_PASSWORD`, then explicitly pass `--bluesky-auth`.
  Never use the account's main password. The supported authenticated path is an
  official `com.atproto.server.createSession` request to `bsky.social`, followed
  by authenticated search proxied through that PDS. This optional path is for
  bsky.social-hosted accounts and was **not live-tested**, because public search
  worked. Access JWTs remain in memory and are not saved.

## Execution

From the repository root:

```powershell
# Verify five real, recent article inputs through the existing TOI pipeline.
.\.venv-stabilization\Scripts\python experiments/reaction_sources/select_headlines.py

# Same headline file and seven-day window for both sources.
.\.venv-stabilization\Scripts\python experiments/reaction_sources/run_experiment.py --platform both

# Independent single-headline collectors using the same runner:
.\.venv-stabilization\Scripts\python experiments/reaction_sources/run_experiment.py --platform youtube --headline "Your news headline"
.\.venv-stabilization\Scripts\python experiments/reaction_sources/run_experiment.py --platform bluesky --headline "Your news headline"

# Build the combined report for the saved two-platform, five-headline experiment.
.\.venv-stabilization\Scripts\python experiments/reaction_sources/compare_runs.py

# Offline processing examples only; not fabricated API responses or live results.
.\.venv-stabilization\Scripts\python -m pytest -q experiments/reaction_sources/test_processing.py
```

`--days` is 1–30, default 7. YouTube uses 3–5 selected videos, default 5, and
1–100 public top-level comments per video, default 100. Bluesky returns up to 100
post records per headline. The run is capped at five headlines. Finite timeouts,
bounded query variants and no automatic retries keep requests limited. There is
no language filter at retrieval: Hindi, English, Hinglish and other text remain
available for quality assessment.

`headlines.json` freezes actual titles, source URLs, publication times, selection
criteria, annotated entity/event terms, and English/Hindi query variants. Its
selection script fails rather than inventing a story or unverified publication
date if the chosen topic moves out of the current news listing. The candidates
are saved locally under ignored `results/` for audit.

For custom input, queries are generated from headline words. The five-headline
experiment also uses documented manual entity phrases and Hindi aliases. This
is not an independently benchmarked NLP query extractor. A first run used broader
entity matching; a second run adds headline-specific event terms to YouTube video
titles. Both runs are preserved rather than overwriting inconvenient results.

## Collection and quality methodology

YouTube searches public videos using `search.list`, a recent-publication cutoff,
region IN and relevance ordering. It screens title words/entity anchors, then
requires at least one configured event term when present. It prefers different
channels before filling from repeated channels, and reports candidate/channel
counts and any shortfall. Relevance is not inferred from channel diversity alone.
It fetches one page of up to 100 published top-level comments per selected video,
ordered by relevance. No replies, audio/video downloads, or author profiles are
collected. Disabled comments, empty lists and failed requests are recorded
separately. Comments may discuss a presenter, older incident or different issue.

Bluesky uses official `searchPosts`, latest ordering, a seven-day `since` cutoff,
and bounded pagination/query variants up to 100 returned records. It preserves
text, timestamps, post URLs, and available likes/replies/reposts/quotes. Search
matches may come from linked/embed content, so a returned post need not repeat
headline keywords. Many retrieved records can be news broadcasts, not opinions.

Common schema (`Reaction` in `common.py`):

| Field | Meaning |
| --- | --- |
| `platform`, `reaction_id`, `headline_id` | Source and stable association with the input |
| `original_text`, `created_at`, `collected_at` | Exact returned text and provenance times |
| `likes`, `replies`, `reposts`, `quotes` | Available source metrics; unavailable fields are null |
| `source_url`, `context_url` | Comment/post URL and video/article context |
| `context_title`, `channel_name`, `query` | Retrieval context; channel name only for YouTube |
| `language_label`, `language_evidence` | Uncertain text-language assessment and evidence |
| `relevance`, `flags` | Lexical evidence and possible off-topic/promotion/news-relay flags |

Empty records and duplicate IDs or normalized texts are removed within each
platform/headline. Normalization uses Unicode NFKC, case folding and whitespace
collapse; the original text is retained unchanged. Engagement fields are not
combined across creators. Low relevance/spam flags are retained for inspection,
not silently treated as proven spam or discarded. The lexical screening score
is bounded 0–1 and is **not semantic precision or a probability**.

Language bins distinguish English/Hindi/Hinglish **candidates**, short/unknown
text, and other/uncertain text. Script and Romanized-Hindi lexicon checks precede
langid. Devanagari can be Marathi/Nepali, and short Latin words can be ambiguous;
both false positives and false negatives remain. This assesses text, not authors'
language identity, location, religion or political affiliation.

## Actual outputs and accounting

Each run creates a unique ignored `results/<UTC-run-id>/` directory:

- `summary.json`: all headline/platform measurements, video/channel details,
  query/window choices, errors and credential-presence booleans.
- `requests.json`: sanitized request timing, endpoint, response status and available
  rate-limit headers. Failed public-access probes are included.
- `reactions.json`: deduplicated local records in the common schema.
- `review_sample.json`: up to ten actual records per platform/headline, spread
  deterministically across returned order; not a random population sample.
- `comparison_report.md`: per-run result table and explicit limitations.

`LATEST_RUN.txt` points to the latest run. Report API/network time separately
from local processing. Empty successful results are zero; blocked requests are
N/A. Count actual requests instead of assuming quota consumption from returned
reaction counts. [The current official quota schedule](https://developers.google.com/youtube/data/determine_quota_cost)
documents a separate search bucket and general comment-request quota. Estimates
in this experiment use that December 3, 2026 schedule, but no code reads the
project's quota console, so actual debits/remaining quota are **not verified**.
If an older allocation still applies to a project, confirm its effective limits
in Cloud Console. Additional unauthenticated discovery probes preceding the saved
runs are documented separately in the overall comparison.

## Data-use and integration limits

Keep API-derived text/metadata local and ignored by Git. Each run records a
**seven-day delete-or-refresh deadline**, below YouTube's stated maximum storage
window for limited non-authorized data. Delete/refresh result files and candidate
snapshots by that deadline; the metadata is a deadline notice, **not an automated
deletion service**. Do not publish the raw dataset or preserve deleted content.
No videos/audio or author profile records are downloaded.

Technical API access is only one integration gate. [YouTube's policies](https://developers.google.com/youtube/terms/developer-policies)
also restrict cross-owner aggregation and derived metrics; its
[policy guidance](https://developers.google.com/youtube/terms/developer-policies-guide)
discusses additional analytics permissions. This is an internal collection/quality
feasibility experiment, not approval for a public cross-channel sentiment product.
Obtain clarification or the required approval before integrating such analytics.
No sentiment scores are produced here. Bluesky access and deletion/display policies
also need a product-specific review before integration.
