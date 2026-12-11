from unittest.mock import Mock

import pytest
import requests

from src.errors import CollectionError, ValidationError
from src.fetch_news import extract_articles, fetch_top_news
from src.http import get_toi_html, toi_url


def response(text="", status=200, location=None):
    result = requests.Response()
    result.status_code = status
    result._content = text.encode()
    result.encoding = "utf-8"
    if location:
        result.headers["Location"] = location
    return result


@pytest.mark.parametrize(
    "url",
    [
        "https://timesofindia.evil.example/a",
        "https://timesofindia.indiatimes.com.evil/a",
        "https://user:secret@timesofindia.indiatimes.com/a",
        "javascript:alert(1)",
        "https://timesofindia.indiatimes.com:9000/a",
        "https://evil.example/a",
        "",
        "https://timesofindia.indiatimes.com/a b",
    ],
)
def test_reject_unsafe_urls(url):
    with pytest.raises(ValidationError):
        toi_url(url)


def test_relative_and_canonical_urls():
    assert (
        toi_url("/india/x/articleshow/123.cms?utm_source=foo#fragment")
        == "https://timesofindia.indiatimes.com/india/x/articleshow/123.cms"
    )
    assert toi_url("//timesofindia.indiatimes.com/india") == "https://timesofindia.indiatimes.com/india"


def test_article_filtering_title_selection_and_deduplication():
    html = """<a href='/sports/points-table'>T20 World Cup Points Table</a>
    <a href='/india/story/articleshow/1.cms?utm=x'><h3>India opens a new hospital</h3><p>An unrelated summary appended here</p></a>
    <a href='/india/story/articleshow/1.cms'>Duplicated URL has another title</a>
    <a href='/india/other/articleshow/2.cms'>India opens a new hospital</a>
    <a href='https://timesofindia.evil.example/india/articleshow/4.cms'>A malicious external article here</a>
    <a href='/india/another/articleshow/3.cms' title='A second valid news headline'>Photo</a>"""
    articles = extract_articles(html)
    assert [a["title"] for a in articles] == ["India opens a new hospital", "A second valid news headline"]
    assert all("?" not in a["link"] for a in articles)


@pytest.mark.parametrize(
    "category,limit", [("bogus", 5), (None, 5), ("india", 0), ("india", 101), ("india", True)]
)
def test_invalid_collection_parameters(category, limit):
    with pytest.raises(ValidationError):
        fetch_top_news(category, limit)


@pytest.mark.parametrize("failure", [requests.Timeout("secret"), requests.ConnectionError("secret")])
def test_network_errors_are_actionable_and_sanitized(failure):
    session = Mock()
    session.get.side_effect = failure
    with pytest.raises(CollectionError, match="try again later") as error:
        fetch_top_news(session=session)
    assert "secret" not in str(error.value)
    assert session.get.call_args.kwargs["timeout"] > 0
    assert session.get.call_args.kwargs["allow_redirects"] is False


@pytest.mark.parametrize("status", [403, 429, 500])
def test_http_status_failures(status):
    session = Mock()
    session.get.return_value = response("error", status)
    with pytest.raises(CollectionError):
        get_toi_html("/india", session=session)


def test_redirect_host_is_validated_before_following():
    session = Mock()
    session.get.return_value = response(status=302, location="https://evil.example/a")
    with pytest.raises(CollectionError, match="outside"):
        get_toi_html("/india", session=session)
    assert session.get.call_count == 1


def test_success_and_safe_redirect():
    session = Mock()
    session.get.side_effect = [
        response(status=302, location="/world"),
        response("<a href='/world/x/articleshow/1.cms'>A valid world news headline</a>"),
    ]
    assert len(fetch_top_news("world", session=session)) == 1
    assert session.get.call_count == 2


def test_live_style_article_card_excludes_summary_and_topic_shortcut():
    html = """<a href='/india/shortcut/articleshow/9.cms'>Short topic keyword label</a>
    <a href='/india/story/articleshow/1.cms'><div>India / Dec 11, 2026</div><div class='IhGTd'>India opens a new hospital</div><p>A very long summary should never become part of the headline</p></a>"""
    assert extract_articles(html, limit=1) == [
        {
            "title": "India opens a new hospital",
            "link": "https://timesofindia.indiatimes.com/india/story/articleshow/1.cms",
        }
    ]


@pytest.mark.parametrize(
    "headline_html",
    [
        "<h5>A valid technology news headline</h5>",
        "<figcaption>A valid technology news headline</figcaption>",
        "<div class='Kt6Pm'>A valid technology news headline</div>",
    ],
)
def test_category_card_variants_exclude_summary(headline_html):
    html = f"<a href='/technology/story/articleshow/1.cms'><img alt=''> {headline_html}<p>This summary is not part of the headline</p></a>"
    assert extract_articles(html)[0]["title"] == "A valid technology news headline"
