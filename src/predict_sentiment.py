import joblib
import pandas as pd
from src.preprocess import clean_text

MODEL_PATH = "outputs/model/sentiment_model.pkl"
VECTORIZER_PATH = "outputs/model/tfidf_vectorizer.pkl"

model = joblib.load(MODEL_PATH)
vectorizer = joblib.load(VECTORIZER_PATH)

# Map model outputs to human-readable labels
sentiment_map = {
    0: "Disagree",
    1: "Neutral",
    2: "Agree"
}

def predict_sentiment(texts):
    """Predict sentiment for tweets (returns Agree/Disagree instead of numbers)."""
    clean_texts = [clean_text(t) for t in texts]
    X = vectorizer.transform(clean_texts)
    preds = model.predict(X)
    labels = [sentiment_map.get(p, "Unknown") for p in preds]
    df = pd.DataFrame({"text": texts, "sentiment": labels})
    return df
