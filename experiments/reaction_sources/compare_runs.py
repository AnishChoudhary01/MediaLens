"""Write a comparison from saved real runs. No API calls or sentiment inference."""

import json
import statistics
import sys
from collections import Counter
from pathlib import Path

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from experiments.reaction_sources.common import POC_DIR


def load(path):
    return json.loads(path.read_text(encoding="utf-8"))


def main():
    paths = sorted((POC_DIR / "results").glob("*/summary.json"))
    if not paths:
        raise SystemExit("Run actual collection first")
    runs = [(path.parent, load(path)) for path in paths]
    latest_dir, latest = runs[-1]
    records = load(latest_dir / "reactions.json")
    lines = [
        "# MediaLens: actual YouTube / Bluesky feasibility comparison",
        "",
        f"Latest run: `{latest['run_id']}`. Experiment date: {latest['started_at'][:10]} UTC.",
        "",
        "## Outcome",
        "",
        "Both official APIs worked within the configured free-access experiment. YouTube used the local API key; Bluesky search worked without authentication on api.bsky.app. Successful access does not establish that either source provides relevant public opinion for every Indian news story or that a production sentiment use case is policy-approved.",
        "",
        "## Refined run: measured coverage",
        "",
        "Seven-day search/video window; up to five videos with 100 top-level comments each; up to 100 Bluesky posts per headline. YouTube title screening now requires event terms, not just names. All counts below are actual returned/retained records, not desired limits.",
        "",
        "| Topic | YouTube videos / distinct channels | YouTube retrieved / unique | YouTube seconds | Bluesky retrieved / unique | Bluesky seconds |",
        "| --- | --- | --- | ---: | --- | ---: |",
    ]
    for headline in latest["headlines"]:
        yt = next(
            r
            for r in latest["measurements"]
            if r["headline_id"] == headline["id"] and r["platform"] == "youtube"
        )
        bs = next(
            r
            for r in latest["measurements"]
            if r["headline_id"] == headline["id"] and r["platform"] == "bluesky"
        )
        lines.append(
            f"| {headline['id']} | {len(yt.get('videos', []))} / {yt.get('channel_count', 'N/A')} | {yt['reactions_retrieved']} / {yt['unique_reactions']} | {yt['collection_seconds']:.3f} | {bs['reactions_retrieved']} / {bs['unique_reactions']} | {bs['collection_seconds']:.3f} |"
        )
    lines.extend(
        [
            "",
            "The business and entertainment stories each had only one event-matching YouTube video, so the requested minimum of three could not be achieved without weakening relevance. Their selected videos returned empty public comment lists. The other three topics yielded five videos from five channels each. Zero results are successful empty responses, not credential failures.",
            "",
            "## Inputs",
            "",
        ]
    )
    for h in latest["headlines"]:
        lines.append(f"- **{h['id']}**: [{h['title']}]({h['link']}); published {h['published_at']}.")
    lines.extend(
        [
            "",
            "## Broad first run versus refined event matching",
            "",
            "The initial broad entity-based run is retained. Reviewing it showed Javed Akhtar videos about unrelated interviews, poetry, and visa news. The refined query/event gate deliberately reduces that inflated apparent coverage. Changes in other counts also reflect title-ranking/query-result variation; the two sweeps are not a controlled statistical trial.",
            "",
            "| Run | YouTube raw / unique | Bluesky raw / unique | YouTube search calls | YouTube comment calls | Bluesky searches |",
            "| --- | --- | --- | ---: | ---: | ---: |",
        ]
    )
    for directory, run in runs:
        totals = {}
        for platform in ["youtube", "bluesky"]:
            rows = [r for r in run["measurements"] if r["platform"] == platform]
            totals[platform] = (
                sum(r["reactions_retrieved"] or 0 for r in rows),
                sum(r["unique_reactions"] for r in rows),
            )
        q = run["request_summary"]
        lines.append(
            f"| {run['run_id']} | {totals['youtube'][0]} / {totals['youtube'][1]} | {totals['bluesky'][0]} / {totals['bluesky'][1]} | {q['youtube_search_calls']} | {q['youtube_comment_calls']} | {q['bluesky_search_calls']} |"
        )
    lines.extend(
        [
            "",
            "## Topic relevance and qualitative sample",
            "",
            "Automated lexical-match counts below are only a reproducible screening measure, not semantic precision. Short contextual reactions are often relevant despite containing no headline words. Conversely, matching a person's name can select a different event.",
            "",
            "| Topic | YouTube lexical matches / unique | Bluesky lexical matches / unique |",
            "| --- | --- | --- |",
        ]
    )
    for h in latest["headlines"]:
        rows = {r["platform"]: r for r in latest["measurements"] if r["headline_id"] == h["id"]}
        lines.append(
            f"| {h['id']} | {rows['youtube']['lexical_matches']} / {rows['youtube']['unique_reactions']} | {rows['bluesky']['lexical_matches']} / {rows['bluesky']['unique_reactions']} |"
        )
    manual_path = latest_dir / "manual_review.json"
    if manual_path.exists():
        manual = load(manual_path)
        lines.extend(
            [
                "",
                f"An additional **{len(manual['records'])}-record qualitative review** was performed by the assistant, not an independent human annotator. Sampling: {manual['sampling']}",
                "",
                "| Source | Reviewed | Event-related | Context-related | Creator feedback | Uncertain |",
                "| --- | ---: | ---: | ---: | ---: | ---: |",
            ]
        )
        for platform in ["youtube", "bluesky"]:
            subset = [r for r in manual["records"] if r["platform"] == platform]
            counts = Counter(r["assessment"] for r in subset)
            lines.append(
                f"| {platform} | {len(subset)} | {counts['event_related']} | {counts['context_related']} | {counts['creator_feedback']} | {counts['uncertain']} |"
            )
        lines.extend(
            [
                "",
                "This convenience sample cannot estimate population precision. Thirteen of the fifteen reviewed Bluesky records were factual/news restatements; two were uncertain without linked-content validation. Several YouTube comments concerned presenters, editing, or requests for reviews rather than the exact headline. No Positive/Negative or other sentiment labels were assigned. IDs, assessments and notes are in the latest run's manual_review.json.",
            ]
        )
    lines.extend(
        [
            "",
            "## Language distribution: uncertain candidates",
            "",
            "Counts describe deduplicated texts, not users. They are heuristic and have not been validated against a language-labeled dataset.",
            "",
            "| Platform | English | Hindi | Hinglish | Other / uncertain | Short / unknown |",
            "| --- | ---: | ---: | ---: | ---: | ---: |",
        ]
    )
    for platform in ["youtube", "bluesky"]:
        counts = Counter(r["language_label"] for r in records if r["platform"] == platform)
        lines.append(
            f"| {platform} | {counts['English_candidate']} | {counts['Hindi_candidate']} | {counts['Hinglish_candidate']} | {counts['Other_or_uncertain']} | {counts['Unknown_or_short']} |"
        )
    lines.extend(
        [
            "",
            "Observed weaknesses: Romanized Hindi editing feedback was classified Other; stylized Latin product specifications confused langid; Hindi lyrics quoted inside an English news post can trigger Hinglish; Devanagari also occurs in non-Hindi languages. These distributions must not be treated as ground truth or used to claim population coverage.",
            "",
            "## Response time, access, quota and reliability",
            "",
        ]
    )
    for platform in ["youtube", "bluesky"]:
        rows = [r for r in latest["measurements"] if r["platform"] == platform]
        seconds = [r["collection_seconds"] for r in rows]
        lines.append(
            f"- **{platform}**: mean {statistics.mean(seconds):.3f}s per headline; range {min(seconds):.3f}–{max(seconds):.3f}s. These include API collection only, not separate local language-processing time; no performance SLA is inferred."
        )
    totals = Counter()
    for _, run in runs:
        totals.update(
            {
                k: v
                for k, v in run["request_summary"].items()
                if isinstance(v, int) and not isinstance(v, bool)
            }
        )
    lines.extend(
        [
            "",
            f"Saved sweeps recorded **{totals['http_attempts']} HTTP attempts, {totals['http_successes']} HTTP successes**: {totals['youtube_search_calls']} YouTube search calls, {totals['youtube_comment_calls']} YouTube comment calls, {totals['bluesky_search_calls']} Bluesky searches, and {totals['bluesky_probe_calls']} public-search probes. Two earlier exploratory Bluesky probes (one 403, one 200) are additional and excluded from saved-sweep counters. TOI input collection is separate.",
            "",
            "The only HTTP errors in the saved sweeps were expected 403 responses from public.api.bsky.app during access verification. The alternate documented official host, api.bsky.app, worked without login. No app password was needed. No rate-limit, invalid-key, quota-exhaustion, disabled-comment or network-timeout failure occurred during these sweeps; those handlers are implemented but those live failure paths remain unverified. No attempt was made to force quota exhaustion or fabricate an API error.",
            "",
            f"Using the currently documented December 3, 2026 quota schedule gives an estimate of {totals['youtube_search_calls']} search-bucket units and {totals['youtube_comment_calls']} general comment units across saved sweeps. These are request-based estimates, **not confirmed actual quota debits or remaining balance**; inspect Google Cloud Console. No rate-limit balance was inferred when response headers were absent. No paid access, billing changes, scraping providers, browser automation, or unofficial X access were used.",
            "",
            "## Recommendation",
            "",
            "1. **YouTube: technically feasible, conditional integration candidate.** It produced substantial discussion for chess and a device launch, but little or no commentary for other fresh stories. Require event-specific video matching, creator-feedback handling, minimum-data reporting, and an explicit source label. Do not count every keyword-matched comment as a reaction to the article. Resolve YouTube policy restrictions on cross-owner aggregation/derived analytics before building a public sentiment dashboard.",
            "2. **Bluesky: feasible as an optional complementary source.** Public search worked in this run with no authentication, but coverage varied sharply by topic and many records were news broadcasts. Retain source URLs and distinguish article sharing from reactions. Recheck access periodically rather than assuming cached-public search works everywhere.",
            "3. **Neither platform is an unconditional replacement for representative public opinion.** Continue independent validation across more days/topics before integration. Empty/insufficient data must be a legitimate application state. No main application integration is recommended until relevance and policy gates are resolved.",
            "",
            "## Artifacts, retention and verification",
            "",
            f"Latest detailed files: `{latest_dir.name}/summary.json`, `requests.json`, `reactions.json`, `review_sample.json`, `manual_review.json`, and `comparison_report.md`. The first run remains in `{runs[0][0].name}/`. Independent source scripts/configuration are one directory above.",
            "",
            f"Earliest delete/refresh deadline among these saved runs: **{min(run['delete_or_refresh_by'] for _, run in runs)}**. Also delete/refresh candidate snapshots, the combined report and derived annotations by that deadline. Local outputs are Git-ignored; no automatic cleanup is claimed. Do not publish raw text. No author profiles or audiovisual files were downloaded.",
            "",
            "Offline processing tests use explicitly labeled unit examples, not fake API responses. Actual experimental counts come only from saved live requests. See README.md for configuration, schema, language/relevance caveats, and setup instructions.",
            "",
            "## Official references",
            "",
            "- [YouTube public comments](https://developers.google.com/youtube/data/reference/rest/v3/commentThreads/list)",
            "- [YouTube current quota schedule](https://developers.google.com/youtube/data/determine_quota_cost)",
            "- [YouTube developer/storage policies](https://developers.google.com/youtube/terms/developer-policies)",
            "- [YouTube derived-metric guidance](https://developers.google.com/youtube/terms/developer-policies-guide)",
            "- [Official Bluesky API hosts and limits](https://bsky.network/docs/rate-limits/)",
            "- [Legitimate Bluesky app-password sessions](https://bsky.network/docs/bluesky-api/)",
            "",
        ]
    )
    destination = POC_DIR / "results/COMPARISON_REPORT.md"
    destination.write_text("\n".join(lines), encoding="utf-8")
    print(destination)


if __name__ == "__main__":
    main()
