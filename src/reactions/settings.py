"""Server-only source configuration. No environment mutation or secret representations."""

import os
from dataclasses import dataclass, field

from dotenv import dotenv_values

from src.config import PROJECT_ROOT
from src.errors import ConfigurationError


@dataclass(frozen=True)
class SourceSettings:
    youtube_api_key: str = field(default="", repr=False)
    bluesky_handle: str = field(default="", repr=False)
    bluesky_app_password: str = field(default="", repr=False)
    timeout: float = 20.0
    max_calls: int = 80

    def __post_init__(self):
        if (
            isinstance(self.timeout, bool)
            or not isinstance(self.timeout, (int, float))
            or not 0 < self.timeout <= 60
            or type(self.max_calls) is not int
            or not 1 <= self.max_calls <= 100
        ):
            raise ConfigurationError("Source timeout must be 0–60 seconds and request budget 1–100 calls.")
        if any(
            not isinstance(value, str)
            for value in [self.youtube_api_key, self.bluesky_handle, self.bluesky_app_password]
        ):
            raise ConfigurationError("Source credentials must be strings.")

    @classmethod
    def from_env(cls):
        values = dict(dotenv_values(PROJECT_ROOT / ".env", interpolate=False))
        values.update(os.environ)
        try:
            return cls(
                youtube_api_key=(values.get("YOUTUBE_API_KEY") or "").strip(),
                bluesky_handle=(values.get("BLUESKY_HANDLE") or "").strip(),
                bluesky_app_password=(values.get("BLUESKY_APP_PASSWORD") or "").strip(),
                timeout=float(values.get("REACTIONS_REQUEST_TIMEOUT") or 20),
                max_calls=int(values.get("REACTIONS_MAX_REQUESTS") or 80),
            )
        except (TypeError, ValueError) as error:
            raise ConfigurationError("Invalid reaction source settings.") from error
