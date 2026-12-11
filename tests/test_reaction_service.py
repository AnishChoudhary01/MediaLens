"""Service contract and fault tests with explicitly synthetic unit records, never live counts."""

from dataclasses import replace
from datetime import datetime, timezone
import json

import pytest

from src.errors import ValidationError
from src.reactions import EventProfile, ReactionService, TermGroup
from src.reactions.models import SourceRecord
from src.reactions.settings import SourceSettings
from src.reactions.transport import APIError, Transport


@pytest.fixture
def event():
    return EventProfile(
        "unit",
        "OnePlus Pad Go 2r launch",
        "https://example.invalid/news",
        (TermGroup("product", ("Pad Go 2r",)),),
        (TermGroup("launch", ("launch",)),),
        ("Pad Go 2r launch",),
    )


class UnitAdapter:
    def __init__(self, rows, metadata=None):
        self.rows = rows
        self.metadata = metadata or {"status": "ok" if rows else "empty"}

    def collect(self, headline):
        return self.rows, self.metadata


def example(platform="youtube"):
    return SourceRecord(
        platform,
        "unit-id",
        "unit",
        "I think this is too expensive",
        datetime.now(timezone.utc).isoformat(),
        None,
        "https://example.invalid/unit-only",
        context_title="OnePlus Pad Go 2r launch",
        context_origin="youtube_video",
    )


def test_json_contract_and_candidate_selection(event):
    with ReactionService(SourceSettings(), adapters={"youtube": UnitAdapter([example()])}) as service:
        batch = service.collect(event, sources=("youtube",))
    assert batch.schema_version == "2.0"
    assert batch.status == "ok"
    assert batch.counts["eligible_reactions"] == 1
    assert len(batch.reaction_candidates) == 1
    assert json.loads(json.dumps(batch.to_dict()))["records"][0]["original_text"] == example().original_text


def test_missing_key_is_blocked_not_zero_coverage(event):
    with ReactionService(SourceSettings()) as service:
        batch = service.collect(event, sources=("youtube",))
    assert batch.status == "blocked"
    assert batch.sources[0].returned_count is None
    assert batch.counts["returned"] is None
    assert batch.counts["observed_returned"] == 0
    assert batch.requests == []


def test_news_only_means_insufficient_reactions_not_success(event):
    value = replace(
        example(),
        original_text="Pad Go 2r launch officially announced",
        platform="bluesky",
        context_origin="unverified",
    )
    with ReactionService(SourceSettings(), adapters={"bluesky": UnitAdapter([value])}) as service:
        batch = service.collect(event, sources=("bluesky",))
    assert batch.status == "insufficient_reactions"
    assert batch.records and not batch.reaction_candidates


def test_empty_success_is_distinct_from_failure(event):
    with ReactionService(SourceSettings(), adapters={"youtube": UnitAdapter([])}) as service:
        assert service.collect(event, sources=("youtube",)).status == "empty"


def test_partial_source_failure_preserves_other_source_records(event):
    class Broken:
        def collect(self, headline):
            raise APIError("network_or_timeout")

    with ReactionService(
        SourceSettings(), adapters={"youtube": UnitAdapter([example()]), "bluesky": Broken()}
    ) as service:
        batch = service.collect(event)
    assert batch.status == "partial"
    assert len(batch.reaction_candidates) == 1
    assert not batch.counts["coverage_complete"]
    assert batch.counts["returned"] is None


def test_cross_event_records_rejected(event):
    with ReactionService(
        SourceSettings(), adapters={"youtube": UnitAdapter([replace(example(), headline_id="other")])}
    ) as service:
        with pytest.raises(ValidationError):
            service.collect(event, sources=("youtube",))


@pytest.mark.parametrize("sources", [(), ("unknown",), ("youtube", "youtube"), ["youtube"]])
def test_invalid_source_selection(event, sources):
    with ReactionService(SourceSettings()) as service:
        with pytest.raises(ValidationError):
            service.collect(event, sources=sources)


def test_transport_budget_and_endpoint_guard(monkeypatch):
    transport = Transport(max_calls=1)

    def timeout(*args, **kwargs):
        import requests

        raise requests.Timeout("key=unit-secret")

    monkeypatch.setattr(transport.session, "request", timeout)
    with pytest.raises(APIError, match="endpoint_not_allowed"):
        transport.request("youtube", "https://example.invalid/not-official")
    with pytest.raises(APIError, match="network_or_timeout"):
        transport.request(
            "youtube", "https://www.googleapis.com/youtube/v3/search", params={"key": "unit-secret"}
        )
    with pytest.raises(APIError, match="request_budget_exhausted"):
        transport.request("youtube", "https://www.googleapis.com/youtube/v3/search")
    assert len(transport.calls) == 1
    assert "unit-secret" not in repr(transport.calls)
    transport.close()


def test_settings_repr_redacts_secrets():
    value = SourceSettings(
        youtube_api_key="unit-key", bluesky_handle="unit-handle", bluesky_app_password="unit-password"
    )
    assert all(secret not in repr(value) for secret in ["unit-key", "unit-handle", "unit-password"])


@pytest.mark.parametrize(
    "values", [{"timeout": float("nan")}, {"max_calls": True}, {"timeout": 61}, {"max_calls": 0}]
)
def test_invalid_settings(values):
    from src.errors import ConfigurationError

    with pytest.raises(ConfigurationError):
        SourceSettings(**values)


def test_service_output_matches_versioned_json_schema(event):
    from pathlib import Path
    import jsonschema

    schema = json.loads(
        (Path(__file__).resolve().parents[1] / "docs/reaction-batch.schema.json").read_text(encoding="utf-8")
    )
    with ReactionService(SourceSettings(), adapters={"youtube": UnitAdapter([example()])}) as service:
        payload = json.loads(json.dumps(service.collect(event, sources=("youtube",)).to_dict()))
    jsonschema.validate(payload, schema)
    payload["records"][0]["quality"]["content_type"] = "news_relay"
    with pytest.raises(jsonschema.ValidationError):
        jsonschema.validate(payload, schema)


def test_invalid_settings_type_is_validation_error():
    with pytest.raises(ValidationError):
        ReactionService(settings={})
