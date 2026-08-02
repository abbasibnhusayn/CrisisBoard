"""
ReliefWeb API (run by UN OCHA) — public, requires only an `appname` query
param identifying the calling app, no key/auth needed.
Docs: https://apidoc.rwlabs.org/
"""
import logging
from typing import List, Dict

import httpx

from app.connectors.base import BaseConnector
from app.config import settings

logger = logging.getLogger("connectors.reliefweb")

RELIEFWEB_URL = "https://api.reliefweb.int/v1/reports"


class ReliefWebConnector(BaseConnector):
    name = "reliefweb"

    async def fetch(self) -> List[Dict]:
        params = {
            "appname": settings.reliefweb_appname,
            "limit": 25,
            "sort[]": "date:desc",
            "fields[include][]": ["title", "body-html", "date", "country", "url", "theme"],
        }
        try:
            async with httpx.AsyncClient(timeout=15) as client:
                resp = await client.get(RELIEFWEB_URL, params=params)
                resp.raise_for_status()
                data = resp.json()
        except Exception as e:
            logger.warning("ReliefWeb fetch failed: %s", e)
            return []

        items = []
        for entry in data.get("data", []):
            f = entry.get("fields", {})
            countries = f.get("country", [])
            country_name = countries[0]["name"] if countries else None
            themes = f.get("theme", [])
            theme_name = themes[0]["name"] if themes else "Humanitarian"
            items.append({
                "source": self.name,
                "source_url": f.get("url"),
                "title": f.get("title"),
                "body": _strip_html(f.get("body-html", ""))[:1200],
                "published_at": (f.get("date") or {}).get("created"),
                "category": _theme_to_category(theme_name),
                "country": country_name,
                "lat": None,
                "lon": None,
                "severity_hint": "Moderate",
                "raw_payload": {"theme": theme_name},
            })
        return items


def _strip_html(html: str) -> str:
    import re
    return re.sub("<[^<]+?>", "", html or "").strip()


def _theme_to_category(theme: str) -> str:
    t = (theme or "").lower()
    if "food" in t:
        return "Food Security"
    if "conflict" in t or "protection" in t:
        return "Political"
    if "health" in t or "epidemic" in t:
        return "Pandemic"
    return "Humanitarian"
