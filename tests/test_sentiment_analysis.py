"""Synthetic source records, real quality processing and explicit bundled-model inference tests."""

import copy
import json
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone

import pandas as pd
import pytest
from fastapi.testclient import TestClient

from backend.app.collections import CollectionStore
from backend.app.errors import APIProblem
from backend.app.main import create_app
from backend.app.profiles import event_id_for
from backend.app.schemas import AnalysisResponse
from backend.app.settings import APISettings
from src.errors import ModelError
from src.reactions.models import EventProfile, SourceRecord, TermGroup
from src.reactions.service import ReactionService
from src.reactions.settings import SourceSettings
from src.sentiment_analysis import SentimentAnalyzer, eligible, english_gate


PROFILE = EventProfile(
    event_id_for("https://example.invalid/sentiment-unit"),
    "Pad Go 2r launch",
    "https://example.invalid/sentiment-unit",
    (TermGroup("product", ("Pad Go 2r",)),),
    (TermGroup("launch", ("launch",)),),
    ("Pad Go 2r launch",),
)


class SyntheticAdapter:
    def collect(self, event):
        texts = [
            "I love this wonderful news",
            "I hate this awful news",
            "I think यह बहुत अच्छी खबर है",
            "I think yeh bahut accha hai",
            "I think esta noticia es muy triste y no me gusta nada",
            "Pad Go 2r launch officially announced",
            "I love it",
            "I love this wonderful news indeed",
            "I hate this awful news indeed",
        ]
        rows = [
            SourceRecord(
                "youtube",
                str(i),
                event["id"],
                text,
                datetime.now(timezone.utc).isoformat(),
                2,
                "https://example.invalid/comment",
                context_title=event["title"],
                context_origin="youtube_video",
                language_label="Hindi_candidate" if i == 7 else "",
                declared_languages=["hi"] if i == 8 else [],
            )
            for i, text in enumerate(texts)
        ]
        return rows, {"status": "ok", "fixture": "synthetic-not-live"}


def factory(**kwargs):
    return ReactionService(**kwargs, adapters={"youtube": SyntheticAdapter()})


@pytest.fixture
def batch():
    with factory(settings=SourceSettings()) as service:
        return json.loads(json.dumps(service.collect(PROFILE, sources=("youtube",)).to_dict()))


def reviewed_keys(batch):
    return {(r["platform"], r["reaction_id"]) for r in batch["records"] if eligible(r)}


@pytest.fixture
def app_settings(tmp_path):
    path = tmp_path / "events.json"
    path.write_text(json.dumps([PROFILE.to_dict()]), encoding="utf-8")
    return APISettings(profile_path=path)


def test_real_model_only_receives_reviewed_eligible_english_and_preserves_batch(batch):
    before = copy.deepcopy(batch)
    result = SentimentAnalyzer().analyze(batch, reviewed_keys(batch))
    assert result["batch"] == before == batch
    assert result["counts"]["analyzed"] == 2
    assert [o["sentiment"] for o in result["outcomes"][:2]] == ["Positive", "Negative"]
    assert result["counts"]["Positive"] == result["counts"]["Negative"] == 1
    assert result["counts"]["skipped"] == 7
    assert result["outcomes"][0]["reviewed"] and batch["records"][0]["quality"]["needs_review"]
    for outcome in result["outcomes"][2:]:
        assert outcome["sentiment"] is None and outcome["reason"]


def test_no_review_does_not_load_or_call_model(batch):
    def forbidden(texts):
        pytest.fail("Unreviewed text reached predictor")

    result = SentimentAnalyzer(forbidden).analyze(batch, set())
    assert result["status"] == "insufficient_data" and result["counts"]["analyzed"] == 0
    assert all(o["sentiment"] is None for o in result["outcomes"])


def test_noneligible_cannot_be_promoted_by_review_selection(batch):
    def forbidden(texts):
        pytest.fail("News relay reached predictor")

    result = SentimentAnalyzer(forbidden).analyze(batch, {("youtube", "5")})
    assert result["outcomes"][5]["reason"] == "not_eligible"
    assert not result["outcomes"][5]["reviewed"]


