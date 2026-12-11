"""Lazy, verified loading of the existing binary model; no Streamlit dependency."""

import hashlib
import json
from functools import lru_cache
from importlib.metadata import version
from pathlib import Path

import joblib
import pandas as pd

from src.config import get_settings, project_path
from src.errors import ModelError
from src.preprocess import validate_texts

SENTIMENT_LABELS = {0: "Negative", 2: "Positive"}
ARTIFACT_NAMES = ("sentiment_model.pkl", "tfidf_vectorizer.pkl")


@lru_cache(maxsize=4)
def load_artifacts(model_dir):
    directory = Path(model_dir)
    try:
        manifest = json.loads((directory / "manifest.json").read_text(encoding="utf-8"))
        if manifest["labels"] != {"0": "Negative", "2": "Positive"}:
            raise ModelError("Model metadata must describe the supported binary labels.")
        for package, expected in manifest["runtime"].items():
            if version(package) != expected:
                raise ModelError(
                    f"Model requires {package}=={expected}. Install requirements.txt in a clean Python 3.12 environment."
                )
        for name in ARTIFACT_NAMES:
            if hashlib.sha256((directory / name).read_bytes()).hexdigest() != manifest["sha256"][name]:
                raise ModelError(f"Model checksum mismatch: {name}. Restore the trusted bundled artifact.")
        model, vectorizer = (joblib.load(directory / name) for name in ARTIFACT_NAMES)
        if list(model.classes_) != [0, 2] or model.n_features_in_ != len(vectorizer.vocabulary_):
            raise ModelError("Model and vectorizer do not form a compatible binary classifier.")
        return model, vectorizer
    except ModelError:
        raise
    except (OSError, ValueError, KeyError, TypeError, ImportError, AttributeError) as error:
        raise ModelError(
            "Model artifacts are missing or invalid. Restore models/sentiment-v1 from the repository; no retraining is required."
        ) from error


def predict_sentiment(texts, *, model_dir=None):
    cleaned = validate_texts(texts)
    directory = project_path(model_dir) if model_dir is not None else get_settings().model_dir
    model, vectorizer = load_artifacts(str(directory.resolve()))
    try:
        predictions = model.predict(vectorizer.transform(cleaned))
        labels = [SENTIMENT_LABELS[int(value)] for value in predictions]
    except Exception as error:
        raise ModelError("Sentiment prediction failed with the configured binary model.") from error
    return pd.DataFrame({"text": list(texts), "sentiment": labels})
