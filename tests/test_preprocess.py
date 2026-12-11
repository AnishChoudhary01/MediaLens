import pandas as pd
import pytest

from src.errors import ValidationError
from src.preprocess import clean_text, preprocess_custom, preprocess_kaggle, validate_texts


def test_training_cleaning_is_unchanged():
    assert clean_text("HELLO @user #News https://example.com 123!!!") == "hello news"
    assert clean_text("This is not good") == "this is not good"


@pytest.mark.parametrize("value", [None, 12, {}, True])
def test_cleaning_requires_string(value):
    with pytest.raises(ValidationError):
        clean_text(value)


@pytest.mark.parametrize(
    "value",
    [
        [],
        "hello world",
        None,
        {},
        [None],
        [1],
        [""],
        ["  "],
        ["123 😀"],
        ["https://example.com"],
        ["नमस्ते दुनिया"],
        ["Hello दुनिया"],
        ["Esta noticia es muy triste y no me gusta nada"],
        ["Ceci est une nouvelle vraiment triste pour tout le monde"],
        ["a" * 10001],
        ["hello world"] * 101,
    ],
)
def test_reject_invalid_inputs(value):
    with pytest.raises(ValidationError):
        validate_texts(value)


def test_valid_english_batch():
    assert validate_texts(["I love this wonderful news", "I hate this awful news"]) == [
        "i love this wonderful news",
        "i hate this awful news",
    ]


def test_binary_csv_preprocessing(tmp_path):
    path = tmp_path / "training.csv"
    path.write_text(
        "0,1,date,flag,user,terrible news\n2,2,date,flag,user,ordinary news\n4,3,date,flag,user,wonderful news\n9,4,date,flag,user,unknown news\n"
    )
    result = preprocess_kaggle(path)
    assert result.label.tolist() == [0, 2]


def test_custom_csv_missing_column_and_empty_values(tmp_path):
    path = tmp_path / "input.csv"
    pd.DataFrame({"wrong": ["some words"]}).to_csv(path, index=False)
    with pytest.raises(ValidationError, match="required"):
        preprocess_custom(path)
    pd.DataFrame({"text": [None]}).to_csv(path, index=False)
    with pytest.raises(ValidationError, match="missing or empty"):
        preprocess_custom(path)
