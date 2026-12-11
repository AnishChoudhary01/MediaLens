# Prepared reaction-source integration boundary

This phase adds `src.reactions`, a synchronous, UI-independent collection and
quality service. It does not wire anything into Streamlit, build a frontend or
FastAPI server, or change/train/run the sentiment classifier. Existing X and
sentiment entry points remain available. No new dependencies are required.

## Using the prepared service

```python
import json
from pathlib import Path
from src.reactions import EventProfile, ReactionService

# Illustrative integration: reviewed profiles live on the server, not in the browser.
profiles = json.loads(Path("experiments/reaction_quality/profiles.json").read_text(encoding="utf-8"))
profile = EventProfile.from_dict(profiles[0])

with ReactionService() as service:
    batch = service.collect(profile, sources=("youtube", "bluesky"))
    payload = batch.to_dict()             # schema_version 2.0
    candidates = batch.reaction_candidates
```

Load `.env` credentials server-side using `SourceSettings.from_env()`. Process
variables override the root file. Settings representations exclude secrets.
`YOUTUBE_API_KEY` is optional unless YouTube is requested. Bluesky currently uses
official public search; if access changes, its adapter also exposes explicit
app-password authentication against bsky.social-hosted accounts. It never logs in
just because a password happens to exist in the environment. Authentication is
not required in the validated public-search workflow.

Instantiate a service per bounded collection job; it is not a shared concurrent
singleton. It owns/closes its internally created Requests session. Injected
transports remain caller-owned. Defaults are seven days, five YouTube videos,
100 top-level comments per video, 100 Bluesky records, a 20-second per-request
timeout and an 80-request job budget. Timeouts, quotas and rate limits produce
sanitized source diagnostics. No automatic waiting/retry loops, billing changes,
unofficial endpoints, arbitrary external URL fetches, or paid services are used.

## Event profiles and matching

An `EventProfile` contains ID/title/article URL, grouped entity aliases, required
event-detail groups, reviewed query variants, optional conflict topics, contextual
vocabulary and a version. Every entity group counts once, even when several
spelling/language aliases occur. Matching preserves digits/model variants,
normalizes Unicode and punctuation, and uses phrase boundaries. The required
entity count and **all** event groups must match; a celebrity name alone is not
an event. Conflicting topics and explicit topic shifts reject or abstain.

The five validation profiles include English/Hindi aliases, exact product
variants, location restrictions, young-audience concepts and a championship
**outcome** restriction. Pre-match analysis does not automatically satisfy a
headline about the completed result. Timestamp/window checks are independent of
text matching. Profile fingerprints and rule versions make results auditable.

Reviewed profiles are deliberately required for precise matching. Arbitrary
headline-to-event extraction/NER is not implemented or silently approximated.
The future backend must obtain/generate/review the profile server-side or return
`event_profile_required`; it must not claim complete generic-headline readiness.

Evidence sources are separate:

- A YouTube comment may inherit an event match from its actual selected video
  title. Long comments with neither entities nor reviewed topic vocabulary abstain.
- Bluesky uses only actual external-card titles, link facets, quoted-post content
  or an exact article URL. The requested headline is never copied into evidence.
- Quoted/embedded content establishes context but never becomes the sharing
  author's opinion. Missing/blocked/deleted quote views supply no text evidence.
- URLs are compared canonically, retaining identity query parameters and removing
  tracking parameters. They are not fetched for validation.

`event_match`, `context_match`, `related_entity`, `off_topic` and `uncertain` are
rule outcomes, not semantic confidence scores. Matching video titles/aliases can
still miss sarcasm, comparison, context shifts, other languages or a different
event involving the same participants.

## News sharing versus reaction candidates

Every retained original text remains available. The content buckets are:

| Bucket | Treatment |
| --- | --- |
| `reaction_candidate` | Authored commentary/question/evaluation cues; potentially eligible |
| `news_relay` | Headline copies, attributed reporting, factual news sharing or news engagement prompts |
| `mixed_news_and_reaction` | News and authored commentary together; review rather than silently classifying the whole text |
| `creator_feedback` | Editing, commentary, coverage, channel/review requests, generic creator engagement |
| `personal_request` | Personal purchase/giveaway-item requests, separate from event reaction |
| `promotion` | Obvious solicitation/promotion cues, retained for inspection |
| `repost` | Explicit native repost metadata only; an engagement `repostCount` never proves the record is a repost |
| `uncertain` | Insufficient evidence, ambiguous courtesy replies or other abstentions |

Links alone are not news reposts: an authored opinion about a verified linked
event can remain a candidate. Conversely, a quoted speaker's “I think” or a news
headline question does not prove the sharing author expressed an opinion.
Short unattributed thanks and generic “share your thoughts” prompts are guarded.
Context-inherited candidates are flagged `needs_review`; that flag is not the
same as exclusion. No person/account identity or political affiliation is inferred.

`eligible_reaction` requires event/context relevance **and** `reaction_candidate`.
It is a conservative selection, not verified human intent. Genuine reactions
without recognized cues can be missed. The rules perform no Positive/Negative
classification and provide no probabilities. A language-diverse independent
human-labeled benchmark is still needed before treating them as reliable production
classification. The earlier 28 assistant-reviewed examples are development data.

## Contract and source status

See [reaction-batch.schema.json](reaction-batch.schema.json) for the JSON contract.
`schema_version` is `2.0`; current rules are `event-quality-v2`.

- `records` includes every unique nonempty record, original text, source links,
  available engagement, actual provider context, and explainable `quality` evidence.
- `sources` distinguishes empty success, partial errors, missing credentials,
  access failures and rate/quota failures. Unavailable source counts are null.
- `counts.returned` is null when a requested source is unavailable;
  `observed_returned` reports the known subset. `coverage_complete` prevents
  partial results from being represented as full coverage.
- Count retrieved records, unique records, news relays and eligible candidates
  separately. Do not call raw news-post counts “public reactions.”
- Batch status is `ok`, `empty`, `insufficient_reactions`, `partial`, `blocked` or
  `failed`. A news-only collection is `insufficient_reactions`.
- `requests` contains sanitized endpoint/status/timing data, not secrets or full
  key-bearing URLs. Request counts are not verified billing-console quota debits.

For future sentiment integration, select eligible candidates first and explicitly
respect `needs_review`. Context-inherited candidates are not automatically
verified opinions; the recommended public-analytics default is to hold flagged
records for review rather than silently ingesting them. Then apply
the existing model's English validation separately. Collection eligibility does
not establish language/model compatibility. Mixed, uncertain, creator-feedback
and relay buckets must not silently feed the current classifier. Do not invoke
prediction on an empty candidate list or claim population-representative opinion.

## Validation and lifecycle

`experiments/reaction_quality/validate_quality.py` replays the original real dataset
and optionally runs a bounded fresh collection. `--replay-live` reprocesses a saved
`live_batches.json` without any additional network requests. Earlier draft-rule
results are retained, including cases that motivated fixes. Report replayed source
calls as historical evidence rather than new API activity.

Validation outputs are under ignored `outputs/reaction_quality/`; no raw text is
published or committed. Reprocessing never extends source-data retention: the
earliest applicable delete/refresh deadline is carried forward. No audiovisual
content or author profile fields are downloaded. Provider-specific storage,
cross-owner aggregation and derived-analytics permissions remain production
integration gates; API accessibility alone does not approve a sentiment product.

The prepared service and contract can now be consumed by a future FastAPI adapter
without frontend dependencies. Deployment still needs event-profile generation,
policy clearance, independent quality evaluation, and later HTTP/UX integration.
