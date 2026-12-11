import hashlib
import json
import os
import subprocess
import sys
from unittest.mock import Mock

import pandas as pd
import pytest

from src.config import PROJECT_ROOT
from src.errors import ModelError, ValidationError
from src.predict_sentiment import load_artifacts, predict_sentiment
from src.test_model import main, predict_csv, run_batch
from src.visualize_results import visualize_results

MODEL_DIR = PROJECT_ROOT / "models/sentiment-v1"


@pytest.mark.integration
def test_real_model_labels_and_working_directory_independence(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    result = predict_sentiment(["I love this wonderful news", "I hate this awful news"])
    assert result.sentiment.tolist() == ["Positive", "Negative"]
    assert set(load_artifacts(str(MODEL_DIR))[0].classes_) == {0, 2}


def test_missing_model_has_actionable_error(tmp_path):
    with pytest.raises(ModelError, match="Restore models"):
        load_artifacts(str(tmp_path))


def test_version_mismatch_is_rejected_before_deserialization(monkeypatch):
    load_artifacts.cache_clear()
    monkeypatch.setattr("src.predict_sentiment.version", lambda name: "0.0")
    loader = Mock()
    monkeypatch.setattr("src.predict_sentiment.joblib.load", loader)
    with pytest.raises(ModelError, match="requires"):
        load_artifacts(str(MODEL_DIR))
    loader.assert_not_called()


def test_checksum_failure_is_rejected_before_deserialization(tmp_path, monkeypatch):
    manifest = json.loads((MODEL_DIR / "manifest.json").read_text())
    (tmp_path / "manifest.json").write_text(json.dumps(manifest))
    (tmp_path / "sentiment_model.pkl").write_bytes(b"modified artifact")
    loader = Mock()
    monkeypatch.setattr("src.predict_sentiment.joblib.load", loader)
    with pytest.raises(ModelError, match="checksum"):
        load_artifacts(str(tmp_path))
    loader.assert_not_called()


def test_bundled_files_are_exact_originals():
    expected = {
        "sentiment_model.pkl": "e6fb19c3df7509d93a2131904e79f09b2e28cafb45d8bc7374322dd17b1563cf",
        "tfidf_vectorizer.pkl": "6f9435f8a1cd272ac536c6b65ac25bf4b09594e54afd0d549105d473b430011b",
    }
    for name, digest in expected.items():
        assert hashlib.sha256((MODEL_DIR / name).read_bytes()).hexdigest() == digest


@pytest.mark.integration
def test_real_batch_and_plot_pipeline(tmp_path):
    tweets = tmp_path / "tweets.csv"
    news = tmp_path / "news.csv"
    pd.DataFrame({"text": ["I love this wonderful news", "I hate this awful news"]}).to_csv(
        tweets, index=False
    )
    pd.DataFrame({"title": ["This is a wonderful development for everyone"]}).to_csv(news, index=False)
    outputs = run_batch(tweets, news, tmp_path / "outputs")
    assert len(outputs["tweets_with_sentiment.csv"]) == 2
    assert set(outputs["tweets_with_sentiment.csv"].predicted_sentiment) == {"Positive", "Negative"}
    assert visualize_results(tmp_path / "outputs").is_file()


def test_batch_validation_does_not_publish_partial_csv(tmp_path):
    source = tmp_path / "invalid.csv"
    pd.DataFrame({"text": ["I love this wonderful news", "नमस्ते दुनिया"]}).to_csv(source, index=False)
    output = tmp_path / "output.csv"
    with pytest.raises(ValidationError):
        predict_csv(source, output)
    assert not output.exists()


def test_no_batch_inputs_is_clean_cli_error(tmp_path, monkeypatch):
    monkeypatch.setenv("MEDIALENS_DATA_DIR", str(tmp_path))
    with pytest.raises(SystemExit) as error:
        main([])
    assert error.value.code == 1


def test_imports_are_independent_of_streamlit_and_perform_no_model_io(tmp_path):
    code = """
import builtins, joblib
original_import = builtins.__import__
def guarded_import(name, *args, **kwargs):
    if name == 'streamlit' or name.startswith('streamlit.'):
        raise AssertionError('Core depends on Streamlit')
    return original_import(name, *args, **kwargs)
builtins.__import__ = guarded_import
def fail(*args, **kwargs):
    raise AssertionError('Import loads model artifacts')
joblib.load = fail
import src.fetch_news, src.fetch_tweets, src.preprocess, src.predict_sentiment
import src.test_model, src.train_model, src.visualize_results
"""
    env = dict(os.environ, PYTHONPATH=str(PROJECT_ROOT), PYTHONDONTWRITEBYTECODE="1", MPLBACKEND="Agg")
    result = subprocess.run(
        [sys.executable, "-B", "-c", code], cwd=tmp_path, env=env, capture_output=True, text=True, timeout=90
    )
    assert result.returncode == 0, result.stderr
