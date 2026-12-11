"""Official AT Protocol search with measured public access and optional app-password login."""

from datetime import datetime, timedelta, timezone
from urllib.parse import quote

from src.reactions.models import SourceRecord as Reaction
from src.reactions.transport import APIError, response_items, object_value
from src.reactions.queries import queries_for
from src.reactions.bluesky_context import post_context

HOSTS = ["https://public.api.bsky.app", "https://api.bsky.app"]
SEARCH = "/xrpc/app.bsky.feed.searchPosts"


class BlueskyCollector:
    def __init__(self, transport, *, days=7, limit=100):
        if type(days) is not int or type(limit) is not int or not 1 <= days <= 30 or not 1 <= limit <= 100:
            raise ValueError("Require 1–30 recent days and 1–100 posts")
        self.transport, self.days, self.limit = transport, days, limit
        self.host, self.headers = None, {}
        self.probes = []
        self.auth_mode = "not_checked"
        self.blocked = None

    def probe(self):
        for host in HOSTS:
            try:
                payload = self.transport.request(
                    "bluesky", host + SEARCH, params={"q": "India", "limit": 1}, label="public_search_probe"
                )
                self.probes.append(
                    {
                        "host": host,
                        "status": 200,
                        "post_count": len(response_items(payload, "posts")),
                        "authentication": "none",
                    }
                )
                if self.host is None:
                    self.host = host
            except APIError as error:
                self.probes.append(
                    {"host": host, "status": error.status, "error": error.code, "authentication": "none"}
                )
        self.auth_mode = "none" if self.host else "public_search_unavailable"
        return self.probes

    def authenticate(self, handle, app_password):
        if not handle or not app_password:
            raise APIError("missing_bluesky_credentials")
        # bsky.social-hosted accounts only; no arbitrary credential destination.
        payload = self.transport.request(
            "bluesky",
            "https://bsky.social/xrpc/com.atproto.server.createSession",
            body={"identifier": handle, "password": app_password},
            label="createSession",
        )
        token = payload.get("accessJwt")
        if not token:
            raise APIError("invalid_session_response")
        self.host = "https://bsky.social"
        self.headers = {"Authorization": "Bearer " + token}
        self.auth_mode = "app_password_session"
        self.blocked = None
        # Session/refresh JWTs are deliberately never written to disk.

    def collect(self, headline):
        if self.blocked:
            return [], {
                "status": "blocked_previous_access_failure",
                "error": self.blocked,
                "reactions_retrieved": None,
            }
        if self.host is None:
            return [], {
                "status": "blocked_public_search",
                "error": "Public search unavailable. Configure a legitimate Bluesky app password only if authenticated evaluation is needed.",
                "reactions_retrieved": None,
            }
        since = (datetime.now(timezone.utc) - timedelta(days=self.days)).isoformat().replace("+00:00", "Z")
        records, errors, used_queries = [], [], []
        for query in queries_for(headline):
            used_queries.append(query)
            cursor, previous_cursors = None, set()
            while len(records) < self.limit:
                params = {"q": query, "sort": "latest", "since": since, "limit": self.limit - len(records)}
                if cursor:
                    params["cursor"] = cursor
                try:
                    payload = self.transport.request(
                        "bluesky",
                        self.host + SEARCH,
                        params=params,
                        headers=self.headers,
                        label="searchPosts",
                    )
                    posts = response_items(payload, "posts")
                except APIError as error:
                    if error.code in {
                        "rate_limited",
                        "authentication_or_access_required",
                        "request_budget_exhausted",
                    }:
                        self.blocked = error.code
                    errors.append({"code": error.code, "status": error.status})
                    break
                for post in posts:
                    record = object_value(post.get("record"))
                    uri = post.get("uri", "")
                    author = object_value(post.get("author"))
                    handle = author.get("handle") or author.get("did")
                    if not isinstance(uri, str) or not isinstance(handle, str):
                        continue
                    key = uri.rsplit("/", 1)[-1]
                    if not uri.startswith("at://") or "/app.bsky.feed.post/" not in uri or not handle:
                        continue
                    context = post_context(post)
                    records.append(
                        Reaction(
                            platform="bluesky",
                            reaction_id=uri,
                            headline_id=headline["id"],
                            original_text=record.get("text", ""),
                            created_at=record.get("createdAt") or post.get("indexedAt"),
                            likes=post.get("likeCount"),
                            replies=post.get("replyCount"),
                            reposts=post.get("repostCount"),
                            quotes=post.get("quoteCount"),
                            source_url=f"https://bsky.app/profile/{quote(handle, safe=':.')}/post/{quote(key, safe='')}",
                            context_url=context["external_urls"][0] if context["external_urls"] else "",
                            context_title="",
                            **context,
                            query=query,
                            language_evidence={"declared": record.get("langs")},
                            declared_languages=record.get("langs", []),
                        )
                    )
                    if len(records) >= self.limit:
                        break
                cursor = payload.get("cursor")
                if not posts or not cursor or cursor in previous_cursors:
                    break
                previous_cursors.add(cursor)
            if len(records) >= self.limit or errors:
                break
        status = "partial" if errors and records else "failed" if errors else "ok" if records else "empty"
        return records, {
            "status": status,
            "queries": used_queries,
            "since": since,
            "authentication": self.auth_mode,
            "endpoint": self.host,
            "errors": errors,
            "reactions_retrieved": len(records),
        }
