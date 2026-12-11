"""TOI article collection with stable, UI-independent return values."""

import re

from bs4 import BeautifulSoup

from src.errors import ValidationError
from src.http import TOI_ROOT, get_toi_html, toi_url

CATEGORY_PATHS = {
    "india": "/india",
    "world": "/world",
    "business": "/business",
    "sports": "/sports",
    "entertainment": "/entertainment",
    "tech": "/technology",
}
ARTICLE_PATH = re.compile(r"/(?:articleshow|photostory)/\d+\.cms$", re.I)


def extract_articles(html, base_url=TOI_ROOT, limit=100):
    if type(limit) is not int or not 1 <= limit <= 100:
        raise ValidationError("News limit must be an integer between 1 and 100.")
    soup = BeautifulSoup(html, "html.parser")
    candidates = []
    for anchor in soup.find_all("a", href=True):
        if anchor.find_parent(["nav", "header", "footer"]):
            continue
        try:
            link = toi_url(anchor["href"], base_url)
        except ValidationError:
            continue
        if not ARTICLE_PATH.search(link):
            continue
        heading = anchor.find(["h1", "h2", "h3", "h4", "h5", "h6", "figcaption"])
        semantic = heading or anchor.select_one(
            '.IhGTd, .Kt6Pm, [itemprop="headline"], [class*="title"], [class*="Title"]'
        )
        image = anchor.find("img", alt=True)
        # Prefer article cards over trending-topic shortcuts that happen to link to articles.
        title = semantic.get_text(" ", strip=True) if semantic else None
        if not title:
            title = anchor.get("title") or anchor.get("aria-label") or (image.get("alt") if image else None)
        if not title:
            content = BeautifulSoup(str(anchor), "html.parser")
            for node in content.select("p, script, style, time, .j71KG, .B7Swb"):
                node.decompose()
            title = content.get_text(" ", strip=True)
        title = re.sub(r"^Article image for:\s*", "", title, flags=re.I)
        title = re.sub(r"\s+", " ", title).strip()
        title = re.sub(
            r"^(?:India|World|Business|Sports|Entertainment|Technology News)\s*/?\s*[A-Z][a-z]{2} \d{1,2}, \d{4}\s*",
            "",
            title,
        ).strip()
        if len(title.split()) < 3 or title.lower().startswith(("share", "follow", "subscribe", "read more")):
            continue
        candidates.append((0 if semantic or image else 1, {"title": title, "link": link}))
    articles = []
    seen_urls, seen_titles = set(), set()
    for _, article in sorted(candidates, key=lambda item: item[0]):
        key = article["title"].casefold()
        if article["link"] in seen_urls or key in seen_titles:
            continue
        seen_urls.add(article["link"])
        seen_titles.add(key)
        articles.append(article)
        if len(articles) == limit:
            break
    return articles


def fetch_top_news(category="india", limit=5, *, session=None):
    if not isinstance(category, str) or category.lower() not in CATEGORY_PATHS:
        raise ValidationError("Unknown news category.")
    if type(limit) is not int or not 1 <= limit <= 100:
        raise ValidationError("News limit must be an integer between 1 and 100.")
    url = TOI_ROOT + CATEGORY_PATHS[category.lower()]
    return extract_articles(get_toi_html(url, session=session), url, limit)
