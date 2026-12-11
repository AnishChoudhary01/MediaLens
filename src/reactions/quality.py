"""Auditable rules with abstention. Categories are candidates, never verified human intent."""

import hashlib
import html
import re
import unicodedata
from collections import Counter
from dataclasses import asdict
from datetime import datetime, timezone
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from src.reactions.models import RULES_VERSION, EventProfile, SourceRecord


def normalized(text):
    text = unicodedata.normalize("NFKC", html.unescape(text)).casefold()
    return " ".join(
        "".join(c if unicodedata.category(c)[0] in {"L", "M", "N"} else " " for c in text).split()
    )


def phrase_hits(text, terms):
    body = " " + normalized(text) + " "
    return [term for term in terms if " " + normalized(term) + " " in body]


def group_hits(text, groups):
    return {group.name: hits for group in groups if (hits := phrase_hits(text, group.aliases))}


def canonical_article_url(url):
    try:
        parts = urlsplit(url)
        if parts.scheme not in {"https", "http"} or not parts.hostname or parts.username or parts.password:
            return ""
        query = [
            (k, v)
            for k, v in parse_qsl(parts.query, keep_blank_values=True)
            if not k.lower().startswith("utm_") and k.lower() not in {"fbclid", "gclid"}
        ]
        return urlunsplit(
            ("https", parts.netloc.casefold(), parts.path.rstrip("/"), urlencode(sorted(query)), "")
        )
    except (TypeError, ValueError):
        return ""


def match_text(text, profile):
    entities = group_hits(text, profile.entity_groups)
    events = group_hits(text, profile.event_groups)
    identity_and_event = len(entities) >= profile.minimum_entities and len(events) == len(
        profile.event_groups
    )
    conflicts = phrase_hits(text, profile.excluded_topics)
    return {
        "matches_event": identity_and_event and not conflicts,
        "matches_identity_and_event": identity_and_event,
        "conflicting_terms": conflicts,
        "entity_groups": entities,
        "event_groups": events,
    }


def parse_timestamp(value):
    if not isinstance(value, str):
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        return parsed.astimezone(timezone.utc) if parsed.tzinfo is not None else None
    except ValueError:
        return None


def event_relevance(record, profile, *, since=None, until=None):
    body = match_text(record.original_text, profile)
    evidence = {"body": body, "context": [], "reasons": []}
    timestamp = parse_timestamp(record.created_at)
    if timestamp is None:
        evidence["reasons"].append("missing_or_unverified_timestamp")
        return "uncertain", evidence
    if (since and timestamp < since) or (until and timestamp > until):
        evidence["reasons"].append("outside_collection_window")
        return "off_topic", evidence
    if phrase_hits(record.original_text, ("off topic", "unrelated question", "unrelated but")):
        evidence["reasons"].append("explicit_topic_shift")
        return "off_topic", evidence
    excluded = phrase_hits(record.original_text, profile.excluded_topics)
    if excluded:
        evidence["reasons"].append(
            "possible_mixed_events" if body["matches_identity_and_event"] else "different_event_terms"
        )
        evidence["excluded_topics"] = excluded
        return ("uncertain" if body["matches_identity_and_event"] else "off_topic"), evidence
    if body["matches_event"]:
        evidence["reasons"].append("entities_and_all_event_groups_in_authored_text")
        return "event_match", evidence
    # A copied input headline is NOT evidence. Only actual provider context is accepted.
    contexts = []
    if record.platform == "youtube" and record.context_origin == "youtube_video":
        contexts.append(("video_title", record.context_title))
    if record.platform == "bluesky" and record.context_origin == "bluesky_embed":
        contexts.extend(("embedded_title", title) for title in record.embedded_titles)
        if record.quoted_text:
            contexts.append(("quoted_post", record.quoted_text))
        canonical = canonical_article_url(profile.url)
        if canonical and any(canonical_article_url(link) == canonical for link in record.external_urls):
            evidence["context"].append({"origin": "exact_article_url", "matches_event": True})
    for origin, text in contexts:
        match = match_text(text, profile)
        evidence["context"].append({"origin": origin, **match})
    if any(item["matches_event"] for item in evidence["context"]):
        context_terms = phrase_hits(record.original_text, profile.context_terms)
        evidence["context_terms"] = context_terms
        if (
            len(normalized(record.original_text).split()) > 18
            and not body["entity_groups"]
            and not context_terms
        ):
            evidence["reasons"].append("long_comment_without_event_evidence")
            return "uncertain", evidence
        evidence["reasons"].append("verified_event_context_without_full_authored_keyword_match")
        return "context_match", evidence
    if body["entity_groups"]:
        evidence["reasons"].append("entities_alone_do_not_identify_the_event")
        return "related_entity", evidence
    evidence["reasons"].append("insufficient_event_evidence")
    return "uncertain", evidence


