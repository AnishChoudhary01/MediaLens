"""Integration seam: synchronous, JSON-friendly source collection plus quality buckets."""

import hashlib
import json
from collections import Counter
from datetime import datetime, timedelta, timezone

from src.errors import ValidationError
from src.reactions.bluesky import BlueskyCollector
from src.reactions.models import CollectionBatch, EventProfile, SourceResult
from src.reactions.quality import process_records
from src.reactions.settings import SourceSettings
from src.reactions.transport import APIError, Transport
from src.reactions.youtube import YouTubeCollector


class ReactionService:
    def __init__(
        self, settings=None, *, transport=None, adapters=None, days=7, videos=5, comments=100, posts=100
    ):
        if (
            any(type(value) is not int for value in [days, videos, comments, posts])
            or not 1 <= days <= 30
            or not 3 <= videos <= 5
            or not 1 <= comments <= 100
            or not 1 <= posts <= 100
        ):
            raise ValidationError("Invalid source collection limits.")
        self.settings = settings if settings is not None else SourceSettings.from_env()
        if not isinstance(self.settings, SourceSettings):
            raise ValidationError("Supply SourceSettings.")
        self.transport = (
            transport if transport is not None else Transport(self.settings.timeout, self.settings.max_calls)
        )
        self._owns_transport = transport is None
        self.days, self.videos, self.comments, self.posts = days, videos, comments, posts
        self.adapters = dict(adapters or {})

    def close(self):
        if self._owns_transport:
            self.transport.close()

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()

    def _adapter(self, platform):
        if platform not in self.adapters:
            if platform == "youtube":
                self.adapters[platform] = YouTubeCollector(
                    self.transport,
                    self.settings.youtube_api_key,
                    days=self.days,
                    videos=self.videos,
                    comments=self.comments,
                )
            else:
                adapter = BlueskyCollector(self.transport, days=self.days, limit=self.posts)
                adapter.probe()
                self.adapters[platform] = adapter
        return self.adapters[platform]

    def collect(self, profile, *, sources=("youtube", "bluesky")):
        if not isinstance(profile, EventProfile):
            raise ValidationError(
                "Supply a reviewed EventProfile before collecting; do not guess an event from names alone."
            )
        if (
            not isinstance(sources, tuple)
            or not sources
            or len(set(sources)) != len(sources)
            or any(source not in {"youtube", "bluesky"} for source in sources)
        ):
            raise ValidationError("sources must be a nonempty tuple of distinct supported platforms.")
        start_call = len(self.transport.calls)
        until = datetime.now(timezone.utc) + timedelta(minutes=5)
        since = datetime.now(timezone.utc) - timedelta(days=self.days)
        raw, outcomes = [], []
        for platform in sources:
            try:
                adapter = self._adapter(platform)
                records, metadata = adapter.collect(profile.collector_input())
                if hasattr(adapter, "probes"):
                    metadata = {**metadata, "access_probes": list(adapter.probes)}
            except APIError as error:
                records, metadata = (
                    [],
                    {
                        "status": "failed",
                        "error": error.code,
                        "http_status": error.status,
                        "reactions_retrieved": None,
                    },
                )
            if any(record.platform != platform or record.headline_id != profile.id for record in records):
                raise ValidationError("Source records do not match the requested event/platform.")
            raw.extend(records)
            status = metadata.get("status", "failed")
            returned = (
                None if not records and (status.startswith("blocked") or status == "failed") else len(records)
            )
            outcomes.append(SourceResult(platform, status, returned, metadata))
        processed, removed = process_records(raw, profile, since=since, until=until)
        kinds = dict(Counter(row["quality"]["content_type"] for row in processed))
        relations = dict(Counter(row["quality"]["event_relevance"] for row in processed))
        eligible = sum(row["quality"]["eligible_reaction"] for row in processed)
        failures = [
            result
            for result in outcomes
            if result.status in {"failed", "partial"} or result.status.startswith("blocked")
        ]
        if failures and len(failures) == len(outcomes) and not raw:
            status = (
                "blocked" if all(result.status.startswith("blocked") for result in failures) else "failed"
            )
        elif failures:
            status = "partial"
        else:
            status = "ok" if eligible else "insufficient_reactions" if processed else "empty"
        event = profile.to_dict()
        event["fingerprint"] = hashlib.sha256(
            json.dumps(event, sort_keys=True, ensure_ascii=False).encode()
        ).hexdigest()
        counts = {
            "returned": None
            if any(result.returned_count is None for result in outcomes)
            else sum(result.returned_count for result in outcomes),
            "observed_returned": sum(result.returned_count or 0 for result in outcomes),
            "unique_nonempty": len(processed),
            "eligible_reactions": eligible,
            "content_types": kinds,
            "event_relevance": relations,
            "removed": removed,
            "requested_sources_unavailable": len(failures),
            "coverage_complete": not failures,
        }
        return CollectionBatch(
            event, status, processed, outcomes, counts, list(self.transport.calls[start_call:])
        )
