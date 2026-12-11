"""HTTP workflows use real core processing with synthetic adapters, never fabricated live results."""

import json
from datetime import datetime, timezone
from pathlib import Path

import jsonschema
import pytest
from fastapi.testclient import TestClient

from backend.app.main import create_app
from backend.app.profiles import ProfileRegistry, event_id_for
from backend.app.settings import APISettings
from src.errors import CollectionError, ConfigurationError
from src.reactions.models import SourceRecord
from src.reactions.service import ReactionService
from src.reactions.settings import SourceSettings
from src.reactions.transport import APIError


@pytest.fixture
def setup(tmp_path):
    value = {
        "id": "unit",
        "title": "OnePlus Pad Go 2r launch",
        "url": "https://example.invalid/news",
        "entity_groups": [{"name": "product", "aliases": ["Pad Go 2r"]}],
        "event_groups": [{"name": "launch", "aliases": ["launch"]}],
        "queries": ["Pad Go 2r launch"],
    }
    path = tmp_path / "profiles.json"
    path.write_text(json.dumps([value]), encoding="utf-8")
    return APISettings(profile_path=path), value


def news_stub(**kwargs):
    return [
        {"title": "OnePlus Pad Go 2r launch", "link": "https://example.invalid/news?utm_source=test"},
        {"title": "Unreviewed story", "link": "https://example.invalid/other"},
    ][: kwargs["limit"]]


class Adapter:
    def __init__(self, platform, *, error=None, empty=False):
        self.platform, self.error, self.empty = platform, error, empty

    def collect(self, event):
        if self.error:
            raise APIError(self.error)
        rows = (
            []
            if self.empty
            else [
                SourceRecord(
                    self.platform,
                    str(index),
                    event["id"],
                    text,
                    datetime.now(timezone.utc).isoformat(),
                    1,
                    "https://example.invalid/post",
                    context_title=event["title"],
                    context_origin="youtube_video" if self.platform == "youtube" else "unverified",
                )
                for index, text in enumerate(
                    [
                        "I think this is too expensive",
                        "Pad Go 2r launch officially announced",
                        "Thanks for this great video!",
                    ]
                )
            ]
        )
        return rows, {"status": "ok" if rows else "empty"}


def factory(**kwargs):
    return ReactionService(**kwargs, adapters={p: Adapter(p) for p in ("youtube", "bluesky")})


def client_for(setup, **kwargs):
    return TestClient(
        create_app(
            settings=setup[0],
            source_settings=SourceSettings(),
            news_fetcher=news_stub,
            reaction_factory=kwargs.pop("reaction_factory", factory),
            **kwargs,
        )
    )


def request_body():
    return {"event_id": event_id_for("https://example.invalid/news"), "sources": ["youtube"]}


def test_news_to_reactions_preserves_complete_core_contract(setup):
    captured = {}

    class Capture(ReactionService):
        def collect(self, *args, **kwargs):
            result = super().collect(*args, **kwargs)
            captured["batch"] = json.loads(json.dumps(result.to_dict()))
            return result

    def capture_factory(**kwargs):
        return Capture(**kwargs, adapters={"youtube": Adapter("youtube")})

    with client_for(setup, reaction_factory=capture_factory) as client:
        news = client.get("/api/v1/news?limit=2").json()
        assert [row["profile_status"] for row in news["articles"]] == ["reviewed", "required"]
        response = client.post(
            "/api/v1/reactions/search",
            json={"event_id": news["articles"][0]["event_id"], "sources": ["youtube"]},
        )
        assert response.status_code == 200, response.text
        assert response.json() == captured["batch"]
        schema = json.loads(Path("docs/reaction-batch.schema.json").read_text(encoding="utf-8"))
        jsonschema.validate(response.json(), schema)
        records = response.json()["records"]
        assert len(records) == 3
        assert any(row["quality"]["eligible_reaction"] for row in records)
        assert any(row["quality"]["content_type"] == "news_relay" for row in records)
        assert any(row["quality"]["needs_review"] for row in records)
        assert "X-Request-ID" in response.headers
        before = len(captured)
        rejected = client.post("/api/v1/reactions/search", json={"event_id": news["articles"][1]["event_id"]})
        assert rejected.status_code == 422
        assert rejected.json()["error"]["code"] == "event_profile_required"
        assert len(captured) == before


def test_discovery_and_openapi(setup):
    with client_for(setup) as client:
        assert client.get("/health/live").json()["status"] == "ok"
        assert client.get("/health/ready").json()["status"] == "ready"
        assert len(client.get("/api/v1/news/categories").json()["categories"]) == 6
        assert client.get("/api/v1/events").json()["count"] == 1
        schema = client.get("/openapi.json").json()
        assert "quality" in schema["components"]["schemas"]["ReactionRecord"]["properties"]
        assert client.get("/docs").status_code == 200


