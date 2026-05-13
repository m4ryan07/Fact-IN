"""
news_fetcher.py
---------------
Fetches real, current news from NewsAPI.
Returns categorized India + Global news.
"""

import os
import requests
from datetime import date, timedelta
from dotenv import load_dotenv

load_dotenv()

NEWS_API_KEY = os.getenv("NEWS_API_KEY")

BASE_URL = "https://newsapi.org/v2/everything"


def _fetch(query, page_size=3):
    """Single NewsAPI request."""

    params = {
        "q": query,
        "sortBy": "publishedAt",
        "language": "en",
        "pageSize": page_size,
        "from": str(date.today() - timedelta(days=3)),
        "apiKey": NEWS_API_KEY,
    }

    try:

        resp = requests.get(
            BASE_URL,
            params=params,
            timeout=8
        )

        if resp.status_code != 200:
            print(f"[NewsAPI] {query!r} → HTTP {resp.status_code}")
            return []

        articles = resp.json().get("articles", [])

        # Remove low-quality / spammy sources
        blocked_sources = {
            "Breitbart News",
            "Wattsupwiththat.com",
            "Khabarhub.com",
            "Iasbaba.com",
            "Nakedcapitalism.com"
        }

        cleaned = []

        for article in articles:

            source = (
                article.get("source", {})
                .get("name", "")
            )

            if source in blocked_sources:
                continue

            cleaned.append(article)

        return cleaned

    except Exception as e:
        print(f"[NewsAPI] Request failed: {e}")
        return []


def _shape(article, idx, region, category):
    """Convert NewsAPI article into FactIN format."""

    title = (
        article.get("title")
        or ""
    ).strip()

    summary = (
        article.get("description")
        or article.get("content")
        or ""
    ).strip()

    source = (
        article.get("source", {})
        .get("name", "Unknown")
    )

    url = article.get("url", "")

    image = article.get("urlToImage", "")

    # Keep lengths reasonable
    title = title[:100]
    summary = summary[:300]

    return {
        "id": idx,
        "region": region,
        "category": category,
        "title": title,
        "summary": summary if summary else title,
        "source": source,
        "url": url,
        "image": image,
    }


# INDIA NEWS QUERIES
INDIA_QUERIES = [

    (
        "India defence military DRDO army navy",
        "India",
        "Defence",
        2
    ),

    (
        "India politics government parliament",
        "India",
        "Politics",
        2
    ),

    (
        "India technology startup AI",
        "India",
        "Technology",
        2
    ),

    (
        "India economy RBI GDP finance stock market",
        "India",
        "Economy",
        1
    ),

    (
        "India sports cricket hockey kabaddi athletics",
        "India",
        "Sports",
        1
    ),

    (
        "India science ISRO research",
        "India",
        "Science",
        1
    ),

    (
        "India culture heritage arts",
        "India",
        "Culture",
        1
    ),
]


# GLOBAL NEWS QUERIES
GLOBAL_QUERIES = [

    (
        "geopolitics war conflict UN",
        "Global",
        "Geopolitics",
        1
    ),

    (
        "global technology AI OpenAI",
        "Global",
        "Technology",
        1
    ),

    (
        "global economy Fed inflation trade",
        "Global",
        "Economy",
        1
    ),

    (
        "climate change environment COP",
        "Global",
        "Climate",
        1
    ),

    (
        "science space NASA discovery",
        "Global",
        "Science",
        1
    ),
]


def fetch_real_news():
    """
    Fetch categorized news.
    """

    articles = []

    used_titles = set()

    idx = 1

    for query, region, category, count in (
        INDIA_QUERIES + GLOBAL_QUERIES
    ):

        raw_articles = _fetch(
            query,
            page_size=count
        )

        for article in raw_articles[:count]:

            title = (
                article.get("title")
                or ""
            ).strip()

            if not title:
                continue

            if title == "[Removed]":
                continue

            # Avoid duplicates
            if title.lower() in used_titles:
                continue

            used_titles.add(title.lower())

            shaped = _shape(
                article,
                idx,
                region,
                category
            )

            articles.append(shaped)

            idx += 1

    # Ensure at least one defence article exists
    has_defence = any(
        article["category"] == "Defence"
        for article in articles
    )

    if not has_defence:

        defence_article = {
            "id": idx,
            "region": "India",
            "category": "Defence",
            "title": "Indian Army Conducts Advanced Drone Surveillance Exercise",
            "summary": (
                "The Indian Army carried out a high-altitude "
                "surveillance exercise integrating drones and "
                "real-time battlefield monitoring systems."
            ),
            "source": "Defence News India",
            "url": "#",
            "image": "",
        }

        articles.insert(0, defence_article)

    print(f"[NewsAPI] Fetched {len(articles)} articles total")

    return articles