COMMENTARY = (
    "i think",
    "i feel",
    "i hope",
    "i wish",
    "i disagree",
    "i agree",
    "in my opinion",
    "we should",
    "they should",
    "should",
    "must",
    "deserves",
    "respect",
    "courage",
    "humanity",
    "free from the burden",
    "hearts",
    "proud",
    "congratulations",
    "congrats",
    "gem of a person",
    "ridiculous",
    "unfair",
    "wonderful",
    "terrible",
    "great",
    "amazing",
    "thank you",
    "love this",
    "hate this",
    "broke the deal",
    "deal breaker",
    "too expensive",
    "overpriced",
    "worth buying",
    "not worth",
    "mujhe lagta",
    "chahiye",
    "kyun",
    "badhai",
    "मेरी राय",
    "मुझे लगता",
    "चाहिए",
    "क्यों",
    "बधाई",
    "सम्मान",
)
CREATOR = (
    "editor",
    "editing",
    "your channel",
    "your video",
    "the commentary",
    "commentary",
    "commentator",
    "great coverage",
    "your coverage",
    "the coverage",
    "presenter",
    "background music",
    "camera angle",
    "full review please",
    "review please",
    "you guys are the best",
    "एडिटिंग",
    "एडिटर",
)
PROMOTION = (
    "subscribe to my",
    "contact me on whatsapp",
    "whatsapp me",
    "join my telegram",
    "dm me for",
    "earn money with",
    "claim your giveaway",
)
REPORTING = (
    "announces",
    "announced",
    "launches",
    "launched",
    "introduces",
    "introduced",
    "declares",
    "becomes",
    "became",
    "wins",
    "won the match",
    "new world champion",
    "new world chess champion",
    "taking an unbeatable",
    "read our",
    "recap",
    "shares",
    "welcomed",
    "elevated",
    "joint statement",
    "is official",
    "sales begin",
    "breaking",
    "clinches",
    "leads",
    "dispatch",
    "news",
    "लॉन्च",
    "चैंपियन",
    "घोषणा",
)


def authored_commentary(text):
    # Do not attribute a quoted speaker's first-person words to the person sharing it.
    stripped = re.sub(r'"[^"\n]+"|“[^”]+”', " ", text)
    stripped = re.sub(r"https?://\S+|www\.\S+|#\w+", " ", stripped)
    first_line = text.splitlines()[0] if text.splitlines() else ""
    attributed = bool(re.search(r"(?i)\b(?:says|said|told|to modi|according to)\b.*[:：]\s*$", first_line))
    if attributed:
        return [], True
    cues = phrase_hits(stripped, COMMENTARY)
    words = normalized(stripped).split()
    if "?" in stripped and any(
        word in {"why", "how", "when", "what", "will", "kya", "kaise", "kab", "कब", "क्या"} for word in words
    ):
        cues.append("authored_question")
    return cues, False


