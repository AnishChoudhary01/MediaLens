from dataclasses import replace

import pytest

from src import config
from src.errors import ConfigurationError


def test_env_precedence_paths_and_secret_redaction(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "PROJECT_ROOT", tmp_path)
    (tmp_path / ".env").write_text(
        "X_BEARER_TOKEN=file-secret\nMEDIALENS_MODEL_DIR=custom/models\nMEDIALENS_REQUEST_TIMEOUT=9\n"
    )
    monkeypatch.setenv("X_BEARER_TOKEN", "process-secret")
    monkeypatch.delenv("MEDIALENS_MODEL_DIR", raising=False)
    monkeypatch.delenv("MEDIALENS_REQUEST_TIMEOUT", raising=False)
    monkeypatch.chdir(tmp_path.parent)
    settings = config.get_settings()
    assert settings.model_dir == tmp_path / "custom/models"
    assert settings.request_timeout == 9
    assert settings.x_bearer_token == "process-secret"
    assert "process-secret" not in repr(settings)
    assert "file-secret" not in repr(settings)
    assert replace(settings, x_bearer_token="other").model_dir == settings.model_dir


@pytest.mark.parametrize("value", ["0", "-1", "121", "nan", "infinity", "bad"])
def test_invalid_timeout(value, monkeypatch):
    monkeypatch.setenv("MEDIALENS_REQUEST_TIMEOUT", value)
    with pytest.raises(ConfigurationError):
        config.get_settings()


def test_env_does_not_interpolate_or_mutate_process(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "PROJECT_ROOT", tmp_path)
    monkeypatch.delenv("X_BEARER_TOKEN", raising=False)
    (tmp_path / ".env").write_text("X_BEARER_TOKEN=${HOME}\n")
    assert config.get_settings().x_bearer_token == "${HOME}"
    import os

    assert "X_BEARER_TOKEN" not in os.environ
