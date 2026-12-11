"""Select five actual recent Indian stories through the existing read-only TOI collector."""

import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from src.fetch_news import fetch_top_news
from src.timestamps import get_publish_time, parse_time
from experiments.reaction_sources.common import POC_DIR, utc_now, write_json

SELECTIONS = [
    {
        "id": "india",
        "category": "india",
        "contains": ["modi", "czech"],
        "search_query": "Modi Czech",
        "hindi_query": "मोदी चेक गणराज्य",
        "anchors": ["Modi", "Czech", "मोदी", "चेक"],
    },
    {
        "id": "business",
        "category": "business",
        "contains": ["fastag"],
        "search_query": "FASTag Bengaluru barrier free toll",
        "hindi_query": "फास्टैग बेंगलुरु टोल",
        "anchors": ["FASTag", "toll", "फास्टैग", "टोल"],
    },
    {
        "id": "sports",
        "category": "sports",
        "contains": ["gukesh", "sindarov"],
        "search_query": "Gukesh Sindarov",
        "hindi_query": "गुकेश सिंदरोव",
        "anchors": ["Gukesh", "Sindarov", "गुकेश", "सिंदरोव"],
    },
    {
        "id": "entertainment",
        "category": "entertainment",
        "contains": ["javed", "akhtar"],
        "search_query": "Javed Akhtar young audiences",
        "hindi_query": "जावेद अख्तर युवा दर्शक",
        "anchors": ["Javed", "Akhtar", "Bollywood", "जावेद", "अख्तर"],
    },
    {
        "id": "tech",
        "category": "tech",
        "contains": ["oneplus", "pad"],
        "search_query": "OnePlus Pad Go 2r",
        "hindi_query": "वनप्लस पैड गो",
        "anchors": ["OnePlus", "Pad Go", "2r", "वनप्लस"],
    },
]


def main():
    selected = []
    for selection in SELECTIONS:
        candidates = fetch_top_news(selection["category"], limit=100)
        (POC_DIR / "results").mkdir(exist_ok=True)
        write_json(POC_DIR / "results" / ("candidates_" + selection["category"] + ".json"), candidates)
        article = next(
            (
                item
                for item in candidates
                if all(term in item["title"].casefold() for term in selection["contains"])
            ),
            None,
        )
        if not article:
            raise RuntimeError(
                f"Selected topic no longer present for {selection['category']}; review actual candidates rather than inventing a headline"
            )
        raw_time = get_publish_time(article["link"])
        published = parse_time(raw_time)
        now = datetime.now(timezone.utc)
        recent = published is not None and now - timedelta(days=7) <= published <= now + timedelta(minutes=15)
        if not recent:
            raise RuntimeError(
                f"Cannot verify selected {selection['category']} story is from the last seven days"
            )
        event_terms = {
            "india": ["strategic", "partnership", "visit", "prague", "defence", "साझेदारी", "यात्रा"],
            "business": ["bengaluru", "bangalore", "attibele", "electronic city", "बेंगलुरु", "बंगलुरु"],
            "sports": ["world", "champion", "crown", "title", "final", "विश्व", "वर्ल्ड"],
            "entertainment": ["audience", "consumer", "creative crisis", "young audiences", "दर्शक", "युवा"],
            "tech": ["2r"],
        }
        selected.append(
            {
                **selection,
                "event_terms": event_terms[selection["id"]],
                **article,
                "published_at": published.isoformat(),
                "selected_at": utc_now(),
                "selection_method": "Manual topic choices, verified against actual existing TOI collector results",
                "recency_verified": recent,
            }
        )
        print(f"Selected {selection['category']}: {article['title']}", flush=True)
    write_json(POC_DIR / "headlines.json", selected)


if __name__ == "__main__":
    main()