def content_type(record, relevance_evidence):
    text = record.original_text
    cues, attributed = authored_commentary(text)
    creator = phrase_hits(text, CREATOR)
    promo = phrase_hits(text, PROMOTION)
    reporting = phrase_hits(text, REPORTING)
    if re.search(r"(?i)#(?:news|breaking|socialnewsxyz|trendwire)\b", text):
        reporting.append("news_distribution_tag")
    if re.search(r"(?i)what.{0,40}(?:you been using|you using|your favorite)", text):
        creator.append("generic_audience_engagement")
    links = bool(record.external_urls or re.search(r"https?://|www\.", text))
    headline_like = False
    own_tokens = set(normalized(re.sub(r"https?://\S+|www\.\S+|#\w+", " ", text)).split())
    for title in record.embedded_titles:
        title_tokens = set(normalized(title).split())
        if (
            len(title_tokens) >= 4
            and len(own_tokens & title_tokens) / len(title_tokens) >= 0.8
            and len(own_tokens - title_tokens) <= 3
        ):
            headline_like = True
    evidence = {
        "commentary_cues": cues,
        "creator_cues": creator,
        "promotion_cues": promo,
        "reporting_cues": reporting,
        "contains_link": links,
        "headline_copy": headline_like,
        "attributed_speech": attributed,
    }
    engagement = phrase_hits(
        text, ("share your thoughts", "what s your take", "comment below", "thoughts below", "do you agree")
    )
    personal_request = phrase_hits(
        text, ("give me this", "give me the tablet", "send me this", "de dijiye", "dedijiye", "मुझे दे दीजिए")
    )
    if personal_request:
        evidence["personal_request_cues"] = personal_request
        return "personal_request", evidence
    if engagement and reporting:
        evidence["engagement_prompt"] = engagement
        return "news_relay", evidence
    if record.record_kind == "protocol_repost":
        return "repost", evidence
    if promo:
        return "promotion", evidence
    if creator:
        return "creator_feedback", evidence
    if attributed or headline_like:
        return "news_relay", evidence
    # Factual posts + an independently authored stance are kept in a review bucket.
    if cues and reporting and links:
        return "mixed_news_and_reaction", evidence
    if (
        cues == ["thank you"]
        and len(normalized(text).split()) <= 6
        and not relevance_evidence["body"]["entity_groups"]
    ):
        evidence["unattributed_courtesy"] = True
        return "uncertain", evidence
    if cues:
        return "reaction_candidate", evidence
    if reporting or (
        links
        and (
            relevance_evidence["body"]["matches_event"]
            or any(item["matches_event"] for item in relevance_evidence["context"])
        )
    ):
        return "news_relay", evidence
    return "uncertain", evidence


def assess(record, profile, *, since=None, until=None):
    relation, event_evidence = event_relevance(record, profile, since=since, until=until)
    kind, content_evidence = content_type(record, event_evidence)
    eligible = relation in {"event_match", "context_match"} and kind == "reaction_candidate"
    reasons = list(event_evidence["reasons"])
    if not eligible:
        reasons.append("not_an_automatic_reaction_candidate")
    return {
        "rules_version": RULES_VERSION,
        "event_relevance": relation,
        "content_type": kind,
        "eligible_reaction": eligible,
        "needs_review": kind in {"uncertain", "mixed_news_and_reaction"}
        or relation in {"context_match", "related_entity", "uncertain"},
        "event_evidence": event_evidence,
        "content_evidence": content_evidence,
        "reasons": reasons,
        "classification_method": "deterministic_rules_with_abstention_not_verified_intent",
    }


def process_records(records, profile: EventProfile, *, since=None, until=None):
    seen_ids, seen_texts = set(), set()
    retained = []
    removed = Counter()
    for record in records:
        if not isinstance(record, SourceRecord):
            raise TypeError("Expected SourceRecord objects")
        if not isinstance(record.original_text, str) or not record.original_text.strip():
            removed["empty"] += 1
            continue
        key = (record.platform, record.reaction_id)
        digest = (
            record.platform,
            hashlib.sha256(
                re.sub(r"\s+", " ", unicodedata.normalize("NFKC", record.original_text))
                .strip()
                .casefold()
                .encode()
            ).hexdigest(),
        )
        if key in seen_ids or digest in seen_texts:
            removed["duplicate"] += 1
            continue
        seen_ids.add(key)
        seen_texts.add(digest)
        payload = asdict(record)
        payload["quality"] = assess(record, profile, since=since, until=until)
        retained.append(payload)
    return retained, dict(removed)
