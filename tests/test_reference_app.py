from unittest.mock import patch

import pandas as pd
from streamlit.testing.v1 import AppTest

from src.config import PROJECT_ROOT
from src.errors import CollectionError, CredentialError

APP = str(PROJECT_ROOT / "app/streamlit_app.py")
NEWS = [
    {
        "title": "India opens a new hospital",
        "link": "https://timesofindia.indiatimes.com/india/articleshow/1.cms",
    }
]


def test_reference_app_uses_real_binary_core():
    tweets = pd.DataFrame({"text": ["I love this wonderful news", "I hate this awful news"]})
    with (
        patch("src.fetch_news.fetch_top_news", return_value=NEWS),
        patch("src.fetch_tweets.fetch_tweets", return_value=tweets),
    ):
        app = AppTest.from_file(APP, default_timeout=90).run()
        app.button[0].click().run()
    assert not app.exception
    assert app.dataframe[0].value.sentiment.tolist() == ["Positive", "Negative"]


def test_reference_app_handles_news_outage():
    with patch(
        "src.fetch_news.fetch_top_news", side_effect=CollectionError("News is temporarily unavailable")
    ):
        app = AppTest.from_file(APP, default_timeout=90).run()
    assert not app.exception
    assert app.error[0].value == "News is temporarily unavailable"


def test_reference_app_handles_missing_credentials():
    with (
        patch("src.fetch_news.fetch_top_news", return_value=NEWS),
        patch("src.fetch_tweets.fetch_tweets", side_effect=CredentialError("X_BEARER_TOKEN is missing")),
    ):
        app = AppTest.from_file(APP, default_timeout=90).run()
        app.button[0].click().run()
    assert not app.exception
    assert "missing" in app.error[0].value
