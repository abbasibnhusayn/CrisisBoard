"""
USGS Earthquake Hazards Program — public GeoJSON feed, no key required.
Docs: https://earthquake.usgs.gov/earthquakes/feed/v1.0/geojson.php
We use the "significant, past week" feed for the Earthquake Monitor index,
and separately the "M4.5+, past day" feed for the timeline so minor quakes
don't flood the event list.
"""
import logging
from datetime import datetime
from typing import List, Dict

import httpx

from app.connectors.base import BaseConnector

logger = logging.getLogger("connectors.usgs")

FEED_SIGNIFICANT_WEEK = "https://earthquake.usgs.gov/earthquakes/feed/v1.0/summary/significant_week.geojson"
FEED_M45_DAY = "https://earthquake.usgs.gov/earthquakes/feed/v1.0/summary/4.5_day.geojson"


class USGSEarthquakeConnector(BaseConnector):
    name = "usgs"

    def __init__(self, feed_url: str = FEED_M45_DAY):
        self.feed_url = feed_url

    async def fetch(self) -> List[Dict]:
        try:
            async with httpx.AsyncClient(timeout=15) as client:
                resp = await client.get(self.feed_url)
                resp.raise_for_status()
                data = resp.json()
        except Exception as e:
            logger.warning("USGS fetch failed: %s", e)
            return []

        items = []
        for feat in data.get("features", []):
            props = feat.get("properties", {})
            geom = feat.get("geometry", {})
            coords = geom.get("coordinates", [None, None, None])
            mag = props.get("mag")
            place = props.get("place", "Unknown location")
            time_ms = props.get("time")
            published_at = (
                datetime.utcfromtimestamp(time_ms / 1000) if time_ms else None
            )
            items.append({
                "source": self.name,
                "source_url": props.get("url"),
                "title": f"M{mag} earthquake — {place}",
                "body": f"USGS reports a magnitude {mag} earthquake near {place}. "
                        f"Depth: {coords[2]} km. Alert level: {props.get('alert') or 'none'}.",
                "published_at": published_at,
                "category": "Earthquake",
                "country": place.split(",")[-1].strip() if "," in place else place,
                "lat": coords[1],
                "lon": coords[0],
                "severity_hint": _mag_to_severity(mag),
                "raw_payload": feat,
            })
        return items


def _mag_to_severity(mag):
    if mag is None:
        return "Low"
    if mag >= 7:
        return "Critical"
    if mag >= 6:
        return "High"
    if mag >= 5:
        return "Moderate"
    return "Low"
