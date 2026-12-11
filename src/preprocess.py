# src/preprocess.py
import re
import pandas as pd

def clean_text(text):
    text = str(text)
    text = re.sub(r"http\S+", "", text)
    text = re.sub(r"@\w+", "", text)
    text = re.sub(r"#", "", text)
    text = re.sub(r"[^A-Za-z\s]", " ", text)
    text = re.sub(r"\s+", " ", text)
    return text.lower().strip()

def preprocess_kaggle(path):
    df = pd.read_csv(path, encoding="latin-1", header=None)
    df.columns = ["target", "ids", "date", "flag", "user", "text"]
    df["label"] = df["target"].map({0:0, 2:1, 4:2})
    df["clean_text"] = df["text"].apply(clean_text)
    return df[["clean_text","label"]]

def preprocess_custom(path, text_col="text"):
    df = pd.read_csv(path)
    if text_col not in df.columns:
        # assume first column is text
        df[text_col] = df.iloc[:,0].astype(str)
    df["clean_text"] = df[text_col].apply(clean_text)
    return df
