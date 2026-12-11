"""Explicit unit fixtures for official response shapes; never recorded as live results."""

from datetime import datetime, timezone
import json

import pytest
import requests

from src.reactions.bluesky import BlueskyCollector
from src.reactions.bluesky_context import post_context
from src.reactions.models import EventProfile, TermGroup
from src.reactions.transport import APIError, Transport
from src.reactions.youtube import YouTubeCollector


@pytest.fixture
def event():
    return EventProfile(
        "unit",
        "Pad Go 2r launch",
        "https://news.example/unit",
        (TermGroup("product", ("Pad Go 2r",)),),
        (TermGroup("launch", ("launch",)),),
        ("Pad Go 2r launch",),
    )


class FixtureTransport:
    def __init__(self, values):
        self.values = iter(values)
        self.invocations = []

    def request(self, platform, endpoint, **kwargs):
        self.invocations.append((platform, endpoint, kwargs))
        value = next(self.values)
        if isinstance(value, Exception):
            raise value
        return value


def post_fixture():
    return {
        "uri": "at://did:plc:unit/app.bsky.feed.post/unit",
        "author": {"handle": "unit.example"},
        "record": {
            "$type": "app.bsky.feed.post",
            "text": "I think this is too expensive",
            "createdAt": datetime.now(timezone.utc).isoformat(),
        },
        "repostCount": 99,
        "embed": {
            "$type": "app.bsky.embed.external#view",
            "external": {
                "uri": "https://news.example/unit",
                "title": "Pad Go 2r launch",
                "description": "Unit fixture",
            },
        },
    }


def test_actual_embed_fields_separated_from_authored_text():
    post = post_fixture()
    result = post_context(post)
    assert result["embedded_titles"] == ["Pad Go 2r launch"]
    assert result["external_urls"] == ["https://news.example/unit"]
    assert result["record_kind"] == "post"  # Engagement repostCount is NOT a repost reason.


def test_quote_with_media_and_unavailable_quotes():
    post = post_fixture()
    post["embed"] = {
        "$type": "app.bsky.embed.recordWithMedia#view",
        "media": post["embed"],
        "record": {
            "$type": "app.bsky.embed.record#view",
            "record": {"$type": "app.bsky.embed.record#viewRecord", "value": {"text": "Pad Go 2r launch"}},
        },
    }
    result = post_context(post)
    assert result["quoted_text"] == "Pad Go 2r launch"
    assert result["record_kind"] == "quote_post"
    post["embed"]["record"]["record"] = {
        "$type": "app.bsky.embed.record#viewBlocked",
        "uri": "at://unit/private",
    }
    assert post_context(post)["quoted_text"] == ""


def test_facet_links_are_captured_without_fetching():
    post = post_fixture()
    post.pop("embed")
    post["record"]["facets"] = [
        {"features": [{"$type": "app.bsky.richtext.facet#link", "uri": "https://news.example/unit"}]}
    ]
    assert post_context(post)["external_urls"] == ["https://news.example/unit"]


def test_bluesky_does_not_copy_requested_headline_into_context(event):
    transport = FixtureTransport([{"posts": [post_fixture()]}])
    collector = BlueskyCollector(transport, limit=1)
    collector.host = "https://api.bsky.app"
    records, metadata = collector.collect(event.collector_input())
    assert records[0].context_title == ""
    assert records[0].embedded_titles == ["Pad Go 2r launch"]
    assert records[0].original_text == "I think this is too expensive"
    assert metadata["status"] == "ok"


def test_malformed_bluesky_response_is_sanitized(event):
    transport = FixtureTransport([{"posts": "not-an-array"}])
    collector = BlueskyCollector(transport)
    collector.host = "https://api.bsky.app"
    records, metadata = collector.collect(event.collector_input())
    assert records == [] and metadata["status"] == "failed"
    assert metadata["errors"][0]["code"] == "invalid_response"


def test_youtube_title_gate_rejects_related_but_wrong_event(event):
    now = datetime.now(timezone.utc).isoformat()
    search = {
        "items": [
            {
                "id": {"videoId": "wrong"},
                "snippet": {"title": "Pad Go 2r old accessories", "channelId": "one", "publishedAt": now},
            },
            {
                "id": {"videoId": "right"},
                "snippet": {
                    "title": "Pad Go 2r launch",
                    "channelId": "two",
                    "channelTitle": "Unit Channel",
                    "publishedAt": now,
                },
            },
        ]
    }
    comments = {
        "items": [
            {
                "snippet": {
                    "totalReplyCount": 3,
                    "topLevelComment": {
                        "id": "unit-comment",
                        "snippet": {"textOriginal": "Too expensive", "publishedAt": now, "likeCount": 2},
                    },
                }
            }
        ]
    }
    transport = FixtureTransport([search, comments])
    records, metadata = YouTubeCollector(transport, "unit-key").collect(event.collector_input())
    assert [v["video_id"] for v in metadata["videos"]] == ["right"]
    assert records[0].context_origin == "youtube_video"
    assert records[0].replies == 3


@pytest.mark.parametrize("failure", ["comments_disabled", "network_or_timeout", "quota_or_rate_limit"])
def test_youtube_comment_failures_keep_diagnostics(event, failure):
    search = {
        "items": [
            {
                "id": {"videoId": "right"},
                "snippet": {
                    "title": "Pad Go 2r launch",
                    "channelId": "one",
                    "publishedAt": datetime.now(timezone.utc).isoformat(),
                },
            }
        ]
    }
    transport = FixtureTransport([search, APIError(failure)])
    records, metadata = YouTubeCollector(transport, "unit-key").collect(event.collector_input())
    assert records == []
    assert metadata["errors"][0]["code"] == failure


@pytest.mark.parametrize(
    "status,reason,expected",
    [
        (400, "keyInvalid", "credentials_or_api_access"),
        (403, "commentsDisabled", "comments_disabled"),
        (403, "quotaExceeded", "quota_or_rate_limit"),
        (429, "", "rate_limited"),
        (500, "", "upstream_error"),
    ],
)
def test_transport_error_classification_redacts_response_bodies(monkeypatch, status, reason, expected):
    response = requests.Response()
    response.status_code = status
    response._content = json.dumps(
        {"error": {"message": "unit-secret", "errors": [{"reason": reason}]}}
    ).encode()
    transport = Transport()
    monkeypatch.setattr(transport.session, "request", lambda *args, **kwargs: response)
    with pytest.raises(APIError) as error:
        transport.request(
            "youtube", "https://www.googleapis.com/youtube/v3/commentThreads", params={"key": "unit-secret"}
        )
    assert error.value.code == expected
    assert "unit-secret" not in str(error.value)
    assert "unit-secret" not in repr(transport.calls)
    transport.close()


def test_bluesky_rate_limit_blocks_followup_calls(event):
    transport = FixtureTransport([APIError("rate_limited", 429)])
    collector = BlueskyCollector(transport)
    collector.host = "https://api.bsky.app"
    collector.collect(event.collector_input())
    records, metadata = collector.collect(event.collector_input())
    assert records == [] and metadata["status"] == "blocked_previous_access_failure"
    assert len(transport.invocations) == 1
