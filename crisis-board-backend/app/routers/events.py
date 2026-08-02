from typing import Optional
from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Event
from app.schemas import EventOut

router = APIRouter(prefix="/api/events", tags=["events"])


@router.get("", response_model=list[EventOut])
def list_events(
    category: Optional[str] = None,
    country: Optional[str] = None,
    limit: int = Query(50, le=200),
    db: Session = Depends(get_db),
):
    q = db.query(Event).order_by(Event.timestamp.desc())
    if category:
        q = q.filter(Event.category == category)
    if country:
        q = q.filter(Event.country.ilike(f"%{country}%"))
    return q.limit(limit).all()
