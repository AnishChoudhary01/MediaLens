"""Quality-rule unit examples, not live API observations or verified intent labels."""

from dataclasses import replace
from datetime import datetime, timedelta

import pytest

from src.errors import ValidationError
from src.reactions.models import EventProfile, SourceRecord, TermGroup
from src.reactions.quality import assess, canonical_article_url, match_text, phrase_hits, process_records

STAMP = "2026-12-11T07:00:00+00:00"


@pytest.fixture
def event():
    return EventProfile(
        "unit",
        "Javed Akhtar discusses young audiences",
        "https://news.example/story?id=1",
        (TermGroup("person", ("Javed Akhtar", "जावेद अख्तर")),),
        (TermGroup("age", ("young", "युवा")), TermGroup("audience", ("audience", "audiences", "दर्शक"))),
        ("Javed Akhtar young audiences",),
        excluded_topics=("visa", "poetry"),
    )


def record(text, **kwargs):
    values = dict(
        platform="bluesky",
        reaction_id="at://did:plc:unit/app.bsky.feed.post/unit",
        headline_id="unit",
        original_text=text,
        created_at=STAMP,
        likes=None,
        source_url="https://bsky.app/profile/unit.test/post/unit",
    )
    values.update(kwargs)
    return SourceRecord(**values)


def test_alias_groups_count_entities_not_spelling_variants(event):
    match = match_text("Javed Akhtar जावेद अख्तर poetry", event)
    assert len(match["entity_groups"]) == 1
    assert not match["matches_event"]


def test_all_event_groups_are_required(event):
    assert not match_text("Javed Akhtar meets a young poet", event)["matches_event"]
    assert match_text("Javed Akhtar discusses young audiences", event)["matches_event"]
    assert match_text("जावेद अख्तर युवा दर्शक", event)["matches_event"]


def test_token_boundaries_unicode_and_product_versions():
    assert phrase_hits("Airports are busy", ["AI"]) == []
    assert phrase_hits("Ｐａｄ Go 2r review", ["Pad Go 2r"]) == ["Pad Go 2r"]
    assert phrase_hits("Pad Go 2 review", ["Pad Go 2r"]) == []


def test_linked_personal_comment_is_not_automatically_a_news_relay(event):
    value = record("I disagree with this decision", external_urls=[event.url], context_origin="bluesky_embed")
    quality = assess(value, event)
    assert quality["event_relevance"] == "context_match"
    assert quality["content_type"] == "reaction_candidate"
    assert quality["eligible_reaction"]


def test_link_only_share_is_not_a_personal_reaction(event):
    value = record(event.url, external_urls=[event.url], context_origin="bluesky_embed")
    assert assess(value, event)["content_type"] == "news_relay"
    assert not assess(value, event)["eligible_reaction"]


def test_requested_headline_is_never_bluesky_evidence(event):
    value = record("I disagree with this decision", context_title=event.title)
    quality = assess(value, event)
    assert quality["event_relevance"] == "uncertain"
    assert not quality["eligible_reaction"]


def test_unrelated_story_about_same_person_is_excluded(event):
    value = record("Javed Akhtar should discuss his visa refusal")
    assert assess(value, event)["event_relevance"] == "off_topic"
    assert not assess(value, event)["eligible_reaction"]


def test_mixed_events_abstain_even_with_all_event_keywords(event):
    value = record("I think Javed Akhtar should discuss young audiences and his visa refusal")
    quality = assess(value, event)
    assert quality["event_relevance"] == "uncertain"
    assert not quality["eligible_reaction"]


def test_short_comment_uses_actual_video_context(event):
    value = record(
        "I disagree",
        platform="youtube",
        context_title=event.title,
        context_origin="youtube_video",
        context_url="https://www.youtube.com/watch?v=unit",
    )
    assert assess(value, event)["eligible_reaction"]
    assert not assess(replace(value, context_origin="unverified"), event)["eligible_reaction"]


