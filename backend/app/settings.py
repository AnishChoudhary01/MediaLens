"""Backend-only configuration; no external requests during settings loading."""

import os
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlsplit

from dotenv import dotenv_values

from src.config import PROJECT_ROOT
from src.errors import ConfigurationError


@dataclass(frozen=True)
class APISettings:
    profile_path: Path = PROJECT_ROOT / "backend/config/event_profiles.json"
    cors_origins: tuple[str, ...] = ()

    def __post_init__(self):
        if not isinstance(self.profile_path, Path) or not isinstance(self.cors_origins, tuple):
            raise ConfigurationError("Invalid backend settings.")
        for origin in self.cors_origins:
            try:
                value = urlsplit(origin)
                if (
                    value.scheme not in {"http", "https"}
                    or not value.hostname
                    or "*" in origin
                    or any(character.isspace() for character in origin)
                    or value.username
                    or value.password
                    or value.path not in {"", "/"}
                    or value.query
                    or value.fragment
                    or origin.endswith("/")
                ):
                    raise ValueError
                value.port
            except (TypeError, ValueError) as error:
                raise ConfigurationError(
                    "CORS origins must be explicit HTTP(S) origins without paths or credentials."
                ) from error

    @classmethod
    def from_env(cls):
        values = dict(dotenv_values(PROJECT_ROOT / ".env", interpolate=False))
        values.update(os.environ)
        path = Path(
            values.get("MEDIALENS_API_PROFILE_PATH") or "backend/config/event_profiles.json"
        ).expanduser()
        if not path.is_absolute():
            path = PROJECT_ROOT / path
        origins = tuple(
            x.strip() for x in (values.get("MEDIALENS_API_CORS_ORIGINS") or "").split(",") if x.strip()
        )
        return cls(path.resolve(), origins)
