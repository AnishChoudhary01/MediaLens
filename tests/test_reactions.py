from dataclasses import replace
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
import requests
import tweepy

from src.config import get_settings
from src.errors import CollectionError, CredentialError, RateLimitError, ValidationError
from src.fetch_tweets import TimeoutSession, fetch_tweets, preprocess_query


def client_with(texts):
    client = Mock()
    client.search_recent_tweets.return_value = SimpleNamespace(
        data=[SimpleNamespace(text=t) for t in texts] or None, errors=None
    )
    return client


def test_short_acronyms_and_query_grouping():
    assert preprocess_query("AI US UK") == "ai us (uk)"
    query = preprocess_query("India opens new hospital in Mumbai")
    assert query.startswith("india opens (")
    assert " OR " in query
    assert preprocess_query("India India opens opens") == "india opens"


@pytest.mark.parametrize("value", [None, "", "the and with from", "😀", "a" * 10001])
def test_invalid_queries(value):
    with pytest.raises(ValidationError):
        preprocess_query(value)


@pytest.mark.parametrize("count", [0, -1, 101, True, 1.5])
def test_invalid_counts(count):
    with pytest.raises(ValidationError):
        fetch_tweets("India opens a new hospital", count, client=Mock())


def test_small_request_respects_api_minimum_and_requested_return_count():
    client = client_with(["I love this news"] * 10)
    result = fetch_tweets("India opens a new hospital", 1, client=client)
    assert len(result) == 1
    args = client.search_recent_tweets.call_args.kwargs
    assert args["max_results"] == 10
    assert args["query"].endswith(") lang:en -is:retweet")


def test_empty_response_is_schema_stable():
    frame = fetch_tweets("India opens a new hospital", client=client_with([]))
    assert frame.empty and frame.columns.tolist() == ["text"]


def test_missing_credentials(monkeypatch):
    monkeypatch.setattr("src.fetch_tweets.get_settings", lambda: replace(get_settings(), x_bearer_token=""))
    with pytest.raises(CredentialError, match="missing"):
        fetch_tweets("India opens a new hospital")


@pytest.mark.parametrize(
    "status,exception,expected",
    [
        (401, tweepy.Unauthorized, CredentialError),
        (403, tweepy.Forbidden, CredentialError),
        (429, tweepy.TooManyRequests, RateLimitError),
        (500, tweepy.TwitterServerError, CollectionError),
    ],
)
def test_service_errors_never_echo_credentials(status, exception, expected):
    response = requests.Response()
    response.status_code = status
    response._content = b'{"detail":"private-bearer-token"}'
    client = client_with([])
    client.search_recent_tweets.side_effect = exception(response)
    with pytest.raises(expected) as error:
        fetch_tweets("India opens a new hospital", client=client)
    assert "private-bearer-token" not in str(error.value)


def test_transport_timeout_is_installed(monkeypatch):
    captured = {}

    def request(self, method, url, **kwargs):
        captured.update(kwargs)
        return "ok"

    monkeypatch.setattr(requests.Session, "request", request)
    with TimeoutSession(7) as session:
        assert session.get("https://example.com") == "ok"
    assert captured["timeout"] == 7


def test_reaction_timeout():
    client = client_with([])
    client.search_recent_tweets.side_effect = requests.Timeout("secret")
    with pytest.raises(CollectionError, match="timed out"):
        fetch_tweets("India opens a new hospital", client=client)