@pytest.mark.parametrize(
    "text",
    [
        "Great commentary",
        "Full review please",
        "Editor bada kharaab hai",
        "What tablet have you been using recently?",
    ],
)
def test_creator_feedback_is_kept_but_not_a_reaction_candidate(event, text):
    value = record(text, platform="youtube", context_title=event.title, context_origin="youtube_video")
    quality = assess(value, event)
    assert quality["content_type"] == "creator_feedback"
    assert not quality["eligible_reaction"]


def test_quoted_subjectivity_is_not_attributed_to_person_sharing_it(event):
    value = record(
        'Javed Akhtar said: "I think young audiences should get better films."',
        external_urls=[event.url],
        context_origin="bluesky_embed",
    )
    quality = assess(value, event)
    assert quality["content_type"] == "news_relay"
    assert not quality["eligible_reaction"]


def test_quote_post_own_commentary_can_be_eligible(event):
    value = record(
        "I think this is unfair",
        quoted_text=event.title,
        context_origin="bluesky_embed",
        record_kind="quote_post",
    )
    assert assess(value, event)["eligible_reaction"]
    # The quoted speaker's commentary never leaks into authorship.
    value = replace(value, original_text="Read this", quoted_text=event.title + " I disagree")
    assert not assess(value, event)["eligible_reaction"]


def test_mixed_news_and_own_commentary_is_a_review_bucket(event):
    value = record(
        "Javed Akhtar announces a focus on young audiences. I think this is unfair https://news.example/story?id=1",
        external_urls=[event.url],
        context_origin="bluesky_embed",
    )
    quality = assess(value, event)
    assert quality["content_type"] == "mixed_news_and_reaction"
    assert quality["needs_review"] and not quality["eligible_reaction"]


def test_native_repost_count_is_not_repost_identity(event):
    value = record("I think Javed Akhtar should listen to young audiences", reposts=100)
    assert assess(value, event)["content_type"] == "reaction_candidate"
    assert assess(replace(value, record_kind="protocol_repost"), event)["content_type"] == "repost"


def test_headline_copy_with_question_is_not_own_opinion(event):
    title = "Why should Javed Akhtar listen to young audiences?"
    value = record(title, embedded_titles=[title], context_origin="bluesky_embed")
    assert assess(value, event)["content_type"] == "news_relay"


@pytest.mark.parametrize("stamp", [None, "bad date", "2026-12-11T07:00:00"])
def test_missing_or_naive_timestamps_abstain(event, stamp):
    value = record("I think Javed Akhtar should listen to young audiences", created_at=stamp)
    assert not assess(value, event)["eligible_reaction"]


def test_collection_window_excludes_old_or_future_records(event):
    now = datetime.fromisoformat(STAMP)
    value = record("I think Javed Akhtar should listen to young audiences")
    assert assess(value, event, since=now - timedelta(days=1), until=now + timedelta(minutes=1))[
        "eligible_reaction"
    ]
    assert not assess(value, event, since=now + timedelta(days=1))["eligible_reaction"]
    assert not assess(value, event, until=now - timedelta(days=1))["eligible_reaction"]


def test_exact_article_url_preserves_identity_query(event):
    assert canonical_article_url(event.url + "&utm_source=unit#fragment") == canonical_article_url(event.url)
    value = record(
        "I think this is unfair",
        external_urls=["https://news.example/story?id=2"],
        context_origin="bluesky_embed",
    )
    assert not assess(value, event)["eligible_reaction"]
    assert canonical_article_url("https://user:secret@news.example/story") == ""


def test_empty_dedup_and_emoji_preservation(event):
    originals = [
        record("❤", reaction_id="1"),
        record("😂", reaction_id="2"),
        record("❤", reaction_id="3"),
        record(" ", reaction_id="4"),
    ]
    clean, removed = process_records(originals, event)
    assert [r["original_text"] for r in clean] == ["❤", "😂"]
    assert removed == {"duplicate": 1, "empty": 1}
    assert all("quality" not in value.__dict__ for value in originals)


def test_promotion_is_retained_separately(event):
    clean, _ = process_records(
        [
            record(
                "Join my Telegram! I think this is great",
                platform="youtube",
                context_title=event.title,
                context_origin="youtube_video",
            )
        ],
        event,
    )
    assert clean[0]["quality"]["content_type"] == "promotion"
    assert not clean[0]["quality"]["eligible_reaction"]


