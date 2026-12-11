"""Offline unit examples only. These are not API responses or experimental observations."""

from dataclasses import replace

import pytest

from experiments.reaction_sources.common import Reaction, clean_records, language, queries_for, relevance
from experiments.reaction_sources.youtube import YouTubeCollector

HEADLINE = {
    "id": "unit_example",
    "title": "India opens a new hospital in Mumbai",
    "anchors": ["hospital", "Mumbai"],
    "link": "https://example.invalid/unit-only",
}


def example(text, identifier="unit-record"):
    return Reaction(
        platform="unit_example",
        reaction_id=identifier,
        headline_id="unit_example",
        original_text=text,
        created_at=None,
        likes=None,
        source_url="https://example.invalid/unit-only",
        context_url="https://example.invalid/unit-only",
    )


def test_cleaning_preserves_original_and_removes_duplicate_text():
    raw = "  Hospital   opens in Mumbai!  "
    records, counts = clean_records(
        [example(raw), example("hospital opens in mumbai!", "second-id"), example("", "empty")], HEADLINE
    )
    assert len(records) == 1
    assert records[0]["original_text"] == raw
    assert counts == {"duplicates_removed": 1, "empty_removed": 1}
    assert records[0]["likes"] is None


def test_same_id_is_not_counted_twice():
    cleaned, counts = clean_records(
        [example("A hospital opens in Mumbai"), example("Different text with the same ID")], HEADLINE
    )
    assert len(cleaned) == 1
    assert counts["duplicates_removed"] == 1


def test_platform_is_preserved_when_text_is_same():
    first = example("A hospital opens in Mumbai")
    second = replace(first, platform="other_unit_example")
    cleaned, _ = clean_records([first, second], HEADLINE)
    assert len(cleaned) == 2


@pytest.mark.parametrize(
    "text,expected",
    [
        ("यह एक महत्वपूर्ण खबर है", "Hindi_candidate"),
        ("bhai ye news bahut achhi hai", "Hinglish_candidate"),
        ("यह news बहुत important hai", "Hinglish_candidate"),
        ("good", "Unknown_or_short"),
        ("This is an important issue for the people living in our city", "English_candidate"),
    ],
)
def test_language_bins_remain_explicitly_uncertain(text, expected):
    label, evidence = language(text)
    assert label == expected
    assert "basis" in evidence


def test_relevance_requires_more_than_one_generic_match():
    assert relevance("This hospital in Mumbai is important", HEADLINE)["label"] == "lexical_match"
    assert relevance("Good news", HEADLINE)["label"] == "uncertain_or_no_direct_match"


def test_spam_flag_does_not_delete_original_content():
    cleaned, _ = clean_records([example("Earn money with a crypto giveaway")], HEADLINE)
    assert len(cleaned) == 1
    assert "possible_promotion_or_spam" in cleaned[0]["flags"]


def test_queries_are_bounded_and_derived_from_input():
    assert queries_for(HEADLINE)
    assert all(len(q) <= 200 for q in queries_for(HEADLINE))
    assert len(queries_for({**HEADLINE, "search_query": "hospital Mumbai", "hindi_query": "मुंबई अस्पताल"})) <= 3


def test_missing_youtube_key_does_not_make_request():
    class NoCalls:
        def request(self, *args, **kwargs):
            raise AssertionError("Missing credentials must pause before requests")

    records, result = YouTubeCollector(NoCalls(), "").collect(HEADLINE)
    assert records == []
    assert result["status"] == "blocked_missing_credentials"
    assert result["reactions_retrieved"] is None


def test_entity_match_does_not_imply_same_event():
    headline = {
        "title": "Javed Akhtar explains why Bollywood is chasing young audiences",
        "anchors": ["Javed", "Akhtar"],
        "event_terms": ["audience", "consumer"],
    }
    old_interview = relevance("Javed Akhtar talks about poetry", headline)
    event = relevance("Javed Akhtar explains changing audience preferences", headline)
    assert old_interview["label"] == "lexical_match"
    assert old_interview["event_hits"] == []
    assert event["event_hits"] == ["audience"]


def test_lexical_score_is_bounded():
    assert 0 <= relevance(HEADLINE["title"], HEADLINE)["score"] <= 1


def test_fault_injected_timeout_never_persists_secrets(monkeypatch):
    # No API response is manufactured; this is an offline transport-failure unit test.
    import requests
    from experiments.reaction_sources.common import APIError, Transport

    transport = Transport()

    def timeout(*args, **kwargs):
        raise requests.Timeout("key=unit-secret-value")

    monkeypatch.setattr(transport.session, "request", timeout)
    with pytest.raises(APIError, match="network_or_timeout") as error:
        transport.request(
            "youtube", "https://www.googleapis.com/youtube/v3/search", params={"key": "unit-secret-value"}
        )
    assert "unit-secret-value" not in str(error.value)
    assert "unit-secret-value" not in repr(transport.calls)
    assert transport.calls[0]["error"] == "network_or_timeout"
    transport.close()