@pytest.mark.parametrize(
    "query",
    ["limit=0", "limit=101", "limit=true", "limit=1.5", "limit=1.0", "category=bad", "unknown=secret"],
)
def test_news_validation(setup, query):
    with client_for(setup) as client:
        assert client.get("/api/v1/news?" + query).status_code == 422


@pytest.mark.parametrize(
    "change",
    [
        {"event_id": "wrong"},
        {"sources": []},
        {"sources": ["x"]},
        {"sources": ["youtube", "youtube"]},
        {"limits": {"days": True}},
        {"limits": {"days": "7"}},
        {"limits": {"days": 31}},
        {"limits": {"videos_per_event": 2}},
        {"limits": {"comments_per_video": 101}},
        {"limits": {"posts_per_event": 0}},
        {"limits": {"unexpected": "private-token"}},
        {"api_key": "private-token"},
        {"profile": {"queries": ["private-token"]}},
    ],
)
def test_strict_reaction_input_rejects_before_collection(setup, change):
    def forbidden(**kwargs):
        pytest.fail("Invalid input must not start collection")

    with client_for(setup, reaction_factory=forbidden) as client:
        response = client.post("/api/v1/reactions/search", json={**request_body(), **change})
        assert response.status_code == 422
        assert "private-token" not in response.text
        assert response.json()["error"]["request_id"] == response.headers["x-request-id"]


def test_malformed_json_and_routing_errors_are_safe(setup):
    with client_for(setup) as client:
        response = client.post(
            "/api/v1/reactions/search",
            content='{"private-token":',
            headers={"Content-Type": "application/json"},
        )
        assert response.status_code == 422 and "private-token" not in response.text
        assert client.get("/absent").json()["error"]["code"] == "http_error"
        assert client.get("/api/v1/reactions/search").status_code == 405


@pytest.mark.parametrize(
    "error,status",
    [
        ("network_or_timeout", 502),
        ("quota_or_rate_limit", 429),
        ("rate_limited", 429),
        ("request_budget_exhausted", 429),
    ],
)
def test_source_errors_preserve_batch(setup, error, status):
    def broken(**kwargs):
        return ReactionService(**kwargs, adapters={"youtube": Adapter("youtube", error=error)})

    with client_for(setup, reaction_factory=broken) as client:
        response = client.post("/api/v1/reactions/search", json=request_body())
        assert response.status_code == status, response.text
        body = response.json()
        assert body["status"] == "failed" and body["counts"]["returned"] is None
        assert body["sources"][0]["metadata"]["error"] == error


def test_missing_credentials_is_not_empty_success(setup):
    with client_for(setup, reaction_factory=ReactionService) as client:
        response = client.post("/api/v1/reactions/search", json=request_body())
        assert response.status_code == 503
        assert response.json()["status"] == "blocked"
        assert response.json()["requests"] == []


def test_partial_failure_preserves_records_and_null_unknown_count(setup):
    def partial(**kwargs):
        return ReactionService(
            **kwargs,
            adapters={
                "youtube": Adapter("youtube"),
                "bluesky": Adapter("bluesky", error="network_or_timeout"),
            },
        )

    with client_for(setup, reaction_factory=partial) as client:
        response = client.post("/api/v1/reactions/search", json={"event_id": request_body()["event_id"]})
        body = response.json()
        assert response.status_code == 200 and body["status"] == "partial"
        assert len(body["records"]) == 3 and body["counts"]["returned"] is None
        assert body["counts"]["coverage_complete"] is False


def test_empty_collection_remains_empty(setup):
    def empty(**kwargs):
        return ReactionService(**kwargs, adapters={"youtube": Adapter("youtube", empty=True)})

    with client_for(setup, reaction_factory=empty) as client:
        response = client.post("/api/v1/reactions/search", json=request_body())
        assert response.status_code == 200 and response.json()["status"] == "empty"


def test_sessions_close_and_internal_errors_do_not_leak(setup, caplog):
    state = []

    class Broken:
        def __init__(self, **kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args):
            state.append("closed")

        def collect(self, *args, **kwargs):
            raise RuntimeError("private-token")

    with client_for(setup, reaction_factory=Broken) as client:
        response = client.post("/api/v1/reactions/search", json=request_body())
        assert response.status_code == 500
        assert "private-token" not in response.text + caplog.text
        assert state == ["closed"]


def test_degraded_registry_readiness_and_news(setup):
    setup[0].profile_path.write_text("invalid", encoding="utf-8")
    with client_for(setup) as client:
        assert client.get("/health/live").status_code == 200
        assert client.get("/health/ready").status_code == 503
        assert client.get("/api/v1/events").status_code == 503
        assert client.get("/api/v1/news").json()["articles"][0]["profile_status"] == "unavailable"
        assert client.post("/api/v1/reactions/search", json=request_body()).status_code == 503


