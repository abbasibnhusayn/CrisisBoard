"""
The job that runs every INGEST_INTERVAL_MINUTES (default 5). This is what
the "Fetch Latest Status" button in the frontend triggers manually, and
what the scheduler triggers automatically.
"""
import asyncio
import logging
from datetime import datetime, timedelta

from sqlalchemy.orm import Session

from app.connectors.usgs_earthquakes import USGSEarthquakeConnector
from app.connectors.noaa_space_weather import NOAASpaceWeatherConnector
from app.connectors.gdacs_disasters import GDACSConnector
from app.connectors.reliefweb import ReliefWebConnector
from app.connectors.rss_news import RSSNewsConnector
from app.connectors.economic import ExchangeRateConnector, WorldBankPakistanCPIConnector
from app.ingestion.dedupe import dedupe_hash
from app.ai.orchestrator import analyze_item
from app.indices import compute as idx
from app.models import RawItem, Event, IndexSnapshot
from app.database import SessionLocal

logger = logging.getLogger("ingestion.pipeline")

CONNECTORS = [
    USGSEarthquakeConnector(),
    NOAASpaceWeatherConnector(),
    GDACSConnector(),
    ReliefWebConnector(),
    RSSNewsConnector(),
    ExchangeRateConnector(),
    WorldBankPakistanCPIConnector(),
]


async def _fetch_all():
    results = {}
    for connector in CONNECTORS:
        try:
            items = await connector.fetch()
            results[connector.name] = items
            logger.info("%s: fetched %d items", connector.name, len(items))
        except Exception as e:
            logger.error("%s: connector crashed: %s", connector.name, e)
            results[connector.name] = []
    return results


def _store_raw_and_dedupe(db: Session, source: str, items: list) -> list:
    fresh = []
    for item in items:
        h = dedupe_hash(source, item.get("title", ""))
        exists = db.query(RawItem).filter(RawItem.dedupe_hash == h).first()
        if exists:
            continue
        raw = RawItem(
            source=source,
            source_url=item.get("source_url"),
            title=item.get("title"),
            body=item.get("body"),
            dedupe_hash=h,
            raw_payload=item.get("raw_payload", {}),
        )
        db.add(raw)
        db.flush()  # get raw.id without committing
        fresh.append((raw, item))
    return fresh


def _run_ai_and_store_event(db: Session, raw_item_row, item: dict):
    analysis = analyze_item(item)
    event = Event(
        raw_item_id=raw_item_row.id,
        country=analysis.get("country"),
        region=None,
        category=analysis.get("category"),
        severity=analysis.get("severity"),
        confidence=analysis.get("confidence"),
        summary=analysis.get("summary"),
        source_name=item.get("source"),
        source_url=item.get("source_url"),
        ai_model=analysis.get("ai_model"),
        lat=item.get("lat"),
        lon=item.get("lon"),
    )
    db.add(event)
    raw_item_row.processed = True


def _recompute_indices(db: Session):
    cutoff = datetime.utcnow() - timedelta(hours=48)
    recent_events = db.query(Event).filter(Event.timestamp >= cutoff).all()
    event_dicts = [
        {"category": e.category, "severity": e.severity, "timestamp": e.timestamp}
        for e in recent_events
    ]

    ai_values = {}
    for key, spec in idx.INDEX_REGISTRY.items():
        if spec["method"] == "ai_composite":
            result = idx.compute_ai_composite_index(key, spec["categories"], event_dicts)
            result["light"] = idx.value_to_light(result["value"])
            ai_values[key] = result
            db.add(IndexSnapshot(**result))

    # Live-metric indices pull their latest raw reading straight from raw_items.
    latest_quake = db.query(RawItem).filter(RawItem.source == "usgs").order_by(RawItem.fetched_at.desc()).first()
    if latest_quake and latest_quake.raw_payload:
        mag = latest_quake.raw_payload.get("properties", {}).get("mag", 0)
        result = idx.compute_live_metric_index("quake", mag, idx.scale_quake_magnitude)
        result["light"] = idx.value_to_light(result["value"])
        ai_values["quake"] = result
        db.add(IndexSnapshot(**result))

    latest_kp = db.query(RawItem).filter(RawItem.source == "noaa_space_weather").order_by(RawItem.fetched_at.desc()).first()
    if latest_kp and latest_kp.raw_payload:
        kp = float(latest_kp.raw_payload.get("kp_index", 0) or 0)
        result = idx.compute_live_metric_index("space", kp, idx.scale_kp_index)
        result["light"] = idx.value_to_light(result["value"])
        ai_values["space"] = result
        db.add(IndexSnapshot(**result))

    # Global Risk Score + World Stability Score are composites of the rest.
    if ai_values:
        avg = sum(v["value"] for v in ai_values.values()) / len(ai_values)
        global_result = {"index_key": "global", "value": round(avg, 1), "method": "composite_of_all",
                          "source_count": sum(v["source_count"] for v in ai_values.values()),
                          "explanation": f"Weighted average of {len(ai_values)} live indices.",
                          "light": idx.value_to_light(avg)}
        db.add(IndexSnapshot(**global_result))

        stability = max(0, 100 - avg)
        stability_result = {"index_key": "stability", "value": round(stability, 1), "method": "composite_of_all",
                             "source_count": global_result["source_count"],
                             "explanation": "Inverse of the Global Risk Score composite.",
                             "light": idx.value_to_light(100 - stability)}
        db.add(IndexSnapshot(**stability_result))


async def run_ingestion_cycle():
    """Entry point called by the scheduler and by the manual /api/fetch-latest endpoint."""
    started = datetime.utcnow()
    fetched = await _fetch_all()

    db = SessionLocal()
    total_new = 0
    try:
        for source, items in fetched.items():
            fresh = _store_raw_and_dedupe(db, source, items)
            for raw_row, item in fresh:
                _run_ai_and_store_event(db, raw_row, item)
                total_new += 1
        db.commit()

        _recompute_indices(db)
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()

    duration = (datetime.utcnow() - started).total_seconds()
    logger.info("Ingestion cycle complete: %d new events in %.1fs", total_new, duration)
    return {
        "new_events": total_new,
        "sources_polled": len(fetched),
        "sources_with_data": sum(1 for v in fetched.values() if v),
        "duration_seconds": round(duration, 1),
        "completed_at": datetime.utcnow().isoformat(),
    }


def run_ingestion_cycle_sync():
    return asyncio.run(run_ingestion_cycle())
