import logging

from apscheduler.schedulers.background import BackgroundScheduler
import redis

from app.config import settings
from app.ingestion.pipeline import run_ingestion_cycle_sync

logger = logging.getLogger("scheduler")

_redis = redis.from_url(settings.redis_url, decode_responses=True)
LOCK_KEY = "crisisboard:ingestion:lock"


def _locked_ingestion_job():
    # If Railway/Render ever runs more than one instance of this service,
    # this lock keeps two workers from double-fetching the same 5-minute cycle.
    got_lock = _redis.set(LOCK_KEY, "1", nx=True, ex=280)
    if not got_lock:
        logger.info("Ingestion cycle already running elsewhere — skipping this tick.")
        return
    try:
        run_ingestion_cycle_sync()
    finally:
        _redis.delete(LOCK_KEY)


def start_scheduler() -> BackgroundScheduler:
    scheduler = BackgroundScheduler(timezone="UTC")
    scheduler.add_job(
        _locked_ingestion_job,
        "interval",
        minutes=settings.ingest_interval_minutes,
        id="ingestion_cycle",
        next_run_time=None,  # first run is kicked off explicitly at startup, see main.py
        max_instances=1,
    )
    scheduler.start()
    logger.info("Scheduler started: ingestion every %s minutes", settings.ingest_interval_minutes)
    return scheduler
