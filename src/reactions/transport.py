"""Fixed official endpoints, request budget, finite timeouts and sanitized diagnostics."""

import time
from datetime import datetime, timezone
import requests

ALLOWED_ENDPOINTS = {
    "https://www.googleapis.com/youtube/v3/search",
    "https://www.googleapis.com/youtube/v3/commentThreads",
    "https://public.api.bsky.app/xrpc/app.bsky.feed.searchPosts",
    "https://api.bsky.app/xrpc/app.bsky.feed.searchPosts",
    "https://bsky.social/xrpc/app.bsky.feed.searchPosts",
    "https://bsky.social/xrpc/com.atproto.server.createSession",
}


def utc_now():
    return datetime.now(timezone.utc).isoformat()


class APIError(Exception):
    def __init__(self, code, status=None):
        self.code, self.status = code, status
        super().__init__(f"Official API request failed: {code}" + (f" (HTTP {status})" if status else ""))


class Transport:
    def __init__(self, timeout=20, max_calls=80):
        if (
            not isinstance(timeout, (int, float))
            or isinstance(timeout, bool)
            or not 0 < timeout <= 60
            or type(max_calls) is not int
            or not 1 <= max_calls <= 100
        ):
            raise ValueError("Invalid request timeout or request budget")
        self.max_calls = max_calls
        self.timeout = timeout
        self.calls = []
        self.session = requests.Session()

    def close(self):
        self.session.close()

    def request(self, platform, endpoint, *, params=None, body=None, headers=None, label=""):
        if endpoint not in ALLOWED_ENDPOINTS:
            raise APIError("endpoint_not_allowed")
        if len(self.calls) >= self.max_calls:
            raise APIError("request_budget_exhausted")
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


def response_items(payload, field):
    items = payload.get(field, [])
    if not isinstance(items, list):
        raise APIError("invalid_response")
    return [item for item in items if isinstance(item, dict)]


def object_value(value):
    return value if isinstance(value, dict) else {}
