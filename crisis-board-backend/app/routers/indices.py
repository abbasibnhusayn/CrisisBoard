from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from sqlalchemy import func

from app.database import get_db
from app.models import IndexSnapshot
from app.schemas import IndexOut

router = APIRouter(prefix="/api/indices", tags=["indices"])


@router.get("", response_model=list[IndexOut])
def get_latest_indices(db: Session = Depends(get_db)):
    """Latest snapshot of each index (one row per index_key)."""
    subq = (
        db.query(IndexSnapshot.index_key, func.max(IndexSnapshot.computed_at).label("max_time"))
        .group_by(IndexSnapshot.index_key)
        .subquery()
    )
    rows = (
        db.query(IndexSnapshot)
        .join(subq, (IndexSnapshot.index_key == subq.c.index_key) & (IndexSnapshot.computed_at == subq.c.max_time))
        .all()
    )
    return rows


@router.get("/{index_key}/history", response_model=list[IndexOut])
def get_index_history(index_key: str, hours: int = 168, db: Session = Depends(get_db)):
    """Trend data for one index over the last N hours (default 7 days)."""
    from datetime import datetime, timedelta
    cutoff = datetime.utcnow() - timedelta(hours=hours)
    rows = (
        db.query(IndexSnapshot)
        .filter(IndexSnapshot.index_key == index_key, IndexSnapshot.computed_at >= cutoff)
        .order_by(IndexSnapshot.computed_at.asc())
        .all()
    )
    return rows
