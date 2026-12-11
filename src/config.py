"""Resolve local paths from this file; load only the project's explicit .env."""

import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import dotenv_values

from src.errors import ConfigurationError

PROJECT_ROOT = Path(__file__).resolve().parents[1]


def project_path(value):
    path = Path(value).expanduser()
    return path.resolve() if path.is_absolute() else (PROJECT_ROOT / path).resolve()


@dataclass(frozen=True)
class Settings:
    model_dir: Path
    data_dir: Path
    output_dir: Path
    request_timeout: float = 15.0
    x_bearer_token: str = field(default="", repr=False)


def get_settings():
    # No upward discovery, interpolation, environment mutation, or secret logging.
    values = dict(dotenv_values(PROJECT_ROOT / ".env", interpolate=False))
    values.update(os.environ)
    try:
        timeout = float(values.get("MEDIALENS_REQUEST_TIMEOUT", "15"))
        if not 0 < timeout <= 120:
            raise ValueError
    except (TypeError, ValueError) as error:
        raise ConfigurationError("MEDIALENS_REQUEST_TIMEOUT must be between 0 and 120 seconds.") from error
    return Settings(
        model_dir=project_path(values.get("MEDIALENS_MODEL_DIR") or "models/sentiment-v1"),
        data_dir=project_path(values.get("MEDIALENS_DATA_DIR") or "data"),
        output_dir=project_path(values.get("MEDIALENS_OUTPUT_DIR") or "outputs"),
        request_timeout=timeout,
        x_bearer_token=(values.get("X_BEARER_TOKEN") or "").strip(),
    )
