"""Immutable reviewed profiles; article IDs are derived server-side from canonical URLs."""

import hashlib
import json
from dataclasses import replace
from types import MappingProxyType

from src.errors import ConfigurationError, ValidationError
from src.reactions.models import EventProfile
from src.reactions.quality import canonical_article_url
from backend.app.errors import APIProblem


def event_id_for(url):
    canonical = canonical_article_url(url)
    if not canonical:
        raise ConfigurationError("Invalid reviewed event article URL.")
    return "evt_" + hashlib.sha256(canonical.encode()).hexdigest()[:24]


class ProfileRegistry:
    def __init__(self, values):
        if not isinstance(values, list) or len(values) > 1000:
            raise ConfigurationError("Invalid reviewed event registry.")
        profiles, keys = {}, {}
        try:
            for value in values:
                profile = EventProfile.from_dict(value)
                identifier = event_id_for(profile.url)
                if identifier in profiles:
                    raise ConfigurationError("Duplicate event article URL.")
                profiles[identifier] = replace(profile, id=identifier)
                keys[identifier] = profile.id
        except (ValidationError, TypeError, ValueError, KeyError) as error:
            raise ConfigurationError("Invalid reviewed event registry.") from error
        self.profiles = MappingProxyType(profiles)
        self.keys = MappingProxyType(keys)

    @classmethod
    def load(cls, path):
        try:
            return cls(json.loads(path.read_text(encoding="utf-8")))
        except (OSError, UnicodeError, ValueError) as error:
            raise ConfigurationError("Reviewed event registry could not be loaded.") from error

    def require(self, identifier):
        if identifier not in self.profiles:
            raise APIProblem(
                422,
                "event_profile_required",
                "This article has no reviewed event profile. Prepare the profile on the server before collecting reactions.",
            )
        return self.profiles[identifier]

    def summaries(self):
        return [
            {
                "event_id": key,
                "title": value.title,
                "link": value.url,
                "profile_key": self.keys[key],
                "profile_version": value.version,
            }
            for key, value in self.profiles.items()
        ]
