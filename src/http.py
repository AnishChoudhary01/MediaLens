"""Bounded HTTP transport and strict TOI URL validation shared by collectors."""

from urllib.parse import urljoin, urlsplit, urlunsplit

import requests

from src.config import get_settings
from src.errors import CollectionError, ValidationError

TOI_HOST = "timesofindia.indiatimes.com"
TOI_ROOT = f"https://{TOI_HOST}"


def toi_url(value, base=TOI_ROOT):
    if not isinstance(value, str) or not value.strip() or any(c.isspace() for c in value):
        raise ValidationError("Expected a valid Times of India URL.")
    try:
        parts = urlsplit(urljoin(base, value))
        if (
            parts.scheme not in {"https", "http"}
            or parts.hostname != TOI_HOST
            or parts.username
            or parts.password
            or parts.port not in {None, 80, 443}
        ):
            raise ValueError
    except ValueError as error:
        raise ValidationError("Only Times of India HTTP(S) URLs are accepted.") from error
    return urlunsplit(("https", TOI_HOST, parts.path or "/", "", ""))


def get_toi_html(url, *, session=None):
    url = toi_url(url)
    transport = session or requests
    try:
        # Disable automatic redirects; validate every target before requesting it.
        for _ in range(4):
            response = transport.get(
                url,
                headers={"User-Agent": "MediaLens/0.1 (news research)"},
                timeout=get_settings().request_timeout,
                allow_redirects=False,
            )
            if response.status_code in {301, 302, 303, 307, 308}:
                location = response.headers.get("Location")
                if not location:
                    raise CollectionError("News source returned an invalid redirect.")
                url = toi_url(location, url)
                continue
            response.raise_for_status()
            return response.text
        raise CollectionError("News source returned too many redirects.")
    except requests.RequestException as error:
        raise CollectionError(
            "Could not retrieve news. The source is unavailable or the request timed out; try again later."
        ) from error
    except ValidationError as error:
        raise CollectionError("News source redirected outside the allowed Times of India host.") from error
