import logging
import threading

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import settings
from app.database import Base, engine
from app.routers import indices, events, forecast, chat, pakistan
from app.ingestion.pipeline import run_ingestion_cycle
from app.schemas import FetchLatestResponse
from app.scheduler import start_scheduler

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
logger = logging.getLogger("main")

app = FastAPI(title="Crisis Board API", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(indices.router)
app.include_router(events.router)
app.include_router(forecast.router)
app.include_router(chat.router)
app.include_router(pakistan.router)


@app.on_event("startup")
def on_startup():
    # Creates tables if they don't exist yet — fine for first boot; for
    # ongoing schema changes use Alembic migrations instead (not included
    # here to keep this skeleton focused).
    Base.metadata.create_all(bind=engine)

    scheduler = start_scheduler()
    app.state.scheduler = scheduler

    # Kick off one ingestion cycle immediately on boot, in the background,
    # so the dashboard isn't empty while waiting for the first 5-minute tick.
    def _first_run():
        import asyncio
        asyncio.run(run_ingestion_cycle())

    threading.Thread(target=_first_run, daemon=True).start()
    logger.info("Crisis Board API started. AI providers enabled: %s", settings.ai_providers_enabled or "NONE")


@app.get("/api/health")
def health():
    return {
        "status": "ok",
        "ai_providers_enabled": settings.ai_providers_enabled,
        "ingest_interval_minutes": settings.ingest_interval_minutes,
    }


@app.post("/api/fetch-latest", response_model=FetchLatestResponse)
async def fetch_latest():
    """This is what the frontend's 'Fetch Latest Status' button calls —
    triggers a real ingestion cycle on demand instead of waiting for the
    next scheduled tick."""
    result = await run_ingestion_cycle()
    return result
