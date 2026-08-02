"""
Public RSS feeds from major outlets. These are the outlets' own published
RSS feeds intended for syndication/aggregation — we store only title +
short summary + link, never full article text, and the AI stage paraphrases
rather than quoting (see app/ai/orchestrator.py).
"""
import logging
from typing import List, Dict

import feedparser
import httpx

from app.connectors.base import BaseConnector

logger = logging.getLogger("connectors.rss")

FEEDS = {
    "bbc_world": "http://feeds.bbci.co.uk/news/world/rss.xml",
    "aljazeera": "https://www.aljazeera.com/xml/rss/all.xml",
}


class RSSNewsConnector(BaseConnector):
    name = "rss_news"

    async def fetch(self) -> List[Dict]:
        items = []
        async with httpx.AsyncClient(timeout=15, headers={"User-Agent": "CrisisBoard/1.0"}) as client:
            for source_key, url in FEEDS.items():
                try:
                    resp = await client.get(url)
                    resp.raise_for_status()
                    feed = feedparser.parse(resp.text)
                except Exception as e:
                    logger.warning("RSS fetch failed for %s: %s", source_key, e)
                    continue

                for entry in feed.entries[:20]:
                    items.append({
                        "source": source_key,
                        "source_url": entry.get("link"),
                        "title": entry.get("title"),
                        "body": entry.get("summary", "")[:800],
                        "published_at": entry.get("published"),
                        "category": None,   # left for the AI categorizer
                        "country": None,
                        "lat": None,
                        "lon": None,
                        "severity_hint": None,
                        "raw_payload": {},
                    })
        return items
