from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Event, RawItem
from app.schemas import EventOut

router = APIRouter(prefix="/api/pakistan", tags=["pakistan"])


@router.get("/events", response_model=list[EventOut])
def pakistan_events(limit: int = 30, db: Session = Depends(get_db)):
    return (
        db.query(Event)
        .filter(Event.country.ilike("%pakistan%"))
        .order_by(Event.timestamp.desc())
        .limit(limit)
        .all()
    )


@router.get("/economic")
def pakistan_economic(db: Session = Depends(get_db)):
    """Latest real readings feeding the Pakistan economic tiles."""
    fx = db.query(RawItem).filter(RawItem.source == "exchange_rate").order_by(RawItem.fetched_at.desc()).first()
    cpi = db.query(RawItem).filter(RawItem.source == "worldbank_pk_cpi").order_by(RawItem.fetched_at.desc()).first()
    return {
        "exchange_rate": {
            "value": fx.raw_payload.get("rate") if fx else None,
            "as_of": fx.fetched_at.isoformat() if fx else None,
            "source": "open.er-api.com",
        },
        "inflation_cpi": {
            "value": cpi.raw_payload.get("value") if cpi else None,
            "period": cpi.raw_payload.get("date") if cpi else None,
            "source": "World Bank (FP.CPI.TOTL.ZG)",
        },
    }
