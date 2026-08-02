from datetime import datetime, timedelta
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Event, ForecastCache
from app.schemas import ForecastOut
from app.ai.orchestrator import generate_forecast
from app.config import settings

router = APIRouter(prefix="/api/forecast", tags=["forecast"])

WINDOW_HOURS = {"short": 24, "medium": 168, "long": 720}
CACHE_TTL_MINUTES = 60  # regenerate at most once an hour per topic/window


@router.get("/{topic}/{window}", response_model=ForecastOut)
def get_forecast(topic: str, window: str, db: Session = Depends(get_db)):
    if window not in WINDOW_HOURS:
        raise HTTPException(400, "window must be short, medium, or long")

    cached = (
        db.query(ForecastCache)
        .filter(ForecastCache.topic == topic, ForecastCache.window == window)
        .order_by(ForecastCache.generated_at.desc())
        .first()
    )
    if cached and cached.generated_at > datetime.utcnow() - timedelta(minutes=CACHE_TTL_MINUTES):
        payload = cached.payload
        return ForecastOut(
            topic=topic, window=window, confidence=cached.confidence,
            key_drivers=payload.get("key_drivers", []), unknown_factors=payload.get("unknown_factors", []),
            scenarios=payload.get("scenarios", {}), generated_at=cached.generated_at,
        )

    cutoff = datetime.utcnow() - timedelta(hours=48)
    events = (
        db.query(Event)
        .filter(Event.timestamp >= cutoff)
        .filter(Event.country.ilike(f"%{topic}%") if topic.lower() != "global" else True)
        .order_by(Event.timestamp.desc())
        .limit(15)
        .all()
    )
    indicators = [f"[{e.severity}] {e.category}: {e.summary}" for e in events] or [
        "No recent AI-analyzed events matched this topic in the lookback window."
    ]

    result = generate_forecast(topic, window, indicators)

    row = ForecastCache(
        topic=topic, window=window, confidence=result.get("confidence", 0),
        payload=result, model_ensemble=settings.claude_model,
    )
    db.add(row)
    db.commit()

    return ForecastOut(
        topic=topic, window=window, confidence=result.get("confidence", 0),
        key_drivers=result.get("key_drivers", []), unknown_factors=result.get("unknown_factors", []),
        scenarios=result.get("scenarios", {}), generated_at=row.generated_at,
    )
