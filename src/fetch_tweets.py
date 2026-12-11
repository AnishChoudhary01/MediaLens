import tweepy
import pandas as pd
import re
import os
from nltk.corpus import stopwords

def preprocess_query(text):
    """Create a cleaner, topic-based query for Twitter search."""
    text = re.sub(r'[^\w\s]', '', text)
    words = [w.lower() for w in text.split() if len(w) > 3 and w.lower() not in stopwords.words('english')]
    query = " OR ".join(words[:8])
    return query

def fetch_tweets(news_title, count=50):
    """Fetch relevant tweets for a given news headline."""
    bearer_token = os.getenv("X_BEARER_TOKEN")
    if not bearer_token:
        raise RuntimeError("Missing X_BEARER_TOKEN environment variable.")

    client = tweepy.Client(bearer_token=bearer_token)
    query = preprocess_query(news_title)
    print(f"🔍 Searching tweets for query: {query}")
    
    tweets = client.search_recent_tweets(
        query=query + " lang:en -is:retweet",
        max_results=min(count, 100),
        tweet_fields=['text']
    )
    
    data = []
    if tweets.data:
        for t in tweets.data:
            data.append(t.text)
    else:
        print("⚠️ No tweets found for this query.")
    
    return pd.DataFrame(data, columns=["text"])
