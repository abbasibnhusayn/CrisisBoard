"""
GDACS — Global Disaster Alert and Coordination System. Public RSS feed run by
the UN OCHA / European Commission, no key required.
Docs: https://www.gdacs.org/xml/rss.xml
Covers floods, cyclones, earthquakes, volcanoes, droughts, wildfires.
"""
import logging
from typing import List, Dict

import feedparser
import httpx

from app.connectors.base import BaseConnector

logger = logging.getLogger("connectors.gdacs")

GDACS_RSS = "https://www.gdacs.org/xml/rss.xml"

_ALERT_TO_SEVERITY = {"Red": "Critical", "Orange": "High", "Green": "Low"}


class GDACSConnector(BaseConnector):
    name = "gdacs"

    async def fetch(self) -> List[Dict]:
        try:
            async with httpx.AsyncClient(timeout=15) as client:
                resp = await client.get(GDACS_RSS)
                resp.raise_for_status()
                feed = feedparser.parse(resp.text)
        except Exception as e:
            logger.warning("GDACS fetch failed: %s", e)
            return []

        items = []
        for entry in feed.entries[:40]:
            alert_level = getattr(entry, "gdacs_alertlevel", None)
            country = getattr(entry, "gdacs_country", None)
            event_type = getattr(entry, "gdacs_eventtype", None)
            lat = getattr(entry, "geo_lat", None)
            lon = getattr(entry, "geo_long", None)
            items.append({
                "source": self.name,
                "source_url": entry.get("link"),
                "title": entry.get("title"),
                "body": entry.get("summary", ""),
                "published_at": entry.get("published"),
                "category": _event_type_to_category(event_type),
                "country": country,
                "lat": float(lat) if lat else None,
                "lon": float(lon) if lon else None,
                "severity_hint": _ALERT_TO_SEVERITY.get(alert_level, "Moderate"),
                "raw_payload": {"alert_level": alert_level, "event_type": event_type},
            })
        return items


def _event_type_to_category(code):
    mapping = {
        "EQ": "Earthquake", "TC": "Weather", "FL": "Weather",
        "DR": "Food Security", "VO": "Weather", "WF": "Weather",
    }
    return mapping.get(code, "Disaster")
