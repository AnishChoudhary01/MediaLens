# ==============================
# train_model.py — Enhanced Version (v2.0)
# ==============================
# Goal: Train a stronger sentiment analysis model with improved accuracy
# Techniques used:
#   - Larger dataset sample
#   - TF-IDF with trigrams and sublinear scaling
#   - LinearSVC classifier for better text performance
#   - Class weight balancing
# ==============================

import os
import sys
import pandas as pd
import joblib

from sklearn.model_selection import train_test_split
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.svm import LinearSVC
from sklearn.metrics import accuracy_score, classification_report
from sklearn.utils.multiclass import unique_labels

# Fix imports for project structure
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))
from src.preprocess import clean_text
from src.config import get_settings


# ------------------------------
# 1. Load Dataset
# ------------------------------
def main():
    print("📂 Loading dataset...")

    settings = get_settings()
    DATA_PATH = settings.data_dir / "training.1600000.processed.noemoticon.csv"

    df = pd.read_csv(DATA_PATH, encoding="latin-1", header=None)
    df.columns = ["target", "ids", "date", "flag", "user", "text"]
    df = df[df["target"].isin([0, 4])].copy()
    df["sentiment"] = df["target"].map({0: "negative", 4: "positive"})
    df["label"] = df["sentiment"].map({"negative": 0, "positive": 2})

    print(f"✅ Dataset loaded: {len(df):,} rows")

    # ------------------------------
    # 2. Clean Text
    # ------------------------------
    print("🧹 Cleaning text...")
    df["clean_text"] = df["text"].astype(str).apply(clean_text)
    df = df.dropna(subset=["clean_text", "label"])

    # Use a larger sample for better accuracy (adjust based on system memory)
    df_sample = df.sample(min(400000, len(df)), random_state=42)
    X = df_sample["clean_text"]
    y = df_sample["label"]

    # ------------------------------
    # 3. Train-Test Split (Stratified)
    # ------------------------------
    print("🧠 Splitting dataset...")
    X_train, X_val, y_train, y_val = train_test_split(X, y, test_size=0.2, stratify=y, random_state=42)

    print(f"Training samples: {len(X_train):,}")
    print(f"Validation samples: {len(X_val):,}")

    # ------------------------------
    # 4. TF-IDF Vectorization (Improved)
    # ------------------------------
    print("🔠 Applying advanced TF-IDF vectorization...")

    tfidf = TfidfVectorizer(
        max_features=50000,  # more features
        stop_words="english",
        ngram_range=(1, 3),  # include unigrams, bigrams, trigrams
        sublinear_tf=True,  # logarithmic term frequency scaling
        min_df=2,  # ignore rare words
    )

    X_train_tfidf = tfidf.fit_transform(X_train)
    X_val_tfidf = tfidf.transform(X_val)

    print(f"TF-IDF shape: {X_train_tfidf.shape}")

    # ------------------------------
    # 5. Train Linear SVM Model
    # ------------------------------
    print("🚀 Training LinearSVC classifier (with class balance)...")

    model = LinearSVC(class_weight="balanced")
    model.fit(X_train_tfidf, y_train)

    # ------------------------------
    # 6. Evaluate
    # ------------------------------
    print("📊 Evaluating model...")

    y_pred = model.predict(X_val_tfidf)
    acc = accuracy_score(y_val, y_pred)
    print(f"✅ Validation Accuracy: {acc * 100:.2f}%")

    # Handle missing classes dynamically
    unique_classes = unique_labels(y_val, y_pred)
    class_names = {0: "negative", 2: "positive"}
    selected_names = [class_names[i] for i in unique_classes]

    report = classification_report(
        y_val, y_pred, labels=unique_classes, target_names=selected_names, zero_division=0, output_dict=True
    )

    print(pd.DataFrame(report).transpose())

    # ------------------------------
    # 7. Save Model + Vectorizer
    # ------------------------------
    os.makedirs(settings.output_dir / "model", exist_ok=True)
    os.makedirs(settings.output_dir / "metrics", exist_ok=True)

    joblib.dump(model, settings.output_dir / "model/sentiment_model.pkl")
    joblib.dump(tfidf, settings.output_dir / "model/tfidf_vectorizer.pkl")

    metrics_df = pd.DataFrame(report).transpose()
    metrics_df["validation_accuracy"] = acc
    metrics_df.to_csv(settings.output_dir / "metrics/model_report.csv", index=True)

    print("💾 Model, vectorizer, and metrics saved successfully!")
    print("✅ Training complete — ready for testing.")


if __name__ == "__main__":
    main()
