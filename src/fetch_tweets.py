"""Bounded X recent search. Credentials never appear in returned errors."""

import re

import pandas as pd
import requests
import tweepy
from sklearn.feature_extraction.text import ENGLISH_STOP_WORDS

from src.config import get_settings
from src.errors import CollectionError, CredentialError, RateLimitError, ValidationError


class TimeoutSession(requests.Session):
    def __init__(self, timeout):
        super().__init__()
        self.timeout = timeout

    def request(self, method, url, **kwargs):
        kwargs.setdefault("timeout", self.timeout)
        return super().request(method, url, **kwargs)


def preprocess_query(text):
    if not isinstance(text, str) or not text.strip() or len(text) > 10000:
        raise ValidationError("A nonempty headline of at most 10000 characters is required.")
    tokens = re.findall(r"[A-Za-z][A-Za-z0-9]*", text)
    words = list(
        dict.fromkeys(
            w.lower()
            for w in tokens
            if 2 <= len(w) <= 40
            and (w.lower() not in ENGLISH_STOP_WORDS or w in {"AI", "US", "UK", "UN", "EU"})
        )
    )[:8]
    if not words:
        raise ValidationError("The headline contains no usable English search terms.")
    # At least two topic terms must co-occur; avoid a broad OR over every generic word.
    query = " ".join(words[:2])
    if len(words) > 2:
        query += " (" + " OR ".join(words[2:]) + ")"
    return query


def fetch_tweets(news_title, count=50, *, client=None):
    if type(count) is not int or not 1 <= count <= 100:
        raise ValidationError(
            "Tweet count must be an integer between 1 and 100; pagination is not supported."
        )
    query = preprocess_query(news_title)
    owns_client = client is None
    if owns_client:
        settings = get_settings()
        if not settings.x_bearer_token:
            raise CredentialError(
                "X_BEARER_TOKEN is missing. Configure it in the project .env or process environment."
            )
        client = tweepy.Client(bearer_token=settings.x_bearer_token, wait_on_rate_limit=False)
        client.session.close()
        client.session = TimeoutSession(settings.request_timeout)
    try:
        response = client.search_recent_tweets(
            query=f"({query}) lang:en -is:retweet",
            max_results=max(10, count),
            tweet_fields=["text"],
            sort_order="relevancy",
        )
        if response.errors and not response.data:
            raise CollectionError("X returned errors without usable reactions.")
        data = [tweet.text for tweet in (response.data or [])][:count]
        return pd.DataFrame(data, columns=["text"])
    except (tweepy.Unauthorized, tweepy.Forbidden) as error:
        raise CredentialError(
            "X rejected the credentials or this account lacks recent-search access. Check the token and API plan."
        ) from error
    except tweepy.TooManyRequests as error:
        raise RateLimitError("X rate limit or quota exceeded. Try again after the quota resets.") from error
    except (tweepy.TweepyException, requests.RequestException) as error:
        raise CollectionError(
            "Could not retrieve X reactions. The service is unavailable or the request timed out."
        ) from error
    finally:
        if owns_client:
            client.session.close()