def test_chunked_inference_has_maximum_100_and_preserves_order(batch):
    records = []
    for i in range(205):
        row = copy.deepcopy(batch["records"][0])
        row["reaction_id"] = str(i)
        records.append(row)
    batch["records"] = records
    calls = []

    def predictor(texts):
        calls.append(len(texts))
        return pd.DataFrame({"text": texts, "sentiment": ["Positive"] * len(texts)})

    result = SentimentAnalyzer(predictor).analyze(batch, reviewed_keys(batch))
    assert calls == [100, 100, 5] and result["counts"]["analyzed"] == 205
    assert [o["reaction_id"] for o in result["outcomes"]] == [str(i) for i in range(205)]


@pytest.mark.parametrize("label", ["Neutral", "Agree", "Disagree", 0, None])
def test_invalid_model_labels_fail_atomically(batch, label):
    def bad(texts):
        return pd.DataFrame({"text": texts, "sentiment": [label] * len(texts)})

    with pytest.raises(ModelError):
        SentimentAnalyzer(bad).analyze(batch, {("youtube", "0")})


def test_model_output_text_mismatch_rejected(batch):
    with pytest.raises(ModelError):
        SentimentAnalyzer(lambda texts: pd.DataFrame({"text": ["wrong"], "sentiment": ["Positive"]})).analyze(
            batch, {("youtube", "0")}
        )


@pytest.mark.parametrize(
    "text",
    [
        "",
        "123 😀",
        "https://example.invalid",
        "a" * 10001,
        "Hello दुनिया",
        "This is bahut good news for everyone",
        "I love it",
    ],
)
def test_invalid_mixed_and_ambiguous_text_abstains(batch, text):
    row = copy.deepcopy(batch["records"][0])
    row["original_text"] = text
    assert english_gate(row) is not None


def test_collection_snapshot_expiry_capacity_and_copy_isolation(batch):
    now = [0]
    store = CollectionStore(ttl=10, max_entries=1, clock=lambda: now[0])
    first = store.put(batch)
    fetched = store.get(first)
    fetched["records"][0]["quality"]["eligible_reaction"] = False
    assert store.get(first)["records"][0]["quality"]["eligible_reaction"]
    second = store.put(batch)
    with pytest.raises(APIProblem):
        store.get(first)
    now[0] = 10
    with pytest.raises(APIProblem):
        store.get(second)
    assert CollectionStore(max_bytes=1).put(batch) is None


def test_collection_concurrent_puts_are_bounded_and_unique(batch):
    store = CollectionStore(max_entries=20)
    with ThreadPoolExecutor(max_workers=4) as pool:
        tokens = list(pool.map(lambda _: store.put(batch), range(30)))
    assert len(set(tokens)) == 30 and len(store._entries) == 20


def test_complete_http_collection_review_inference_workflow(app_settings):
    with TestClient(
        create_app(settings=app_settings, source_settings=SourceSettings(), reaction_factory=factory)
    ) as client:
        response = client.post(
            "/api/v1/reactions/search", json={"event_id": PROFILE.id, "sources": ["youtube"]}
        )
        assert response.status_code == 200
        batch = response.json()
        token = response.headers["X-Collection-ID"]
        keys = [
            {"platform": platform, "reaction_id": identifier} for platform, identifier in reviewed_keys(batch)
        ]
        predicted = client.post(
            "/api/v1/sentiment/analyze",
            json={"collection_id": token, "reviewed_reactions": keys, "review_confirmed": True},
        )
        assert predicted.status_code == 200, predicted.text
        value = predicted.json()
        assert value["batch"] == batch and value["counts"]["Positive"] == value["counts"]["Negative"] == 1
        AnalysisResponse.model_validate(value)
        # Original review-required flags cannot be cleared through analysis.
        assert value["batch"]["records"][0]["quality"]["needs_review"] is True


