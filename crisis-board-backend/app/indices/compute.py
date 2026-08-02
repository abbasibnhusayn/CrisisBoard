"""
Turns raw ingested signal into the 0-100 index values shown on the
dashboard. Two computation methods are used, and each snapshot records
which one produced it (see IndexSnapshot.method):

- "live_metric": a direct, real-world reading mapped onto a 0-100 scale
  (e.g. Kp geomagnetic index, earthquake magnitude). No AI involved —
  these are the indices that can be objectively measured.
- "ai_composite": derived from the mix and severity of AI-analyzed events
  in that category over the lookback window. This is the honest way to
  build something like a "Conflict Heat Index" from public reporting: it
  reflects volume and severity of recent coverage, not a ground truth.

Every snapshot gets a plain-language `explanation` string so the frontend
can show *why* a number is what it is, not just the number.
"""
from collections import defaultdict
from datetime import datetime, timedelta
from typing import List, Dict

SEVERITY_WEIGHT = {"Low": 10, "Moderate": 30, "High": 60, "Critical": 90}

LIGHT_THRESHOLDS = [
    (15, "white"), (32, "green"), (50, "yellow"), (68, "mustard"), (85, "red"), (101, "black"),
]


def value_to_light(value: float) -> str:
    for ceiling, light in LIGHT_THRESHOLDS:
        if value < ceiling:
            return light
    return "black"


def compute_ai_composite_index(index_key: str, categories: List[str], events: List[Dict], lookback_hours: int = 24) -> Dict:
    """events: list of dicts with .category, .severity, .timestamp (already
    filtered to the relevant region/topic upstream if needed)."""
    cutoff = datetime.utcnow() - timedelta(hours=lookback_hours)
    relevant = [e for e in events if e["category"] in categories and e["timestamp"] >= cutoff]

    if not relevant:
        return {"index_key": index_key, "value": 20.0, "method": "ai_composite",
                "source_count": 0, "explanation": "No recent events in this category — reading held at baseline."}

    weighted = sum(SEVERITY_WEIGHT.get(e["severity"], 30) for e in relevant)
    # Diminishing returns so 20 "Low" events don't outrank 3 "Critical" ones by volume alone.
    value = min(98, weighted / max(1, len(relevant) ** 0.35))

    top_severity = max(relevant, key=lambda e: SEVERITY_WEIGHT.get(e["severity"], 0))["severity"]
    explanation = (
        f"Derived from {len(relevant)} AI-analyzed public reports in the last {lookback_hours}h, "
        f"most severe reading: {top_severity}."
    )
    return {"index_key": index_key, "value": round(value, 1), "method": "ai_composite",
            "source_count": len(relevant), "explanation": explanation}


def compute_live_metric_index(index_key: str, raw_value: float, scale_fn) -> Dict:
    """scale_fn maps a raw measured value (e.g. Kp 0-9, magnitude 0-9) to 0-100."""
    value = scale_fn(raw_value)
    return {"index_key": index_key, "value": round(value, 1), "method": "live_metric",
            "source_count": 1, "explanation": f"Direct reading from live data source (raw value: {raw_value})."}


# --- Scale functions for the indices with an objective real-world metric ---

def scale_kp_index(kp: float) -> float:
    return min(100, (kp / 9) * 100)


def scale_quake_magnitude(mag: float) -> float:
    return min(100, max(0, (mag - 2) / 6 * 100))


def scale_fx_volatility(pct_change_24h: float) -> float:
    return min(100, abs(pct_change_24h) * 20)


# --- The 15-index registry: how each dashboard tile is produced ---

INDEX_REGISTRY = {
    "global":     {"label": "Global Risk Score", "method": "composite_of_all"},
    "stability":  {"label": "World Stability Score", "method": "composite_of_all", "invert": True},
    "conflict":   {"label": "Conflict Heat Index", "method": "ai_composite", "categories": ["Military", "Political"]},
    "econ":       {"label": "Economic Shock Index", "method": "ai_composite", "categories": ["Economic"]},
    "supply":     {"label": "Supply Chain Index", "method": "ai_composite", "categories": ["Maritime", "Economic"]},
    "oil":        {"label": "Oil Risk Index", "method": "ai_composite", "categories": ["Maritime", "Military"]},
    "food":       {"label": "Food Security Index", "method": "ai_composite", "categories": ["Food Security"]},
    "inflation":  {"label": "Inflation Index", "method": "live_metric", "source": "worldbank_pk_cpi"},
    "weather":    {"label": "Weather Disaster Index", "method": "ai_composite", "categories": ["Weather"]},
    "cyber":      {"label": "Cyber Threat Index", "method": "ai_composite", "categories": ["Cyber"]},
    "pandemic":   {"label": "Pandemic Watch", "method": "ai_composite", "categories": ["Pandemic"]},
    "space":      {"label": "Space Weather Watch", "method": "live_metric", "source": "noaa_space_weather"},
    "quake":      {"label": "Earthquake Monitor", "method": "live_metric", "source": "usgs"},
    "maritime":   {"label": "Maritime Risk", "method": "ai_composite", "categories": ["Maritime"]},
    "airspace":   {"label": "Airspace Risk", "method": "ai_composite", "categories": ["Airspace"]},
}
