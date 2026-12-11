"""Replay actual saved records and optionally run official source adapters. No sentiment inference."""

import argparse
import hashlib
import json
import sys
import time
from collections import Counter
from dataclasses import fields
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlsplit, parse_qs

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from src.config import PROJECT_ROOT
from src.reactions import EventProfile, ReactionService
from src.reactions.models import SourceRecord
from src.reactions.quality import RULES_VERSION, parse_timestamp, process_records

DIRECTORY = Path(__file__).resolve().parent


def read(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def save(path, value):
    Path(path).write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def archive_record(value):
    allowed = {item.name for item in fields(SourceRecord)}
    record = SourceRecord(**{key: item for key, item in value.items() if key in allowed})
    if record.platform == "youtube":
        video = urlsplit(record.context_url)
        source = urlsplit(record.source_url)
        if (
            video.hostname in {"youtube.com", "www.youtube.com"}
            and source.hostname == video.hostname
            and parse_qs(video.query).get("v") == parse_qs(source.query).get("v")
        ):
            record.context_origin = "youtube_video"
    # The old Bluesky context_title was the input headline, not provider evidence.
    if record.platform == "bluesky":
        record.context_title = ""
        if not (record.embedded_titles or record.quoted_text or record.external_urls):
            record.context_origin = "unverified"
    return record


def summary_rows(records):
    rows = []
    for headline in sorted({row["headline_id"] for row in records}):
        for platform in ["youtube", "bluesky"]:
            subset = [
                row for row in records if row["headline_id"] == headline and row["platform"] == platform
            ]
            rows.append(
                {
                    "event_id": headline,
                    "platform": platform,
                    "records": len(subset),
                    "eligible": sum(row["quality"]["eligible_reaction"] for row in subset),
                    "content_types": dict(Counter(row["quality"]["content_type"] for row in subset)),
                    "event_relevance": dict(Counter(row["quality"]["event_relevance"] for row in subset)),
                    "review": sum(row["quality"]["needs_review"] for row in subset),
                }
            )
    return rows


def write_report(output, result):
    lines = [
        "# Event relevance and reaction-separation validation",
        "",
        f"Rules: `{RULES_VERSION}`. Run: `{result['run_id']}`.",
        "",
        "This is deterministic quality assessment, not sentiment classification or verified author intent. No frontend, API server, or existing application code is wired to these adapters.",
        "",
        "## Saved-data replay",
        "",
        f"Input: `{result['archive']['input']}`. The {result['archive']['records']} existing original texts were preserved and reprocessed. Old Bluesky embed metadata was not recorded, so it cannot be reconstructed from a copied headline. YouTube context is accepted only where the saved comment/video IDs and official URLs correspond.",
        "",
        "| Event | Source | Unique records | Eligible reaction candidates | Type buckets |",
        "| --- | --- | ---: | ---: | --- |",
    ]
    for row in result["archive"]["rows"]:
        lines.append(
            f"| {row['event_id']} | {row['platform']} | {row['records']} | {row['eligible']} | {json.dumps(row['content_types'])} |"
        )
    dev = result["archive"].get("development_review", {})
    lines.extend(
        [
            "",
            f"Existing assistant-reviewed development sample: `{json.dumps(dev)}`. This sample informed rule design, has coarse labels, and is **not an independent held-out accuracy benchmark**. Eligibility/abstention changes must not be reported as measured precision gains.",
            "",
            "## Official API record validation",
            "",
        ]
    )
    if result.get("live"):
        lines.extend(
            [
                "| Event | Source | Returned | Unique records | Eligible candidates | Type buckets |",
                "| --- | --- | ---: | ---: | ---: | --- |",
            ]
        )
        for event in result["live"]["events"]:
            for source in event["sources"]:
                subset = [r for r in event["records"] if r["platform"] == source["platform"]]
                counts = Counter(r["quality"]["content_type"] for r in subset)
                lines.append(
                    f"| {event['event']['id']} | {source['platform']} | {source['returned_count'] if source['returned_count'] is not None else 'N/A'} | {len(subset)} | {sum(r['quality']['eligible_reaction'] for r in subset)} | {json.dumps(dict(counts))} |"
                )
        lines.append(
            f"Collection/analysis mode: **{result['live']['mode']}**. New network requests in this validation run: **{result['live']['new_network_requests']}**. Request counts below refer to the original saved source collection, not duplicated API calls."
        )
        calls = result["live"]["requests"]
        counts = Counter((call["platform"], call["label"]) for call in calls)
        lines.extend(
            [
                "",
                f"Actual HTTP attempts: {len(calls)}; HTTP successes: {sum(c['status'] is not None and 200 <= c['status'] < 300 for c in calls)}. Calls by platform/operation: `{json.dumps({str(k): v for k, v in counts.items()})}`. These are observed calls, not billing-console quota measurements.",
                "",
                "`live_batches.json` contains schema-v2 event/source diagnostics and all retained records; `live_requests.json` contains sanitized timing/status metadata. `live_review_sample.json` is a deterministic spread sample, not a random population sample. Source outages and blocked credentials remain distinct from empty results.",
            ]
        )
    else:
        lines.append("No live API execution requested for this run.")
    lines.extend(
        [
            "",
            "## Rule and integration limits",
            "",
            "Entity aliases are grouped, all event constraints are required, model/version terms retain digits, and conflict/topic-shift/window checks can reject or abstain. For YouTube, a short authored comment can inherit a verified matching video title. For Bluesky, only actual embeds, quotes or exact article URLs can supply context; the requested headline never supplies evidence. External URLs are inspected as strings, never fetched.",
            "",
            "Content buckets are reaction_candidate, news_relay, mixed_news_and_reaction, creator_feedback, personal_request, promotion, repost and uncertain. Linked opinions can be candidates; quoted speakers' wording does not become the sharing author's opinion. Engagement repostCount is not a native repost action. Unknown/mixed records remain inspectable. Eligible candidates require matching event/context plus an authored reaction cue; absence of those cues can miss genuine reactions. No label is verified human intent and no positivity/negativity is assigned.",
            "",
            "Reviewed event profiles are currently required; arbitrary-headline event extraction is intentionally not guessed. English/Hindi/Hinglish aliases/cues are limited and not a multilingual benchmark. All recommendations are provisional until an independent, language-diverse annotated evaluation is available.",
            "",
            "The synchronous service is suitable for a future backend adapter/threadpool. Instantiate it per collection job with a finite request budget. Never accept context verification flags or credentials directly from a frontend. Raw/unique record counts, relay counts and eligible reaction counts must be displayed separately. A news-only response is insufficient_reactions, not successful opinion coverage.",
            "",
            "Technical collection readiness is not approval for a public analytics product. Resolve provider-specific storage/derived-metric policies before production sentiment integration. No policy or quota limit is bypassed.",
            "",
            f"Delete or refresh all API-derived validation output by **{result['delete_or_refresh_by']}**. Replaying archives does not extend their retention deadline. No automatic cleanup or publication is performed.",
            "",
        ]
    )
    (output / "REPORT.md").write_text("\n".join(lines), encoding="utf-8")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--archive",
        type=Path,
        default=PROJECT_ROOT / "experiments/reaction_sources/results/20261211T070646637373Z",
    )
    parser.add_argument("--profiles", type=Path, default=DIRECTORY / "profiles.json")
    parser.add_argument("--live", action="store_true")
    parser.add_argument(
        "--replay-live", type=Path, help="Reassess a saved live_batches.json without any new API requests"
    )
    args = parser.parse_args(argv)
    if args.live and args.replay_live:
        parser.error("Choose live execution or saved-live replay, not both")
    profiles = {value["id"]: EventProfile.from_dict(value) for value in read(args.profiles)}
    if not 1 <= len(profiles) <= 5:
        parser.error("Use 1–5 reviewed event profiles")
    archive = read(args.archive / "summary.json")
    original = read(args.archive / "reactions.json")
    now = datetime.now(timezone.utc)
    deadline = min(parse_timestamp(archive["delete_or_refresh_by"]), now + timedelta(days=7))
    if deadline <= now:
        parser.error("Archive retention expired: delete or refresh source data before replay")
    run_id = now.strftime("%Y%m%dT%H%M%S%fZ")
    output = PROJECT_ROOT / "outputs/reaction_quality" / run_id
    output.mkdir(parents=True, exist_ok=False)
    records = []
    for key, profile in profiles.items():
        raw = [archive_record(value) for value in original if value["headline_id"] == key]
        processed, _ = process_records(
            raw,
            profile,
            since=parse_timestamp(archive["started_at"]) - timedelta(days=7),
            until=parse_timestamp(archive["finished_at"]) + timedelta(minutes=5),
        )
        records.extend(processed)
    development = {}
    annotation = args.archive / "manual_review.json"
    if annotation.exists():
        lookup = {(row["platform"], row["reaction_id"]): row for row in records}
        reviewed = []
        for item in read(annotation)["records"]:
            actual = lookup.get((item["platform"], item["reaction_id"]))
            if actual:
                reviewed.append({**item, "quality": actual["quality"]})
        nonreaction = [
            item for item in reviewed if item["content_kind"] in {"news_restatement", "creator_feedback"}
        ]
        development = {
            "sample_size": len(reviewed),
            "coarse_news_or_creator_feedback_examples": len(nonreaction),
            "news_or_creator_feedback_in_eligible_set": sum(
                item["quality"]["eligible_reaction"] for item in nonreaction
            ),
            "note": "Development set; not held-out precision/recall",
        }
        save(output / "development_review.json", reviewed)
    result = {
        "run_id": run_id,
        "rules_version": RULES_VERSION,
        "delete_or_refresh_by": deadline.isoformat(),
        "profile_sha256": hashlib.sha256(args.profiles.read_bytes()).hexdigest(),
        "archive": {
            "input": str(args.archive),
            "records": len(records),
            "rows": summary_rows(records),
            "development_review": development,
        },
    }
    save(output / "archive_quality.json", records)
    if args.live:
        events = []
        with ReactionService() as service:
            for profile in profiles.values():
                start = time.perf_counter()
                batch = service.collect(profile)
                payload = batch.to_dict()
                payload["collection_seconds"] = round(time.perf_counter() - start, 3)
                events.append(payload)
                print(
                    json.dumps(
                        {"event": profile.id, "status": batch.status, "counts": batch.counts},
                        ensure_ascii=False,
                    ),
                    flush=True,
                )
                save(output / "live_batches.json", events)
                time.sleep(0.3)
            calls = list(service.transport.calls)
        result["live"] = {
            "events": events,
            "requests": calls,
            "mode": "fresh_api_collection",
            "new_network_requests": len(calls),
        }
        save(output / "live_requests.json", calls)
        samples = []
        for event in events:
            for platform in ["youtube", "bluesky"]:
                subset = [r for r in event["records"] if r["platform"] == platform]
                indices = sorted(
                    {
                        round(i * (len(subset) - 1) / max(1, min(9, len(subset) - 1)))
                        for i in range(min(10, len(subset)))
                    }
                )
                samples.extend(subset[i] for i in indices)
        save(output / "live_review_sample.json", samples)
    if args.replay_live:
        events = read(args.replay_live)
        calls = read(args.replay_live.parent / "live_requests.json")
        for event in events:
            profile = profiles[event["event"]["id"]]
            if event["event"]["url"] != profile.url:
                parser.error("Replay profile URL differs from the original event")
            raw = [
                SourceRecord(
                    **{
                        key: value
                        for key, value in row.items()
                        if key in {field.name for field in fields(SourceRecord)}
                    }
                )
                for row in event["records"]
            ]
            generated = parse_timestamp(event["generated_at"])
            processed, removed = process_records(
                raw, profile, since=generated - timedelta(days=7), until=generated + timedelta(minutes=5)
            )
            event["records"] = processed
            event["rules_version"] = RULES_VERSION
            event["analysis_at"] = datetime.now(timezone.utc).isoformat()
            event["analysis_provenance"] = (
                "Offline replay of original official API records; no new collection"
            )
            event["event"] = profile.to_dict()
            event["event"]["fingerprint"] = hashlib.sha256(
                json.dumps(profile.to_dict(), sort_keys=True, ensure_ascii=False).encode()
            ).hexdigest()
            counts = event["counts"]
            counts.update(
                unique_nonempty=len(processed),
                eligible_reactions=sum(r["quality"]["eligible_reaction"] for r in processed),
                content_types=dict(Counter(r["quality"]["content_type"] for r in processed)),
                event_relevance=dict(Counter(r["quality"]["event_relevance"] for r in processed)),
            )
            if counts["coverage_complete"]:
                event["status"] = (
                    "ok"
                    if counts["eligible_reactions"]
                    else "insufficient_reactions"
                    if processed
                    else "empty"
                )
        result["live"] = {
            "events": events,
            "requests": calls,
            "mode": "offline_reanalysis_of_live_api_records",
            "new_network_requests": 0,
            "source": str(args.replay_live),
        }
        save(output / "live_batches.json", events)
        save(output / "live_requests.json", calls)
        print("REPLAYED_SOURCE_COLLECTION", args.replay_live, "NEW_NETWORK_REQUESTS", 0, flush=True)
    save(
        output / "summary.json",
        {
            **result,
            "live": {
                "batch_count": len(result["live"]["events"]),
                "http_calls": len(result["live"]["requests"]),
                "mode": result["live"]["mode"],
                "new_network_requests": result["live"]["new_network_requests"],
            }
            if result.get("live")
            else None,
        },
    )
    write_report(output, result)
    (DIRECTORY / "LATEST_RUN.txt").write_text(str(output.relative_to(PROJECT_ROOT)) + "\n", encoding="utf-8")
    print("QUALITY_OUTPUT_DIRECTORY", output, flush=True)
    return output


if __name__ == "__main__":
    main()
