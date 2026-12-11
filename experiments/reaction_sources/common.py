"""Common record schema, conservative quality heuristics and auditable HTTP calls."""

import hashlib
import html
import json
import os
import re
import time
import unicodedata
from collections import Counter
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from functools import lru_cache
from pathlib import Path

import requests
from dotenv import dotenv_values
from langid.langid import LanguageIdentifier, model as LANGUAGE_MODEL

ROOT = Path(__file__).resolve().parents[2]
POC_DIR = Path(__file__).resolve().parent
STOPWORDS = set(
    "a an and are as at be been but by can did do for from has have how in into is it its may more new news not of on or our over says set than that the their this to up us was what when which who why will with you your".split()
)
HINDI_LATIN = set(
    "aap aapka acha accha achha bhai bahut bohot hai hain ho hoga hote hum ham hamara humara indiaji kya kyun kyu ka ki ke nahi nahin nhi nai ne mera mere mujhe mein mai main par pe raha rahi rahe sab sahi tha thi toh tum yeh ye woh wo aur desh modi ji kaise kaisa abhi ek bhi baat log desh bharat".split()
)


def utc_now():
    return datetime.now(timezone.utc).isoformat()


def config():
    values = dict(dotenv_values(ROOT / ".env", interpolate=False))
    values.update(os.environ)
    timeout = float(values.get("POC_REQUEST_TIMEOUT") or 20)
    if not 0 < timeout <= 60:
        raise ValueError("POC_REQUEST_TIMEOUT must be between 0 and 60 seconds")
    return {
        "youtube_key": (values.get("YOUTUBE_API_KEY") or "").strip(),
        "bluesky_handle": (values.get("BLUESKY_HANDLE") or "").strip(),
        "bluesky_password": (values.get("BLUESKY_APP_PASSWORD") or "").strip(),
        "timeout": timeout,
    }


def tokens(text):
    return [
        word.casefold()
        for word in re.findall(r"[^\W\d_]+", html.unescape(text), re.UNICODE)
        if len(word) >= 2 and word.casefold() not in STOPWORDS
    ]


def queries_for(headline):
    terms = list(dict.fromkeys(tokens(headline["title"])))
    primary = headline.get("search_query") or " ".join(terms[:6])
    queries = [primary, " ".join(terms[:12])]
    if headline.get("hindi_query"):
        queries.append(headline["hindi_query"])
    return list(dict.fromkeys(q.strip()[:200] for q in queries if q.strip()))


def relevance(text, headline):
    words = set(tokens(text))
    expected = set(tokens(headline["title"]))
    overlaps = sorted(words & expected)
    anchor_hits = [anchor for anchor in headline.get("anchors", []) if anchor.casefold() in text.casefold()]
    score = round(min(1.0, len(overlaps) / max(1, min(6, len(expected)))), 3)
    # This is a lexical screening cue, never a claim of semantic precision.
    return {
        "score": score,
        "event_hits": [
            term for term in headline.get("event_terms", []) if term.casefold() in text.casefold()
        ],
        "matched_terms": overlaps,
        "anchor_hits": anchor_hits,
        "label": "lexical_match"
        if len(overlaps) >= 2 or len(anchor_hits) >= 2
        else "uncertain_or_no_direct_match",
    }


@lru_cache(maxsize=1)
def detector():
    return LanguageIdentifier.from_modelstring(LANGUAGE_MODEL, norm_probs=True)


def language(text, declared=None):
    clean = re.sub(r"https?://\S+|@\S+|#", " ", text)
    words = re.findall(r"[A-Za-z]+", clean.lower())
    devanagari = len(re.findall(r"[\u0900-\u097F]", clean))
    latin = len(re.findall(r"[A-Za-z]", clean))
    hindi_hits = sorted(set(words) & HINDI_LATIN)
    # Distinguish an observation about script from a language assertion.
    if devanagari >= 3:
        label = "Hinglish_candidate" if latin >= 10 else "Hindi_candidate"
        return label, {
            "basis": "Devanagari/mixed-script heuristic; Marathi and other languages can share this script",
            "declared": declared,
            "hindi_lexicon_hits": hindi_hits,
        }
    if len(hindi_hits) >= 2 and len(words) >= 3:
        return "Hinglish_candidate", {
            "basis": "Romanized Hindi lexicon; ambiguous words can cause false positives",
            "hindi_lexicon_hits": hindi_hits,
            "declared": declared,
        }
    if len(words) < 4:
        return "Unknown_or_short", {"basis": "insufficient text", "declared": declared}
    code, probability = detector().classify(clean)
    label = (
        "English_candidate" if code == "en" else "Hindi_candidate" if code == "hi" else "Other_or_uncertain"
    )
    return label, {
        "basis": "langid heuristic, not calibrated for code switching",
        "detected": code,
        "model_probability": round(float(probability), 3),
        "declared": declared,
    }


