import uuid
from datetime import datetime

from sqlalchemy import (
    Column, String, Float, Integer, Text, DateTime, Boolean, ForeignKey, JSON
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship

from app.database import Base


def gen_uuid():
    return str(uuid.uuid4())


class RawItem(Base):
    """One fetched item before AI processing — an article, RSS entry, API
    record. Kept so ingestion is auditable and re-runnable without re-fetching."""
    __tablename__ = "raw_items"

    id = Column(UUID(as_uuid=False), primary_key=True, default=gen_uuid)
    source = Column(String, nullable=False)          # e.g. "usgs", "gdacs", "bbc_rss"
    source_url = Column(Text)
    title = Column(Text)
    body = Column(Text)
    published_at = Column(DateTime, nullable=True)
    fetched_at = Column(DateTime, default=datetime.utcnow)
    dedupe_hash = Column(String, index=True)          # sha256 of normalized title+source
    raw_payload = Column(JSON)                        # original record, for debugging
    processed = Column(Boolean, default=False)


class Event(Base):
    """An AI-processed, deduplicated crisis event shown on the timeline."""
    __tablename__ = "events"

    id = Column(UUID(as_uuid=False), primary_key=True, default=gen_uuid)
    raw_item_id = Column(UUID(as_uuid=False), ForeignKey("raw_items.id"), nullable=True)
    timestamp = Column(DateTime, default=datetime.utcnow)
    country = Column(String)
    region = Column(String)
    category = Column(String)          # Military, Weather, Economic, Maritime, Cyber, ...
    severity = Column(String)          # Low, Moderate, High, Critical
    confidence = Column(Float)         # 0-100, from AI cross-check
    summary = Column(Text)             # AI-generated summary (paraphrased, not copied)
    source_name = Column(String)
    source_url = Column(Text)
    ai_model = Column(String)          # which model(s) produced this analysis
    lat = Column(Float, nullable=True)
    lon = Column(Float, nullable=True)


class IndexSnapshot(Base):
    """One computed value of one of the 15 dashboard indices at a point in time."""
    __tablename__ = "index_snapshots"

    id = Column(UUID(as_uuid=False), primary_key=True, default=gen_uuid)
    index_key = Column(String, index=True)    # "conflict", "oil", "quake", ...
    value = Column(Float)
    light = Column(String)                    # white/green/yellow/mustard/red/black
    computed_at = Column(DateTime, default=datetime.utcnow, index=True)
    method = Column(String)                   # "live_api", "ai_composite", "hybrid"
    explanation = Column(Text)                # short AI rationale for the value
    source_count = Column(Integer, default=0)


class ForecastCache(Base):
    """Cached AI forecast output (the 'What May Happen Next' engine) so we
    don't re-call the LLM ensemble on every page view."""
    __tablename__ = "forecast_cache"

    id = Column(UUID(as_uuid=False), primary_key=True, default=gen_uuid)
    topic = Column(String, index=True)   # "pakistan", "west_asia", ...
    window = Column(String)              # "short", "medium", "long"
    generated_at = Column(DateTime, default=datetime.utcnow)
    confidence = Column(Float)
    payload = Column(JSON)               # scenarios, drivers, unknowns
    model_ensemble = Column(String)      # e.g. "claude,gpt-4o"


class AlertSubscription(Base):
    __tablename__ = "alert_subscriptions"

    id = Column(UUID(as_uuid=False), primary_key=True, default=gen_uuid)
    user_id = Column(String, index=True)
    category = Column(String)           # "conflict", "pakistan", "weather", ...
    channel = Column(String)            # "email", "webhook"
    target = Column(String)             # email address or webhook URL
    created_at = Column(DateTime, default=datetime.utcnow)
