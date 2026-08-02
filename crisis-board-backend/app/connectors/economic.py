"""
Two real, free, no-key public sources for economic indices:

1. open.er-api.com — daily USD exchange rates, used for the PKR exchange
   rate reading on the Pakistan page.
2. World Bank Indicators API — used for Pakistan's inflation (CPI YoY %),
   the closest official public series to what the brief calls the
   "Inflation Index". World Bank data is typically annual/lagged, so this
   is clearly labeled as the latest *published* reading, not a live tick.
"""
import logging
from typing import List, Dict

import httpx

from app.connectors.base import BaseConnector

logger = logging.getLogger("connectors.economic")

FX_URL = "https://open.er-api.com/v6/latest/USD"
WB_PAKISTAN_CPI_URL = "https://api.worldbank.org/v2/country/PAK/indicator/FP.CPI.TOTL.ZG?format=json&per_page=5"


class ExchangeRateConnector(BaseConnector):
    name = "exchange_rate"

    async def fetch(self) -> List[Dict]:
        try:
            async with httpx.AsyncClient(timeout=15) as client:
                resp = await client.get(FX_URL)
                resp.raise_for_status()
                data = resp.json()
        except Exception as e:
            logger.warning("Exchange rate fetch failed: %s", e)
            return []

        pkr = data.get("rates", {}).get("PKR")
        if pkr is None:
            return []

        return [{
            "source": self.name,
            "source_url": FX_URL,
            "title": f"USD/PKR exchange rate: {pkr}",
            "body": f"1 USD = {pkr} PKR as of {data.get('time_last_update_utc')}.",
            "published_at": data.get("time_last_update_utc"),
            "category": "Economic",
            "country": "Pakistan",
            "lat": None, "lon": None,
            "severity_hint": None,
            "metric_value": pkr,
            "raw_payload": {"base": "USD", "rate": pkr},
        }]


class WorldBankPakistanCPIConnector(BaseConnector):
    name = "worldbank_pk_cpi"

    async def fetch(self) -> List[Dict]:
        try:
            async with httpx.AsyncClient(timeout=15) as client:
                resp = await client.get(WB_PAKISTAN_CPI_URL)
                resp.raise_for_status()
                data = resp.json()
        except Exception as e:
            logger.warning("World Bank CPI fetch failed: %s", e)
            return []

        if not isinstance(data, list) or len(data) < 2:
            return []

        # First entry with a non-null value is the latest published reading.
        for row in data[1]:
            if row.get("value") is not None:
                return [{
                    "source": self.name,
                    "source_url": "https://data.worldbank.org/indicator/FP.CPI.TOTL.ZG?locations=PK",
                    "title": f"Pakistan CPI inflation: {row['value']:.1f}% ({row['date']})",
                    "body": f"World Bank reports Pakistan's consumer price inflation at "
                            f"{row['value']:.1f}% for {row['date']} (annual, most recently published figure).",
                    "published_at": f"{row['date']}-01-01",
                    "category": "Economic",
                    "country": "Pakistan",
                    "lat": None, "lon": None,
                    "severity_hint": None,
                    "metric_value": row["value"],
                    "raw_payload": row,
                }]
        return []
