from datetime import datetime
from typing import Optional, List, Dict
from pydantic import BaseModel


class IndexOut(BaseModel):
    index_key: str
    value: float
    light: str
    method: str
    explanation: Optional[str] = None
    source_count: int = 0
    computed_at: datetime

    class Config:
        from_attributes = True


class EventOut(BaseModel):
    id: str
    timestamp: datetime
    country: Optional[str]
    category: Optional[str]
    severity: Optional[str]
    confidence: Optional[float]
    summary: Optional[str]
    source_name: Optional[str]
    source_url: Optional[str]
    ai_model: Optional[str]

    class Config:
        from_attributes = True


class ForecastOut(BaseModel):
    topic: str
    window: str
    confidence: float
    key_drivers: List[str]
    unknown_factors: List[str]
    scenarios: Dict[str, str]
    generated_at: datetime
    disclaimer: str = (
        "AI-generated estimate based on publicly available information. "
        "This is a probabilistic analysis, not a verified fact."
    )


class FetchLatestResponse(BaseModel):
    new_events: int
    sources_polled: int
    sources_with_data: int
    duration_seconds: float
    completed_at: str
