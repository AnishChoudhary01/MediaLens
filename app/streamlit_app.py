import sys, os
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))
import streamlit as st
import matplotlib.pyplot as plt
import pandas as pd
import random
import tweepy
from datetime import datetime

# Import your source modules
from src.fetch_news import fetch_top_news
from src.fetch_tweets import fetch_tweets
from src.predict_sentiment import predict_sentiment

# -------------------------------
# 🏠 App Configuration
# -------------------------------
st.set_page_config(page_title="MediaLens", layout="wide")

st.title("📰 MediaLens")
st.markdown("Analyze how the public reacts on Twitter to trending news topics from Times of India.")

# -------------------------------
# 1️⃣ Select News Category
# -------------------------------
category = st.selectbox(
    "Select News Category",
    ["india", "world", "business", "sports", "entertainment", "tech"]
)

# -------------------------------
# 2️⃣ Auto-refresh News
# -------------------------------
unique_category = category + f"?t={random.randint(1, 9999)}"
news_list = fetch_top_news(category)

# -------------------------------
# 3️⃣ Display Top News
# -------------------------------
st.subheader(f"Top {category.capitalize()} Headlines from TOI:")
if not news_list:
    st.warning("⚠️ Could not fetch news headlines. Please try again.")
else:
    for idx, news in enumerate(news_list, 1):
        st.markdown(f"**{idx}. {news['title']}**")
        st.caption(news['link'])

st.caption(f"🕒 Last updated: {datetime.now().strftime('%d %b %Y, %I:%M %p')}")

# -------------------------------
# 4️⃣ Select a Specific News
# -------------------------------
if news_list:
    selected_news = st.selectbox(
        "Select a news article for sentiment analysis:",
        news_list,
        format_func=lambda n: n["title"]
    )

    # -------------------------------
    # 5️⃣ Fetch Tweets + Analyze Sentiment
    # -------------------------------
    if st.button("🧠 Analyze Public Opinion"):
        try:
            with st.spinner("Fetching related tweets..."):
                tweets_df = fetch_tweets(selected_news["title"], count=100)
        except RuntimeError as error:
            st.error(str(error))
            st.info("Set X_BEARER_TOKEN to a bearer token from an X developer App attached to a Project, then restart Streamlit.")
            st.stop()
        except tweepy.Forbidden:
            st.error("X API rejected this bearer token with 403 Forbidden.")
            st.info("Use a bearer token from an X developer App that is attached to a Project, then restart Streamlit.")
            st.stop()
        except tweepy.TweepyException as error:
            st.error(f"Could not fetch tweets from X: {error}")
            st.stop()

        if len(tweets_df) == 0:
            st.warning("No relevant tweets found for this topic.")
        else:
            st.success(f"Fetched {len(tweets_df)} tweets successfully.")
            
            # Predict sentiment (Agree / Disagree / Neutral)
            results = predict_sentiment(tweets_df["text"].tolist())
            combined = pd.concat([tweets_df, results["sentiment"]], axis=1)

            # -------------------------------
            # 6️⃣ Display Example Tweets
            # -------------------------------
            st.write("### Example Tweets with Sentiment")
            st.dataframe(combined.head(10))

            # -------------------------------
            # 7️⃣ Visualize Sentiment Distribution
            # -------------------------------
            st.write("### Public Opinion Distribution")
            counts = results["sentiment"].value_counts()

            fig, ax = plt.subplots()
            ax.bar(
                counts.index,
                counts.values,
                color=["#2ecc71", "#f1c40f", "#e74c3c"]
            )
            ax.set_xlabel("Public Sentiment")
            ax.set_ylabel("Number of Tweets")
            ax.set_title("Public Opinion on Selected News")
            st.pyplot(fig)
