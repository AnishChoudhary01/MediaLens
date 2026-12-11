"""Read only actual AT Protocol embed/facet fields; never substitute the requested headline."""

import re
from urllib.parse import urlsplit


def http_url(value):
    if not isinstance(value, str):
        return None
    try:
        parts = urlsplit(value)
        return (
            value
            if parts.scheme in {"http", "https"}
            and parts.hostname
            and not parts.username
            and not parts.password
            else None
        )
    except ValueError:
        return None


def post_context(post):
    record = post.get("record") if isinstance(post.get("record"), dict) else {}
    titles, urls, quotes = [], [], []
    quote_seen = False

    def inspect(embed, depth=0):
        nonlocal quote_seen
        if not isinstance(embed, dict) or depth > 4:
            return
        kind = embed.get("$type", "")
        if "embed.external" in kind:
            external = embed.get("external", {})
            if isinstance(external, dict):
                if isinstance(external.get("title"), str) and external["title"].strip():
                    titles.append(external["title"])
                if url := http_url(external.get("uri")):
                    urls.append(url)
        if "embed.recordWithMedia" in kind:
            inspect(embed.get("media"), depth + 1)
            inspect(embed.get("record"), depth + 1)
        elif "embed.record" in kind:
            quote_seen = True
            quoted = embed.get("record", {})
            if isinstance(quoted, dict) and quoted.get("$type", "").endswith("#viewRecord"):
                value = quoted.get("value", {})
                if isinstance(value, dict) and isinstance(value.get("text"), str):
                    quotes.append(value["text"])
                for child in quoted.get("embeds", []):
                    inspect(child, depth + 1)
            # viewBlocked/viewNotFound/viewDetached contain no usable event evidence.

    inspect(post.get("embed"))
    inspect(record.get("embed"))
    for facet in record.get("facets", []):
        if not isinstance(facet, dict):
            continue
        for feature in facet.get("features", []):
            if (
                isinstance(feature, dict)
                and feature.get("$type", "").endswith("facet#link")
                and (url := http_url(feature.get("uri")))
            ):
                urls.append(url)
    for candidate in re.findall(r"https?://[^\s<>]+", record.get("text", "")):
        if url := http_url(candidate.rstrip(".,!?)")):
            urls.append(url)
    reason = post.get("reason") if isinstance(post.get("reason"), dict) else {}
    explicit_repost = record.get("$type") == "app.bsky.feed.repost" or reason.get("$type", "").endswith(
        "#reasonRepost"
    )
    return {
        "context_origin": "bluesky_embed" if titles or urls or quotes else "unverified",
        "embedded_titles": list(dict.fromkeys(titles)),
        "quoted_text": "\n".join(dict.fromkeys(quotes)),
        "external_urls": list(dict.fromkeys(urls)),
        "record_kind": "protocol_repost" if explicit_repost else "quote_post" if quote_seen else "post",
    }