@pytest.mark.parametrize(
    "patch",
    [
        {"queries": "person"},
        {"entity_groups": []},
        {"minimum_entities": True},
        {"url": "https://user:secret@example.com"},
        {"queries": ["x" * 201]},
    ],
)
def test_profiles_validate_before_network(event, patch):
    payload = event.to_dict()
    import json

    payload = json.loads(json.dumps(payload))
    payload.update(patch)
    with pytest.raises(ValidationError):
        EventProfile.from_dict(payload)


def test_invalid_aliases_rejected():
    with pytest.raises(ValidationError):
        TermGroup("invalid", ("---",))


def test_long_unrelated_comment_does_not_inherit_video_match(event):
    text = "I think shops should print less advertising on their paper bags because all of those bags are thrown away on the road by shoppers every day"
    value = record(text, platform="youtube", context_title=event.title, context_origin="youtube_video")
    quality = assess(value, event)
    assert quality["event_relevance"] == "uncertain"
    assert not quality["eligible_reaction"]


def test_long_contextual_comment_with_profile_vocabulary_is_retained(event):
    event = replace(event, context_terms=("films",))
    text = "I think this is an important concern because the films we watch today should reflect the lives of ordinary people and give them something useful to discuss"
    value = record(text, platform="youtube", context_title=event.title, context_origin="youtube_video")
    assert assess(value, event)["eligible_reaction"]
    assert assess(value, event)["needs_review"]


def test_unattributed_courtesy_is_not_automatically_an_event_reaction(event):
    value = record(
        "Thank you Alex", platform="youtube", context_title=event.title, context_origin="youtube_video"
    )
    assert assess(value, event)["content_type"] == "uncertain"
    assert not assess(value, event)["eligible_reaction"]


def test_news_engagement_prompt_is_not_authored_opinion(event):
    value = record(
        "Javed Akhtar announces a focus on young audiences. What's your take? Share your thoughts below!"
    )
    assert assess(value, event)["content_type"] == "news_relay"
    assert not assess(value, event)["eligible_reaction"]


def test_personal_purchase_solicitation_is_a_separate_bucket(event):
    value = record(
        "Please give me the tablet; it should help me study",
        platform="youtube",
        context_title=event.title,
        context_origin="youtube_video",
    )
    assert assess(value, event)["content_type"] == "personal_request"
    assert not assess(value, event)["eligible_reaction"]


def test_match_previews_do_not_satisfy_an_outcome_profile():
    event = EventProfile(
        "sports",
        "Gukesh loses the world championship",
        "",
        (TermGroup("player_one", ("Gukesh",)), TermGroup("player_two", ("Sindarov",))),
        (
            TermGroup("event", ("world championship",)),
            TermGroup("outcome", ("lost", "loses", "new world champion")),
        ),
        ("Gukesh Sindarov world championship",),
        minimum_entities=2,
    )
    value = record("Gukesh must win; Sindarov must not lose the world championship")
    assert not assess(value, event)["eligible_reaction"]


def test_rules_version_consistent(event):
    from src.reactions.models import RULES_VERSION

    assert (
        assess(record("I think Javed Akhtar should listen to young audiences"), event)["rules_version"]
        == RULES_VERSION
    )


def test_reviewed_championship_profile_accepts_completed_result_congratulations():
    import json
    from pathlib import Path

    profiles = json.loads(
        (Path(__file__).resolve().parents[1] / "experiments/reaction_quality/profiles.json").read_text(
            encoding="utf-8"
        )
    )
    event = EventProfile.from_dict(next(p for p in profiles if p["id"] == "sports"))
    value = record("Congratulations to Sindarov on winning the World Chess Championship, defeating Gukesh")
    assert assess(value, event)["eligible_reaction"]
    preview = record("In one hour the world championship ends: Gukesh must win and Sindarov must not lose")
    assert not assess(preview, event)["eligible_reaction"]
