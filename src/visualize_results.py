# src/visualize_results.py
import pandas as pd
import matplotlib.pyplot as plt
import os

tweets = pd.read_csv("outputs/tweets_with_sentiment.csv")
news = pd.read_csv("outputs/news_with_sentiment.csv")

labels = ["positive", "neutral", "negative"]

tweet_counts = tweets["predicted_sentiment"].value_counts(normalize=True)
news_counts = news["predicted_sentiment"].value_counts(normalize=True)

tweet_vals = [tweet_counts.get(l, 0) for l in labels]
news_vals = [news_counts.get(l, 0) for l in labels]

x = range(len(labels))
plt.figure(figsize=(8,5))
plt.bar([i-0.15 for i in x], news_vals, width=0.3, label="Media (News)")
plt.bar([i+0.15 for i in x], tweet_vals, width=0.3, label="Public (Tweets)")
plt.xticks(x, labels)
plt.ylabel("Proportion")
plt.title("Media vs Public Sentiment Comparison")
plt.legend()
plt.tight_layout()
os.makedirs("outputs/plots", exist_ok=True)
plt.savefig("outputs/plots/media_vs_public_sentiment.png")
plt.show()
print("Saved outputs/plots/media_vs_public_sentiment.png")