@pytest.mark.parametrize(
    "change",
    [
        {"review_confirmed": False},
        {"review_confirmed": 1},
        {"review_confirmed": "true"},
        {"text": "I love this"},
        {"quality": {"eligible_reaction": True}},
        {"model_dir": "secret"},
        {"reviewed_reactions": [{"platform": "youtube", "reaction_id": "0", "needs_review": False}]},
        {"reviewed_reactions": [{"platform": "youtube", "reaction_id": "0"}] * 2},
        {"reviewed_reactions": [{"platform": "x", "reaction_id": "0"}]},
    ],
)
def test_client_cannot_forge_text_flags_paths_or_review(app_settings, batch, change):
    store = CollectionStore()
    token = store.put(batch)

    def forbidden(texts):
        pytest.fail("Invalid request reached predictor")

    with TestClient(
        create_app(
            settings=app_settings,
            source_settings=SourceSettings(),
            collection_store=store,
            sentiment_analyzer=SentimentAnalyzer(forbidden),
        )
    ) as client:
        body = {
            "collection_id": token,
            "review_confirmed": True,
            "reviewed_reactions": [{"platform": "youtube", "reaction_id": "0"}],
            **change,
        }
        assert client.post("/api/v1/sentiment/analyze", json=body).status_code == 422


def test_missing_collection_and_foreign_record_ids_are_rejected(app_settings, batch):
    store = CollectionStore()
    token = store.put(batch)
    with TestClient(
        create_app(settings=app_settings, source_settings=SourceSettings(), collection_store=store)
    ) as client:
        assert client.post("/api/v1/sentiment/analyze", json={"collection_id": "a" * 32}).status_code == 404
        response = client.post(
            "/api/v1/sentiment/analyze",
            json={
                "collection_id": token,
                "review_confirmed": True,
                "reviewed_reactions": [{"platform": "bluesky", "reaction_id": "0"}],
            },
        )
        assert response.status_code == 422


def test_unavailable_model_returns_safe_503_without_partial_predictions(app_settings, batch, caplog):
    store = CollectionStore()
    token = store.put(batch)

    def broken(texts):
        raise ModelError("private-token")

    with TestClient(
        create_app(
            settings=app_settings,
            source_settings=SourceSettings(),
            collection_store=store,
            sentiment_analyzer=SentimentAnalyzer(broken),
        )
    ) as client:
        result = client.post(
            "/api/v1/sentiment/analyze",
            json={
                "collection_id": token,
                "review_confirmed": True,
                "reviewed_reactions": [{"platform": "youtube", "reaction_id": "0"}],
            },
        )
        assert result.status_code == 503 and result.json()["error"]["code"] == "model_unavailable"
        assert "private-token" not in result.text + caplog.text
        assert "outcomes" not in result.json()


def test_cors_exposes_collection_id(app_settings):
    settings = APISettings(app_settings.profile_path, ("http://localhost:5173",))
    with TestClient(
        create_app(settings=settings, source_settings=SourceSettings(), reaction_factory=factory)
    ) as client:
        response = client.post(
            "/api/v1/reactions/search",
            headers={"Origin": "http://localhost:5173"},
            json={"event_id": PROFILE.id, "sources": ["youtube"]},
        )
        assert "X-Collection-ID" in response.headers["access-control-expose-headers"]


def test_conflicting_language_evidence_cannot_be_overridden_by_english_declaration(batch):
    row = copy.deepcopy(batch["records"][0])
    row["declared_languages"] = ["en"]
    row["language_evidence"] = {"declared": ["hi"], "detected": "en"}
    assert english_gate(row) == "language_not_supported_or_uncertain"


def test_actual_missing_model_path_is_safe_503(app_settings, batch, tmp_path, monkeypatch):
    monkeypatch.setenv("MEDIALENS_MODEL_DIR", str(tmp_path / "missing-artifacts"))
    store = CollectionStore()
    token = store.put(batch)
    with TestClient(
        create_app(settings=app_settings, source_settings=SourceSettings(), collection_store=store)
    ) as client:
        response = client.post(
            "/api/v1/sentiment/analyze",
            json={
                "collection_id": token,
                "review_confirmed": True,
                "reviewed_reactions": [{"platform": "youtube", "reaction_id": "0"}],
            },
        )
        assert response.status_code == 503
        assert response.json()["error"]["code"] == "model_unavailable"
        assert "outcomes" not in response.json()
        assert store.get(token) == batch
