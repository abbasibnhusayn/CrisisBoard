from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy.orm import Session
from sqlalchemy import func

from app.database import get_db
from app.models import IndexSnapshot, Event
from app.config import settings

router = APIRouter(prefix="/api/chat", tags=["chat"])


class ChatRequest(BaseModel):
    message: str


class ChatResponse(BaseModel):
    reply: str
    sources: list[str]


@router.post("", response_model=ChatResponse)
def chat(req: ChatRequest, db: Session = Depends(get_db)):
    """Grounded chat: pulls the current index snapshot + recent events into
    the prompt so the model answers from what Crisis Board has actually
    ingested, not from general knowledge, and cites what it used."""
    subq = (
        db.query(IndexSnapshot.index_key, func.max(IndexSnapshot.computed_at).label("max_time"))
        .group_by(IndexSnapshot.index_key).subquery()
    )
    latest_indices = (
        db.query(IndexSnapshot)
        .join(subq, (IndexSnapshot.index_key == subq.c.index_key) & (IndexSnapshot.computed_at == subq.c.max_time))
        .all()
    )
    recent_events = db.query(Event).order_by(Event.timestamp.desc()).limit(10).all()

    context_lines = [f"{i.index_key}: {i.value} ({i.light})" for i in latest_indices]
    context_lines += [f"[{e.category}/{e.severity}] {e.summary} (source: {e.source_name})" for e in recent_events]

    if not settings.anthropic_api_key:
        return ChatResponse(
            reply="AI chat is not configured on this deployment (no ANTHROPIC_API_KEY set). "
                  "Set it in your environment to enable grounded answers.",
            sources=[],
        )

    import anthropic
    client = anthropic.Anthropic(api_key=settings.anthropic_api_key)
    system = (
        "You are the Crisis Board assistant. Answer ONLY using the CONTEXT provided below — "
        "current index readings and recent AI-analyzed events. If the context doesn't cover "
        "the question, say so plainly rather than guessing. Always mention your confidence is "
        "based on the current data snapshot, not certainty. Keep answers under 120 words.\n\n"
        "CONTEXT:\n" + "\n".join(context_lines)
    )
    resp = client.messages.create(
        model=settings.claude_model, max_tokens=300,
        system=system, messages=[{"role": "user", "content": req.message}],
    )
    reply = "".join(b.text for b in resp.content if b.type == "text")
    sources = list({e.source_name for e in recent_events if e.source_name})
    return ChatResponse(reply=reply, sources=sources)
