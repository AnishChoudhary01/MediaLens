"""Training-compatible cleaning and validation for binary English inference."""

import re
import unicodedata
from functools import lru_cache

import pandas as pd
from langid.langid import LanguageIdentifier, model as language_model

from src.errors import ValidationError
from src.config import project_path

MAX_TEXT_LENGTH = 10000
MAX_BATCH_SIZE = 100


def clean_text(text):
    if not isinstance(text, str):
        raise ValidationError("Text must be a string.")
    text = re.sub(r"http\S+", "", text)
    text = re.sub(r"@\w+", "", text)
    text = re.sub(r"#", "", text)
    text = re.sub(r"[^A-Za-z\s]", " ", text)
    return re.sub(r"\s+", " ", text).lower().strip()


@lru_cache(maxsize=1)
def _language_identifier():
    return LanguageIdentifier.from_modelstring(language_model, norm_probs=True)


def validate_text(text):
    if not isinstance(text, str) or not text.strip():
        raise ValidationError("Text must be a nonempty string.")
    if len(text) > MAX_TEXT_LENGTH:
        raise ValidationError(f"Text must contain at most {MAX_TEXT_LENGTH} characters.")
    cleaned = clean_text(text)
    if len(cleaned.replace(" ", "")) < 2:
        raise ValidationError("Text must contain meaningful English words, not only links or symbols.")
    letters = re.sub(r"https?://\S+|@\w+", "", text)
    if any(c.isalpha() and "LATIN" not in unicodedata.name(c, "") for c in letters):
        raise ValidationError("Only English text is supported by this model.")
    language, _ = _language_identifier().classify(cleaned)
    if language != "en":
        raise ValidationError("Only English text is supported; very short or ambiguous text may be rejected.")
    return cleaned


def validate_texts(texts):
    if not isinstance(texts, (list, tuple)) or not 1 <= len(texts) <= MAX_BATCH_SIZE:
        raise ValidationError(f"Provide a list of 1 to {MAX_BATCH_SIZE} English texts.")
    cleaned = []
    for index, text in enumerate(texts):
        try:
            cleaned.append(validate_text(text))
        except ValidationError as error:
            raise ValidationError(f"Text at index {index}: {error}") from error
    return cleaned


def preprocess_kaggle(path):
    df = pd.read_csv(project_path(path), encoding="latin-1", header=None)
    if len(df.columns) != 6:
        raise ValidationError("Expected the six-column Sentiment140 CSV format.")
    df.columns = ["target", "ids", "date", "flag", "user", "text"]
    df = df[df["target"].isin([0, 4]) & df["text"].map(lambda value: isinstance(value, str))].copy()
    df["label"] = df["target"].map({0: 0, 4: 2})
    df["clean_text"] = df["text"].apply(clean_text)
    return df.loc[df["clean_text"].ne(""), ["clean_text", "label"]].reset_index(drop=True)


def preprocess_custom(path, text_col="text"):
    df = pd.read_csv(project_path(path))
    if text_col not in df.columns:
        raise ValidationError(f"CSV is missing the required '{text_col}' column.")
    if not df[text_col].map(lambda value: isinstance(value, str) and bool(value.strip())).all():
        raise ValidationError(f"Column '{text_col}' contains missing or empty text.")
    df["clean_text"] = df[text_col].apply(clean_text)
    return df