def test_duplicate_registry_rejected(setup):
    with pytest.raises(ConfigurationError):
        ProfileRegistry([setup[1], setup[1]])


def test_canonical_ids_keep_article_identity():
    assert event_id_for("http://example.com/a?utm_source=x") == event_id_for("https://example.com/a")
    assert event_id_for("https://example.com/?id=1") != event_id_for("https://example.com/?id=2")


def test_cors_is_explicit_and_optional(setup):
    with client_for(setup) as client:
        assert (
            "access-control-allow-origin"
            not in client.get("/health/live", headers={"Origin": "http://localhost:5173"}).headers
        )
    settings = APISettings(setup[0].profile_path, ("http://localhost:5173",))
    with client_for((settings, setup[1])) as client:
        for origin, allowed in [("http://localhost:5173", True), ("https://untrusted.invalid", False)]:
            response = client.options(
                "/api/v1/reactions/search",
                headers={"Origin": origin, "Access-Control-Request-Method": "POST"},
            )
            assert (response.headers.get("access-control-allow-origin") == origin) is allowed


def test_news_upstream_error_is_safe(setup):
    def broken(**kwargs):
        raise CollectionError("private-token")

    with TestClient(
        create_app(settings=setup[0], source_settings=SourceSettings(), news_fetcher=broken)
    ) as client:
        response = client.get("/api/v1/news")
        assert response.status_code == 502 and "private-token" not in response.text


@pytest.mark.parametrize("error", ["credentials_or_api_access", "authentication_or_access_required"])
def test_rejected_credentials_are_service_unavailable(setup, error):
    def rejected(**kwargs):
        return ReactionService(**kwargs, adapters={"youtube": Adapter("youtube", error=error)})

    with client_for(setup, reaction_factory=rejected) as client:
        response = client.post("/api/v1/reactions/search", json=request_body())
        assert response.status_code == 503
        assert response.json()["sources"][0]["metadata"]["error"] == error


def test_news_only_is_insufficient_not_empty(setup):
    class Relay:
        def collect(self, event):
            return [
                SourceRecord(
                    "bluesky",
                    "relay",
                    event["id"],
                    "Pad Go 2r launch officially announced",
                    datetime.now(timezone.utc).isoformat(),
                    0,
                    "https://example.invalid/relay",
                )
            ], {"status": "ok"}

    def relay(**kwargs):
        return ReactionService(**kwargs, adapters={"bluesky": Relay()})

    with client_for(setup, reaction_factory=relay) as client:
        response = client.post("/api/v1/reactions/search", json={**request_body(), "sources": ["bluesky"]})
        assert response.status_code == 200
        assert response.json()["status"] == "insufficient_reactions"
        assert response.json()["counts"]["unique_nonempty"] == 1
        assert response.json()["counts"]["eligible_reactions"] == 0


def test_invalid_core_output_fails_instead_of_dropping_flags(setup):
    class Invalid(ReactionService):
        def collect(self, *args, **kwargs):
            result = super().collect(*args, **kwargs)
            result.records[0]["quality"]["unexpected_flag"] = "private-token"
            return result

    def invalid(**kwargs):
        return Invalid(**kwargs, adapters={"youtube": Adapter("youtube")})

    with client_for(setup, reaction_factory=invalid) as client:
        response = client.post("/api/v1/reactions/search", json=request_body())
        assert response.status_code == 500 and "private-token" not in response.text


@pytest.mark.parametrize(
    "origin",
    [
        "*",
        "https://example.com/path",
        "https://user:secret@example.com",
        "http://localhost:bad",
        "https://example.com/",
    ],
)
def test_invalid_cors_configuration_rejected(origin):
    with pytest.raises(ConfigurationError):
        APISettings(cors_origins=(origin,))


@pytest.mark.parametrize("origin", ["https://*.example.com", "https://exam ple.com"])
def test_cors_host_is_literal(origin):
    with pytest.raises(ConfigurationError):
        APISettings(cors_origins=(origin,))


def test_settings_paths_ignore_working_directory(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("MEDIALENS_API_PROFILE_PATH", "backend/config/event_profiles.json")
    settings = APISettings.from_env()
    assert settings.profile_path.is_absolute() and settings.profile_path.is_file()


def test_invalid_source_configuration_degrades_readiness(setup, monkeypatch):
    def broken():
        raise ConfigurationError("private-token")

    monkeypatch.setattr(SourceSettings, "from_env", broken)
    with TestClient(create_app(settings=setup[0])) as client:
        assert client.get("/health/live").status_code == 200
        response = client.get("/health/ready")
        assert response.status_code == 503 and response.json()["checks"]["source_configuration"] is False
        response = client.post("/api/v1/reactions/search", json=request_body())
        assert response.status_code == 503 and "private-token" not in response.text
