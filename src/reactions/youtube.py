"""Official YouTube Data API v3 only; no scraping or OAuth user-data access."""

import html
from datetime import datetime, timedelta, timezone

from src.reactions.models import SourceRecord as Reaction
from src.reactions.transport import APIError, response_items, object_value
from src.reactions.queries import queries_for
from src.reactions.quality import match_text

BASE = "https://www.googleapis.com/youtube/v3"


class YouTubeCollector:
    def __init__(self, transport, api_key, *, days=7, videos=5, comments=100):
        if (
            any(type(v) is not int for v in [videos, comments, days])
            or not 3 <= videos <= 5
            or not 1 <= comments <= 100
            or not 1 <= days <= 30
        ):
            raise ValueError("Require 3–5 videos, 1–100 comments per video, 1–30 recent days")
        self.transport, self.key = transport, api_key
        self.days, self.video_limit, self.comment_limit = days, videos, comments
        self.blocked = None

    def collect(self, headline):
        if not self.key:
            return [], {
                "status": "blocked_missing_credentials",
                "error": "Configure YOUTUBE_API_KEY in the root .env",
                "videos": [],
                "reactions_retrieved": None,
            }
        if self.blocked:
            return [], {
                "status": "blocked_previous_access_failure",
                "error": self.blocked,
                "videos": [],
                "reactions_retrieved": None,
            }
        since = (datetime.now(timezone.utc) - timedelta(days=self.days)).isoformat().replace("+00:00", "Z")
        candidates, seen = [], set()
        errors, used_queries = [], []
        try:
            for query in queries_for(headline):
                used_queries.append(query)
                payload = self.transport.request(
                    "youtube",
                    BASE + "/search",
                    params={
                        "key": self.key,
                        "part": "snippet",
                        "q": query,
                        "type": "video",
                        "maxResults": 25,
                        "order": "relevance",
                        "publishedAfter": since,
                        "regionCode": "IN",
                    },
                    label="search.list",
                )
                for item in response_items(payload, "items"):
                    video_id = object_value(item.get("id")).get("videoId")
                    snippet = object_value(item.get("snippet"))
                    if not isinstance(video_id, str) or not video_id or video_id in seen:
                        continue
                    seen.add(video_id)
                    title = html.unescape(snippet.get("title", ""))
                    screening = match_text(title, headline["profile"])
                    if not screening["matches_event"]:
                        continue
                    published = snippet.get("publishedAt")
                    try:
                        if datetime.fromisoformat(published.replace("Z", "+00:00")) < datetime.fromisoformat(
                            since.replace("Z", "+00:00")
                        ):
                            continue
                    except (TypeError, ValueError, AttributeError):
                        continue
                    candidates.append(
                        {
                            "video_id": video_id,
                            "title": title,
                            "channel_id": snippet.get("channelId", ""),
                            "channel_name": snippet.get("channelTitle", ""),
                            "published_at": published,
                            "source_url": f"https://www.youtube.com/watch?v={video_id}",
                            "query": query,
                            "screening": screening,
                        }
                    )
                if len({video["channel_id"] for video in candidates}) >= self.video_limit:
                    break
        except APIError as error:
            if error.code in {
                "credentials_or_api_access",
                "quota_or_rate_limit",
                "authentication_or_access_required",
                "rate_limited",
                "request_budget_exhausted",
            }:
                self.blocked = error.code
            errors.append({"stage": "search", "code": error.code, "status": error.status})
        ordered = sorted(
            candidates, key=lambda v: (len(v["screening"]["entity_groups"]), v["published_at"]), reverse=True
        )
        selected, channels = [], set()
        for candidate in ordered:
            if candidate["channel_id"] not in channels:
                selected.append(candidate)
                channels.add(candidate["channel_id"])
                if len(selected) >= self.video_limit:
                    break
        if len(selected) < self.video_limit:
            selected.extend(v for v in ordered if v not in selected)
            selected = selected[: self.video_limit]
        records = []
        for video in selected:
            if self.blocked:
                video["comments_status"] = "blocked"
                continue
            try:
                payload = self.transport.request(
                    "youtube",
                    BASE + "/commentThreads",
                    params={
                        "key": self.key,
                        "part": "snippet",
                        "videoId": video["video_id"],
                        "maxResults": self.comment_limit,
                        "order": "relevance",
                        "textFormat": "plainText",
                        "moderationStatus": "published",
                    },
                    label="commentThreads.list",
                )
                fetched = 0
                for item in response_items(payload, "items")[: self.comment_limit]:
                    comment = object_value(object_value(item.get("snippet")).get("topLevelComment"))
                    snippet = object_value(comment.get("snippet"))
                    comment_id = comment.get("id")
                    if not isinstance(comment_id, str) or not comment_id:
                        continue
                    records.append(
                        Reaction(
                            platform="youtube",
                            reaction_id=comment_id,
                            headline_id=headline["id"],
                            original_text=snippet.get("textOriginal", snippet.get("textDisplay", "")),
                            created_at=snippet.get("publishedAt"),
                            likes=snippet.get("likeCount"),
                            source_url=video["source_url"] + "&lc=" + comment_id,
                            context_url=video["source_url"],
                            context_title=video["title"],
                            channel_name=video["channel_name"],
                            query=video["query"],
                            context_origin="youtube_video",
                            record_kind="top_level_comment",
                            replies=object_value(item.get("snippet")).get("totalReplyCount"),
                        )
                    )
                    fetched += 1
                video["comments_status"] = "ok" if fetched else "empty"
                video["comments_returned"] = fetched
            except APIError as error:
                video["comments_status"] = error.code
                errors.append(
                    {
                        "stage": "comments",
                        "video_id": video["video_id"],
                        "code": error.code,
                        "status": error.status,
                    }
                )
                if error.code in {
                    "credentials_or_api_access",
                    "quota_or_rate_limit",
                    "authentication_or_access_required",
                    "rate_limited",
                    "request_budget_exhausted",
                }:
                    self.blocked = error.code
        status = "partial" if errors and records else "failed" if errors else "ok" if records else "empty"
        return records, {
            "status": status,
            "published_after": since,
            "queries": used_queries,
            "videos": selected,
            "candidate_count": len(candidates),
            "channel_count": len({v["channel_id"] for v in selected if v["channel_id"]}),
            "target_video_count_met": 3 <= len(selected) <= 5,
            "errors": errors,
            "reactions_retrieved": len(records),
        }
