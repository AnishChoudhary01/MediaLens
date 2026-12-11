from datetime import datetime

import pytest

from src.timestamps import IST, extract_publish_time, parse_time


@pytest.mark.parametrize(
    "text,expected",
    [
        ("Updated: Oct 6, 2025, 2:45 PM IST", (2025, 10, 6, 14, 45)),
        ("Published: October 6, 2025, 2:45 PM", (2025, 10, 6, 14, 45)),
        ("6 Oct 2025, 3:15 PM", (2025, 10, 6, 15, 15)),
        ("06/10/2025 02:45 PM", (2025, 10, 6, 14, 45)),
        ("2025-10-06T09:00:00Z", (2025, 10, 6, 14, 30)),
        ("2025-10-06 14:30:00", (2025, 10, 6, 14, 30)),
        ("Author / TNN / Dec 11, 2026, 11:22 IST", (2026, 12, 11, 11, 22)),
    ],
)
def test_formats_are_aware_and_preserve_date_and_meridiem(text, expected):
    assert parse_time(text) == datetime(*expected, tzinfo=IST)


@pytest.mark.parametrize("value", [None, "", "no date", "February 31, 2025, 2:45 PM", 123])
def test_bad_dates_return_none(value):
    assert parse_time(value) is None


def test_metadata_and_fallback_use_full_match():
    html = '<meta property="article:published_time" content="2025-10-06T09:00:00Z"><p>Old Oct 1, 2020</p>'
    assert extract_publish_time(html) == "2025-10-06T09:00:00Z"
    assert extract_publish_time("<p>Updated 2025-10-06</p>") == "2025-10-06"
    assert (
        extract_publish_time(
            '<script type="application/ld+json">{"@graph":[{"datePublished":"2025-10-06T09:00:00Z"}]}</script>'
        )
        == "2025-10-06T09:00:00Z"
    )
