"""
app/scheduler/setup.py — APScheduler configuration and startup.

Uses AsyncIOScheduler (in-process, no broker needed for hackathon scale).
Registered in FastAPI lifespan — starts with the app, stops cleanly on shutdown.

Jobs registered:
- daily_digest_job: cron, 18:00 UTC daily
- qdrant_sync_retry_job: interval, every 30 minutes
"""
import logging

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger
from apscheduler.triggers.interval import IntervalTrigger

logger = logging.getLogger(__name__)

# Scheduler singleton
scheduler = AsyncIOScheduler(timezone="UTC")


def setup_scheduler() -> AsyncIOScheduler:
    """Register all jobs and return the configured scheduler."""
    from app.scheduler.jobs import daily_digest_job, qdrant_sync_retry_job, warmup_job

    # Daily digest at 18:00 UTC
    scheduler.add_job(
        daily_digest_job,
        trigger=CronTrigger(hour=18, minute=0, timezone="UTC"),
        id="daily_digest",
        name="Daily Recommendation Digest",
        replace_existing=True,
        misfire_grace_time=3600,  # Allow up to 1h late start
    )
    logger.info("Scheduled: daily_digest_job at 18:00 UTC")

    # Qdrant sync retry every 2 minutes
    scheduler.add_job(
        qdrant_sync_retry_job,
        trigger=IntervalTrigger(minutes=2),
        id="qdrant_sync_retry",
        name="Qdrant Sync Retry",
        replace_existing=True,
        misfire_grace_time=300,
    )
    logger.info("Scheduled: qdrant_sync_retry_job every 2 minutes")
    # Warmup job every 5 minutes
    scheduler.add_job(
        warmup_job,
        trigger=IntervalTrigger(minutes=5),
        id="warmup",
        name="Keep-Alive Warmup",
        replace_existing=True,
    )
    logger.info("Scheduled: warmup_job every 5 minutes")

    return scheduler
