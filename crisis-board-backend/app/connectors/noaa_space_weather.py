"""
NOAA Space Weather Prediction Center — public JSON products, no key required.
Docs: https://services.swpc.noaa.gov/products/
We use the planetary K-index feed to drive the Space Weather Watch index.
"""
import logging
from datetime import datetime
from typing import List, Dict

import httpx

from app.connectors.base import BaseConnector

logger = logging.getLogger("connectors.noaa")

KP_INDEX_URL = "https://services.swpc.noaa.gov/products/noaa-planetary-k-index.json"


class NOAASpaceWeatherConnector(BaseConnector):
    name = "noaa_space_weather"

    async def fetch(self) -> List[Dict]:
        try:
            async with httpx.AsyncClient(timeout=15) as client:
                resp = await client.get(KP_INDEX_URL)
                resp.raise_for_status()
                rows = resp.json()
        except Exception as e:
            logger.warning("NOAA space weather fetch failed: %s", e)
            return []

        if not rows or len(rows) < 2:
            return []

        # First row is the header; take the most recent reading.
        header = rows[0]
        latest = rows[-1]
        record = dict(zip(header, latest))
        kp = float(record.get("kp_index", 0) or 0)
        time_tag = record.get("time_tag")
        published_at = None
        if time_tag:
            try:
                published_at = datetime.fromisoformat(time_tag.replace("Z", "+00:00"))
            except ValueError:
                pass

        return [{
            "source": self.name,
            "source_url": KP_INDEX_URL,
            "title": f"Planetary Kp index: {kp}",
            "body": f"NOAA SWPC reports a current planetary K-index of {kp}, "
                    f"indicating {_kp_to_desc(kp)} geomagnetic activity.",
            "published_at": published_at,
            "category": "Space Weather",
            "country": "Global",
            "lat": None,
            "lon": None,
            "severity_hint": _kp_to_severity(kp),
            "metric_value": kp,
            "raw_payload": record,
        }]


def _kp_to_desc(kp: float) -> str:
    if kp >= 7:
        return "severe storm-level"
    if kp >= 5:
        return "storm-level"
    if kp >= 4:
        return "active"
    return "quiet-to-unsettled"


def _kp_to_severity(kp: float) -> str:
    if kp >= 7:
        return "Critical"
    if kp >= 5:
        return "High"
    if kp >= 4:
        return "Moderate"
    return "Low"
