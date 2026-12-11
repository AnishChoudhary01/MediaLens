import requests
from bs4 import BeautifulSoup

def fetch_top_news(category="india", limit=5):
    """
    Scrape top Times of India headlines by category.
    Categories: 'india', 'world', 'business', 'sports', 'entertainment', 'tech'
    """
    category_urls = {
        "india": "https://timesofindia.indiatimes.com/india",
        "world": "https://timesofindia.indiatimes.com/world",
        "business": "https://timesofindia.indiatimes.com/business",
        "sports": "https://timesofindia.indiatimes.com/sports",
        "entertainment": "https://timesofindia.indiatimes.com/entertainment",
        "tech": "https://timesofindia.indiatimes.com/technology"
    }

    url = category_urls.get(category.lower(), category_urls["india"])
    print(f"📡 Fetching TOI headlines from: {url}")

    headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"}
    response = requests.get(url, headers=headers)
    soup = BeautifulSoup(response.text, "html.parser")

    # TOI headlines are usually inside <a> tags with specific classes
    headlines = []
    for a in soup.find_all("a", href=True):
        title = a.get_text(strip=True)
        link = a["href"]

        # Filter: must contain meaningful text and link to a TOI article
        if (
            title
            and len(title.split()) > 4
            and link.startswith("https://timesofindia")
        ):
            headlines.append({"title": title, "link": link})

    # Remove duplicates
    seen = set()
    unique_headlines = []
    for n in headlines:
        if n["title"] not in seen:
            unique_headlines.append(n)
            seen.add(n["title"])

    return unique_headlines[:limit]