@dataclass
class Reaction:
    platform: str
    reaction_id: str
    headline_id: str
    original_text: str
    created_at: str | None
    likes: int | None
    source_url: str
    context_url: str
    context_title: str = ""
    channel_name: str = ""
    replies: int | None = None
    reposts: int | None = None
    quotes: int | None = None
    query: str = ""
    collected_at: str = field(default_factory=utc_now)
    language_label: str = ""
    language_evidence: dict = field(default_factory=dict)
    relevance: dict = field(default_factory=dict)
    flags: list = field(default_factory=list)


def clean_records(records, headline):
    seen_ids, seen_texts = set(), set()
    retained = []
    counts = Counter()
    for record in records:
        if not isinstance(record.original_text, str) or not record.original_text.strip():
            counts["empty_removed"] += 1
            continue
        normalized = (
            re.sub(r"\s+", " ", unicodedata.normalize("NFKC", record.original_text)).strip().casefold()
        )
        digest = hashlib.sha256(normalized.encode()).hexdigest()
        if (record.platform, record.reaction_id) in seen_ids or (record.platform, digest) in seen_texts:
            counts["duplicates_removed"] += 1
            continue
        seen_ids.add((record.platform, record.reaction_id))
        seen_texts.add((record.platform, digest))
        record.relevance = relevance(record.original_text, headline)
        record.language_label, record.language_evidence = language(
            record.original_text, record.language_evidence.get("declared")
        )
        if record.relevance["label"] != "lexical_match":
            record.flags.append("no_direct_topic_match_check_context")
        if (
            re.search(
                r"(?i)(?:earn money|crypto giveaway|contact me on|whatsapp me|telegram.*profit|subscribe to my)",
                record.original_text,
            )
            or len(re.findall(r"https?://", record.original_text)) >= 3
        ):
            record.flags.append("possible_promotion_or_spam")
        if (
            record.platform == "bluesky"
            and re.search(r"https?://|www\.", record.original_text)
            and len(tokens(record.original_text)) <= 60
            and record.relevance["label"] == "lexical_match"
        ):
            record.flags.append("possible_news_relay_not_opinion")
        retained.append(asdict(record))
    return retained, dict(counts)


class APIError(Exception):
    def __init__(self, code, status=None):
        self.code, self.status = code, status
        super().__init__(f"Official API request failed: {code}" + (f" (HTTP {status})" if status else ""))


class Transport:
    def __init__(self, timeout=20):
        self.timeout = timeout
        self.calls = []
        self.session = requests.Session()

    def close(self):
        self.session.close()

    def request(self, platform, endpoint, *, params=None, body=None, headers=None, label=""):
        start = time.perf_counter()
        entry = {
            "platform": platform,
            "endpoint": endpoint,
            "label": label,
            "started_at": utc_now(),
            "status": None,
            "error": None,
        }
        self.calls.append(entry)
        try:
            response = self.session.request(
                "POST" if body is not None else "GET",
                endpoint,
                params=params,
                json=body,
                headers=headers,
                timeout=self.timeout,
                allow_redirects=False,
            )
            entry["status"] = response.status_code
            entry["rate_headers"] = {
                k: v
                for k, v in response.headers.items()
                if k.lower()
                in {
                    "ratelimit-limit",
                    "ratelimit-remaining",
                    "ratelimit-reset",
                    "retry-after",
                    "x-ratelimit-limit",
                    "x-ratelimit-remaining",
                    "x-ratelimit-reset",
                }
            }
            try:
                payload = response.json()
            except ValueError:
                payload = {}
            if not isinstance(payload, dict):
                raise APIError("invalid_response", response.status_code)
            if not 200 <= response.status_code < 300:
                reason = "http_error"
                if platform == "youtube":
                    errors = (
                        payload.get("error", {}).get("errors", [])
                        if isinstance(payload.get("error"), dict)
                        else []
                    )
                    reasons = {e.get("reason") for e in errors if isinstance(e, dict)}
                    if reasons & {
                        "quotaExceeded",
                        "dailyLimitExceeded",
                        "dailyLimitExceededUnreg",
                        "rateLimitExceeded",
                    }:
                        reason = "quota_or_rate_limit"
                    elif reasons & {"commentsDisabled"}:
                        reason = "comments_disabled"
                    elif reasons & {
                        "keyInvalid",
                        "accessNotConfigured",
                        "ipRefererBlocked",
                        "forbidden",
                    } or response.status_code in {400, 401, 403}:
                        reason = "credentials_or_api_access"
                if reason == "http_error":
                    reason = (
                        "rate_limited"
                        if response.status_code == 429
                        else "authentication_or_access_required"
                        if response.status_code in {401, 403}
                        else "upstream_error"
                    )
                raise APIError(reason, response.status_code)
            if not payload and response.text.strip():
                raise APIError("invalid_json_response", response.status_code)
            return payload
        except requests.RequestException:
            entry["error"] = "network_or_timeout"
            raise APIError("network_or_timeout") from None
        except APIError as error:
            entry["error"] = error.code
            raise
        finally:
            entry["seconds"] = round(time.perf_counter() - start, 4)
            # No request URLs with query strings, keys, headers, bodies or session tokens are persisted.


def write_json(path, value):
    Path(path).write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
