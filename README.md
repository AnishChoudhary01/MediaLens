# MediaLens

MediaLens collects Times of India news and related X reactions, then applies the
existing **binary English sentiment** model. Results are **Positive** or
**Negative**. They do not measure agreement, truth, or representative public opinion.

Phase 1 stabilizes reusable Python modules. The Streamlit app remains a temporary
reference. React/Vite/Tailwind/Recharts and FastAPI are planned, not implemented.

## Reproducible setup

Use **64-bit Python 3.12**. The complete hash-locked environment was resolved and
tested on Windows. Do not reuse the old `.venv`, which has incompatible/missing packages.

```powershell
py -3.12 -m venv .venv-stabilization
.\.venv-stabilization\Scripts\python -m pip install --require-hashes -r requirements.txt
.\.venv-stabilization\Scripts\python -m pip install --no-deps --no-build-isolation -e .
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
.\.venv-stabilization\Scripts\python -m pytest -q
.\.venv-stabilization\Scripts\python -m ruff check src tests
```

`requirements-core.in` lists the pinned direct dependencies for standalone core
use. `requirements.in` adds the reference UI, notebooks, report tools, and tests.
`requirements.txt` locks all transitive packages and distribution hashes. To update
the lock deliberately, use a separate tooling environment with `pip-tools==7.5.1`
and run `python -m piptools compile --generate-hashes --allow-unsafe --strip-extras
--no-emit-index-url --no-emit-trusted-host --output-file=requirements.txt requirements.in`.
Revalidate the environment and model before accepting dependency updates. The
current artifact's sklearn/numpy/scipy/joblib versions must remain compatible.

Editable installation makes `src` importable from other working directories.
Keep this source checkout available: models and configuration are resolved from
it. A standalone wheel deployment is not provided in this phase.

## Configuration and model artifacts

See [.env.example](.env.example). Real `.env` files are ignored; the example is
trackable. Process variables override the root `.env`. Environment values are
not interpolated, and credentials are excluded from settings representations.

| Variable | Default / requirement |
| --- | --- |
| `X_BEARER_TOKEN` | Required only for live X collection; account must have recent-search access |
| `MEDIALENS_REQUEST_TIMEOUT` | 15 seconds per request, maximum 120 |
| `MEDIALENS_MODEL_DIR` | `models/sentiment-v1` |
| `MEDIALENS_DATA_DIR` | `data` |
| `MEDIALENS_OUTPUT_DIR` | `outputs` |

Relative configured paths resolve against this checkout, not the shell directory.
No credentials are needed for offline prediction, unit tests, or TOI news collection.
Do not enable HTTP/Tweepy debug logging in deployments: third-party debug logs can
include authorization headers. Public core error messages never echo upstream bodies.

The existing model and vectorizer are copied **unchanged** into
[`models/sentiment-v1`](models/sentiment-v1), explicitly allowed by `.gitignore`.
Include these files when the changes are eventually committed. They total about
46 MB; inference requires no training CSV, model download, or retraining.
The manifest records SHA-256 values, binary labels, runtime versions, and existing
validation metrics. Loading is lazy and validates versions, checksums, classes,
and feature compatibility before prediction. Missing/corrupted artifacts produce
an actionable `ModelError` rather than failing module import.

Only load trusted artifacts: joblib/pickle can execute code. Checksums detect
accidental corruption; a manifest stored alongside a file is not a digital signature.
`outputs/model` is retained as legacy generated output and is no longer the default
inference location. The source model uses Sentiment140 negative/positive tweets;
neutral classification is not supported. No model was retrained in this phase.

## Core use and validation

```python
from src.fetch_news import fetch_top_news
from src.fetch_tweets import fetch_tweets
from src.predict_sentiment import predict_sentiment

articles = fetch_top_news("india", limit=5)
results = predict_sentiment(["I love this wonderful news", "I hate this awful news"])
# Live credentials required only for this call:
# reactions = fetch_tweets(articles[0]["title"], count=50)
```

The core has no Streamlit imports, UI rendering, import-time model I/O, or batch
side effects. Errors derive from `MediaLensError` and carry stable `code` values.
News returns `list[{title, link}]`; reactions return a `text` DataFrame; prediction
returns a `text, sentiment` DataFrame. Collectors support injected transport/client
objects for deterministic tests and future adapters.

Prediction accepts a list/tuple of **1–100** nonempty English strings, each at most
**10,000 characters**. Validation rejects malformed values, symbol/link-only text,
non-Latin scripts, and non-English language detections. Language detection is local
and heuristic; very short English text can be rejected and some ambiguous text can
be misidentified. Mixed-script input is rejected. No external language service or
NLTK corpus download is needed. Cleaning for valid inputs preserves the original
training transformation. A bad item rejects the batch with its index; it is never
silently labeled Positive. Predictions are sentiment labels without calibrated
probabilities, and the underlying classifier's known accuracy limitations remain.

TOI requests have timeouts and status checks; redirects remain on the exact allowed
host. Article parsing handles relative URLs, strips tracking query/fragment data,
deduplicates articles, and rejects scorecards, navigation, and lookalike domains.
Site HTML can still change. X search uses grouped topic terms, retains useful short
acronyms, excludes retweets, and requests English results. Counts are 1–100; requests
below the provider's minimum fetch ten and return only the requested count. There
is no pagination, retry loop, or automatic wait for quotas. Search relevance is
best effort; stricter multi-term queries may return fewer results.

## Reference application and offline tools

```powershell
.\.venv-stabilization\Scripts\python -m streamlit run app/streamlit_app.py
.\.venv-stabilization\Scripts\python -m src.test_model --tweets data/tweets/my_collected_tweets.csv --news data/news/example/all_news.csv
.\.venv-stabilization\Scripts\python -m src.visualize_results
```

Streamlit changes are limited to core compatibility, honest labels, and presenting
core errors. Its session state, chart styling, and caching are intentionally deferred.

Batch processing requires `text` for tweets and `title` for news, rejects missing or
invalid content, chunks inference at 100 records, and validates each input file
before writing its output. Pass `--output-dir` to isolate generated files. Without
arguments, existing default inputs are discovered; the most recently modified news
CSV is selected deterministically. Missing inputs produce a clean CLI error.
The plot tool requires both prediction CSVs and accepts binary labels only.

Notebooks use the configured dataset directory. The EDA word-cloud column is now
initialized. Both notebooks have cleared stale outputs. Regional news uses shared
HTTP, URL, article, and timestamp helpers. Timestamps are timezone-aware; dates
without an offset are interpreted as IST, and slash dates are day-first.

The original dataset and generated documents remain local/ignored. Downloading
Sentiment140 is only needed for EDA or explicit future training. `python -m
src.train_model` remains an explicit training tool and writes to `outputs`, not
the bundled inference directory. It was **not run** during this stabilization.

See [the Phase 2 backend status](docs/phase-2-backend.md).

The FastAPI news and YouTube/Bluesky reaction backend is implemented independently
of Streamlit. See [backend setup and endpoints](backend/README.md) and
[reaction quality interpretation](docs/reaction-sources.md). The React/Vite/Tailwind/Recharts frontend is now available; see
[frontend setup and workflows](frontend/README.md).


Review-gated sentiment is now connected to FastAPI and React. Inspect each eligible
reaction and its context, select its review checkbox, then analyze the selected
English subset. The unchanged model returns Positive/Negative; skipped records and
all source/quality flags remain visible. See [the sentiment contract and validation](docs/sentiment-validation.md).
