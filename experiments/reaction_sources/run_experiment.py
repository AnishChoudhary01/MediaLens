"""Run independent, real official API requests; never imports sentiment or model code."""

import argparse
import json
import sys
import time
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from experiments.reaction_sources.bluesky import BlueskyCollector
from experiments.reaction_sources.common import (
    APIError,
    POC_DIR,
    Transport,
    clean_records,
    config,
    queries_for,
    utc_now,
    write_json,
)
from experiments.reaction_sources.youtube import YouTubeCollector


def make_report(run):
    lines = [
        "# Reaction-source feasibility: actual experiment",
        "",
        f"Run: `{run['run_id']}`. Collected: {run['started_at']}.",
        "",
        "Independent proof of concept. No application integration, sentiment classification, sentiment-model loading, or training.",
        "",
        "## Actual per-headline results",
        "",
        "| Platform | Category | Status | Retrieved | Unique nonempty | Collection seconds | HTTP calls | Lexical matches / unique | Language candidates |",
        "| --- | --- | --- | ---: | ---: | ---: | ---: | --- | --- |",
    ]
    for row in run["measurements"]:
        measured = row["reactions_retrieved"] is not None
        counts = row.get("language_distribution", {})
        lines.append(
            f"| {row['platform']} | {row['headline_id']} | {row['status']} | {row['reactions_retrieved'] if measured else 'N/A'} | {row['unique_reactions'] if measured else 'N/A'} | {row['collection_seconds'] if measured else 'N/A'} | {row['http_calls']} | {row.get('lexical_matches', 0)}/{row['unique_reactions']} | {json.dumps(counts, ensure_ascii=False)} |"
        )
    lines.extend(["", "## Headlines and search inputs", ""])
    for headline in run["headlines"]:
        lines.extend(
            [
                f"- **{headline['id']}**: [{headline['title']}]({headline['link']})",
                f"  - Article time: {headline.get('published_at', 'not verified for manual input')}; generated queries: `{json.dumps(queries_for(headline), ensure_ascii=False)}`",
            ]
        )
    lines.extend(
        [
            "",
            "## Access, quota, and reliability",
            "",
            f"Bluesky unauthenticated probes: `{json.dumps(run['bluesky_probes'])}`.",
            "",
            f"Request counts and quota estimates: `{json.dumps(run['request_summary'])}`.",
            "",
            "Counts are observed HTTP attempts, not a billing-console measurement. YouTube quota estimates use the official December 3, 2026 schedule: one unit per search call in a separate search bucket, one general unit per commentThreads call. Network failures may not reach the server. Confirm actual remaining quota in Google Cloud Console. No paid endpoints/services are used.",
            "",
            "Requests are sequential with finite timeouts. No automatic quota/rate-limit retry or waiting loop. Failed requests are retained in requests.json with sanitized status/error codes. This single sweep does not establish long-term reliability.",
            "",
            "## Quality methodology and uncertainty",
            "",
            "Empty records and duplicate IDs/normalized texts are removed within each platform/headline. Original text, platform, links, timestamps and available engagement fields remain intact. Flags are retained rather than silently deleting possible off-topic or spam-like material.",
            "",
            "Relevance is a documented lexical cue: at least two meaningful headline words or two annotated entity anchors in the reaction. A zero/low match does NOT establish irrelevance, especially for short contextual YouTube replies or Hindi/Hinglish. Video selection applies the same cue plus an explicit headline-specific event-term gate to titles; entity-only matches are rejected. Relevant Hindi videos lacking matching anchors/event terms can be missed. Raw counts are retrieval counts, not counts of semantically verified public reactions. Review the deterministic per-headline review_sample.json before product decisions.",
            "",
            "Language bins are English_candidate, Hindi_candidate, Hinglish_candidate, Other_or_uncertain, Unknown_or_short. Devanagari is not exclusive to Hindi; Romanized Hindi lexicon words are ambiguous; langid is not a calibrated Hinglish detector. These describe text, never an author's identity or location. No sentiment model is called.",
            "",
            "## Local data handling",
            "",
            f"Outputs are ignored by Git and intended for local inspection only. Retention deadline: **{run['delete_or_refresh_by']}**. Delete/refresh all API-derived output files by that date, sooner on deletion requests. No videos/audio or author profile fields are downloaded. Do not publish reaction texts or treat this experiment as approval for a production analytics product.",
            "",
            "YouTube policy review remains a separate integration gate: restrictions on cross-owner aggregation/derived metrics can affect the proposed sentiment product. This report measures collection/quality internally and does not claim production-policy approval.",
            "",
            "## Source documentation",
            "",
            "- [YouTube search](https://developers.google.com/youtube/data/reference/rest/v3/search/list)",
            "- [Public video comments](https://developers.google.com/youtube/data/reference/rest/v3/commentThreads/list)",
            "- [Current quota schedule](https://developers.google.com/youtube/data/determine_quota_cost)",
            "- [YouTube data storage/use policies](https://developers.google.com/youtube/terms/developer-policies)",
            "- [YouTube derived-metric guidance](https://developers.google.com/youtube/terms/developer-policies-guide)",
            "- [Official Bluesky hosts/rate limits](https://bsky.network/docs/rate-limits/)",
            "- [Official Bluesky session authentication](https://bsky.network/docs/bluesky-api/)",
            "",
        ]
    )
    return "\n".join(lines)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--platform", choices=["both", "youtube", "bluesky"], default="both")
    parser.add_argument("--headlines", type=Path, default=POC_DIR / "headlines.json")
    parser.add_argument("--headline", help="Single custom headline instead of the shared five-headline file")
    parser.add_argument("--days", type=int, default=7)
    parser.add_argument("--videos", type=int, default=5)
    parser.add_argument("--comments", type=int, default=100)
    parser.add_argument("--posts", type=int, default=100)
    parser.add_argument(
        "--bluesky-auth",
        action="store_true",
        help="Explicit opt-in to a free bsky.social app-password session if public access is unavailable",
    )
    args = parser.parse_args(argv)
    settings = config()
    if args.headline:
        if not args.headline.strip() or len(args.headline) > 10000:
            parser.error("Provide a nonempty headline of at most 10000 characters")
        headlines = [{"id": "custom", "title": args.headline, "link": "", "anchors": []}]
    else:
        headlines = json.loads(args.headlines.read_text(encoding="utf-8"))
    if not isinstance(headlines, list) or not 1 <= len(headlines) <= 5:
        parser.error("This bounded experiment accepts 1–5 headlines per run")
    run_id = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    output = POC_DIR / "results" / run_id
    output.mkdir(parents=True, exist_ok=False)
    run = {
        "run_id": run_id,
        "started_at": utc_now(),
        "headlines": headlines,
        "delete_or_refresh_by": (datetime.now(timezone.utc) + timedelta(days=7)).isoformat(),
        "measurements": [],
        "bluesky_probes": [],
        "credentials_present": {
            "youtube": bool(settings["youtube_key"]),
            "bluesky": bool(settings["bluesky_handle"] and settings["bluesky_password"]),
        },
    }
    transport = Transport(settings["timeout"])
    collectors = {}
    if args.platform in {"both", "youtube"}:
        collectors["youtube"] = YouTubeCollector(
            transport, settings["youtube_key"], days=args.days, videos=args.videos, comments=args.comments
        )
    if args.platform in {"both", "bluesky"}:
        collector = BlueskyCollector(transport, days=args.days, limit=args.posts)
        run["bluesky_probes"] = collector.probe()
        if args.bluesky_auth:
            if not settings["bluesky_handle"] or not settings["bluesky_password"]:
                parser.error(
                    "Configure BLUESKY_HANDLE and BLUESKY_APP_PASSWORD in .env before --bluesky-auth"
                )
            collector.authenticate(settings["bluesky_handle"], settings["bluesky_password"])
        collectors["bluesky"] = collector
    all_records, review = [], []
    try:
        for headline in headlines:
            for platform, collector in collectors.items():
                before, start = len(transport.calls), time.perf_counter()
                try:
                    raw, details = collector.collect(headline)
                except APIError as error:
                    raw, details = [], {"status": "failed", "error": error.code, "reactions_retrieved": None}
                collection_seconds = round(time.perf_counter() - start, 3)
                clean_start = time.perf_counter()
                cleaned, removed = clean_records(raw, headline)
                calls = transport.calls[before:]
                row = {
                    "headline_id": headline["id"],
                    "platform": platform,
                    **details,
                    "unique_reactions": len(cleaned),
                    "removed": removed,
                    "language_distribution": dict(Counter(item["language_label"] for item in cleaned)),
                    "lexical_matches": sum(item["relevance"]["label"] == "lexical_match" for item in cleaned),
                    "possible_spam": sum("possible_promotion_or_spam" in item["flags"] for item in cleaned),
                    "collection_seconds": collection_seconds,
                    "processing_seconds": round(time.perf_counter() - clean_start, 3),
                    "http_calls": len(calls),
                    "http_successes": sum(
                        call["status"] is not None and 200 <= call["status"] < 300 for call in calls
                    ),
                    "http_seconds": round(sum(call["seconds"] for call in calls), 3),
                }
                run["measurements"].append(row)
                all_records.extend(cleaned)
                # Deterministic sample spread across API order, not cherry-picked for relevance.
                if cleaned:
                    indices = sorted(
                        set(
                            round(i * (len(cleaned) - 1) / min(9, max(1, len(cleaned) - 1)))
                            for i in range(min(10, len(cleaned)))
                        )
                    )
                    review.extend(cleaned[index] for index in indices)
                print(
                    json.dumps(
                        {
                            "headline": headline["id"],
                            "platform": platform,
                            "status": row["status"],
                            "retrieved": row["reactions_retrieved"],
                            "unique": len(cleaned),
                            "collection_seconds": collection_seconds,
                        },
                        ensure_ascii=False,
                    ),
                    flush=True,
                )
                write_json(output / "reactions.json", all_records)
                write_json(output / "requests.json", transport.calls)
                write_json(output / "summary.json", run)
                time.sleep(0.3)
    finally:
        transport.close()
    labels = Counter((call["platform"], call["label"]) for call in transport.calls)
    run["request_summary"] = {
        "http_attempts": len(transport.calls),
        "http_successes": sum(
            call["status"] is not None and 200 <= call["status"] < 300 for call in transport.calls
        ),
        "youtube_search_calls": labels["youtube", "search.list"],
        "youtube_comment_calls": labels["youtube", "commentThreads.list"],
        "youtube_estimated_search_bucket_units": labels["youtube", "search.list"],
        "youtube_estimated_general_bucket_units": labels["youtube", "commentThreads.list"],
        "bluesky_search_calls": labels["bluesky", "searchPosts"],
        "bluesky_probe_calls": labels["bluesky", "public_search_probe"],
        "bluesky_auth_calls": labels["bluesky", "createSession"],
        "quota_confirmed_by_console": False,
    }
    run["finished_at"] = utc_now()
    write_json(output / "summary.json", run)
    write_json(output / "requests.json", transport.calls)
    write_json(output / "reactions.json", all_records)
    write_json(output / "review_sample.json", review)
    (output / "comparison_report.md").write_text(make_report(run), encoding="utf-8")
    (POC_DIR / "LATEST_RUN.txt").write_text(str(output.relative_to(POC_DIR)) + "\n")
    print("RESULT_DIRECTORY", output, flush=True)
    return output


if __name__ == "__main__":
    main()
