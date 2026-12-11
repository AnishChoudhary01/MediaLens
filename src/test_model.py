# src/test_model.py
import os
import joblib
import pandas as pd
from preprocess import preprocess_custom

MODEL_DIR = "outputs/model"
model = joblib.load(os.path.join(MODEL_DIR, "sentiment_model.pkl"))
tfidf = joblib.load(os.path.join(MODEL_DIR, "tfidf_vectorizer.pkl"))

label_map = {0:"negative",1:"neutral",2:"positive"}

# Test on your 500 tweets
tweets_path = "data/tweets/my_collected_tweets.csv"
tweets = preprocess_custom(tweets_path, text_col="text")
tweets_tfidf = tfidf.transform(tweets["clean_text"])
preds = model.predict(tweets_tfidf)
tweets["predicted_sentiment"] = [label_map[p] for p in preds]
os.makedirs("outputs", exist_ok=True)
tweets.to_csv("outputs/tweets_with_sentiment.csv", index=False)
print("Saved outputs/tweets_with_sentiment.csv")

# Test on news headlines
# (ensure your news file exists; change path if needed)
news_path = None
# find latest news folder in data/news
for d in os.listdir("data/news"):
    candidate = os.path.join("data/news", d, "all_news.csv")
    if os.path.exists(candidate):
        news_path = candidate
        break

if news_path is None:
    print("No news file found under data/news/. Run scrape_news_by_topic.py or place all_news.csv accordingly.")
else:
    news = preprocess_custom(news_path, text_col="title")
    news_tfidf = tfidf.transform(news["clean_text"])
    news_preds = model.predict(news_tfidf)
    news["predicted_sentiment"] = [label_map[p] for p in news_preds]
    news.to_csv("outputs/news_with_sentiment.csv", index=False)
    print("Saved outputs/news_with_sentiment.csv")
