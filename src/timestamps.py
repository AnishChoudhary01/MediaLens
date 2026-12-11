"""Explicit, timezone-aware TOI timestamp parsing; no locale-dependent guessing."""

import json
import re
from datetime import datetime, timedelta, timezone

from bs4 import BeautifulSoup

from src.http import get_toi_html

IST = timezone(timedelta(hours=5, minutes=30))
DATE_PATTERNS = (
    r"\d{4}-\d{2}-\d{2}(?:[T ]\d{2}:\d{2}(?::\d{2}(?:\.\d+)?)?(?:Z|[+-]\d{2}:?\d{2})?)?",
    r"[A-Za-z]{3,9}\s+\d{1,2},\s+\d{4}(?:,?\s+\d{1,2}:\d{2}(?:\s*[AP]M)?)?",
    r"\d{1,2}\s+[A-Za-z]{3,9}\s+\d{4}(?:,?\s+\d{1,2}:\d{2}(?:\s*[AP]M)?)?",
    r"\d{1,2}/\d{1,2}/\d{4}(?:\s+\d{1,2}:\d{2}(?:\s*[AP]M)?)?",
)
DATE_RE = re.compile("|".join(f"(?:{p})" for p in DATE_PATTERNS), re.I)


def parse_time(value):
    if not isinstance(value, str) or not value.strip():
        return None
    match = DATE_RE.search(value)
    if not match:
        return None
    text = re.sub(r"\s+", " ", match.group(0)).strip()
    try:
        result = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        result = None
        for date_format in ["%b %d, %Y", "%B %d, %Y", "%d %b %Y", "%d %B %Y", "%d/%m/%Y"]:
            for suffix in [", %I:%M %p", " %I:%M %p", ", %H:%M", " %H:%M", ""]:
                try:
                    result = datetime.strptime(text, date_format + suffix)
                    break
                except ValueError:
                    continue
            if result is not None:
                break
        if result is None:
            return None
    if result.tzinfo is None:
        result = result.replace(tzinfo=IST)
    return result.astimezone(IST)


def _json_dates(value):
    if isinstance(value, dict):
        for key in ["datePublished", "dateModified"]:
            if isinstance(value.get(key), str):
                yield value[key]
        for child in value.values():
            if isinstance(child, (dict, list)):
                yield from _json_dates(child)
    elif isinstance(value, list):
        for child in value:
            yield from _json_dates(child)


def extract_publish_time(html):
    soup = BeautifulSoup(html, "html.parser")
    candidates = []
    for node in soup.select(
        'meta[property="article:published_time"], meta[itemprop="datePublished"], time[datetime]'
    ):
        candidates.append(node.get("content") or node.get("datetime"))
    for node in soup.select('script[type="application/ld+json"]'):
        try:
            candidates.extend(_json_dates(json.loads(node.get_text())))
        except (ValueError, TypeError):
            continue
    for node in soup.select("div.YE9XG, div.byline, span.time_cptn, span[data-time]"):
        candidates.append(node.get("data-time") or node.get_text(" ", strip=True))
    for value in candidates:
        if parse_time(value) is not None:
            return value
    match = DATE_RE.search(soup.get_text(" ", strip=True))
    return match.group(0) if match else None


def get_publish_time(article_url):
    return extract_publish_time(get_toi_html(article_url))
