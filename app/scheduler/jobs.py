"""
app/scheduler/jobs.py — APScheduler background jobs (Bonus ⭐).

Jobs:
1. daily_digest_job — runs daily at 18:00 UTC:
   - Finds all users with ≥1 event in the last 24h
   - Reuses the same LangGraph agent pipeline (no second pipeline)
   - Sends personalized email digest via SMTP

2. qdrant_sync_retry_job — runs every 30 minutes:
   - Finds products with sync_pending=True
   - Retries Qdrant upsert
   - Clears sync_pending flag on success

Both jobs are registered in scheduler/setup.py.
"""
import logging
from datetime import datetime, timedelta, timezone

from app.config import get_settings

logger = logging.getLogger(__name__)
settings = get_settings()


async def daily_digest_job() -> None:
    """
    Daily digest: find active users, run recommendation agent, send email.
    Reuses the exact same LangGraph pipeline — not a separate implementation.
    """
    logger.info("=== Daily digest job starting ===")
    from sqlalchemy import distinct, func, select

    from app.agent.graph import run_recommendation_agent
    from app.db.models import Event, Recommendation, User
    from app.db.session import AsyncSessionLocal
    from app.scheduler.email import send_digest_email

    since = datetime.now(timezone.utc) - timedelta(hours=24)

    async with AsyncSessionLocal() as db:
        # Find users active in the last 24h
        result = await db.execute(
            select(distinct(Event.user_id)).where(Event.created_at > since)
        )
        user_ids = [row[0] for row in result.all()]

    if not user_ids:
        logger.info("Daily digest: no active users in last 24h — skipping")
        return

    logger.info("Daily digest: processing %d active users", len(user_ids))

    for user_id in user_ids:
        try:
            async with AsyncSessionLocal() as db:
                # Fetch user info
                result = await db.execute(
                    select(User).where(User.id == user_id, User.is_active == True)
                )
                user = result.scalars().first()
                if not user:
                    continue

            # Run recommendation agent (same pipeline as event-triggered recs)
            from app.agent.cache import clear_trigger
            clear_trigger(user_id)  # Bypass cooldown for scheduled digest

            rec_id = await run_recommendation_agent(
                user_id,
                trigger_reason="scheduled_daily_digest",
            )

            if not rec_id:
                logger.warning("Daily digest: no recommendation generated for user %s", user_id)
                continue

            # Fetch the generated recommendation
            async with AsyncSessionLocal() as db:
                from sqlalchemy import desc
                from app.db.models import Recommendation

                result = await db.execute(
                    select(Recommendation)
                    .where(Recommendation.id == rec_id)
                )
                rec = result.scalars().first()
                if not rec:
                    continue

            # Send email
            await send_digest_email(
                to_email=user.email,
                user_name=user.full_name or user.email.split("@")[0],
                narrative=rec.narrative,
                products=rec.products_snapshot,
            )

        except Exception as exc:
            logger.error("Daily digest failed for user %s: %s", user_id, exc, exc_info=True)

    logger.info("=== Daily digest job complete ===")


async def qdrant_sync_retry_job() -> None:
    """
    Retry Qdrant upsert for any products that failed dual-write (sync_pending=True).
    Runs every 30 minutes to ensure eventual consistency.
    """
    from sqlalchemy import select

    from app.db.models import Product
    from app.db.session import AsyncSessionLocal
    from app.products.vector import get_qdrant_service

    async with AsyncSessionLocal() as db:
        result = await db.execute(
            select(Product).where(
                Product.sync_pending == True,
                Product.is_deleted == False,
            ).limit(50)
        )
        pending = result.scalars().all()

        if not pending:
            return

        logger.info("Qdrant sync retry: %d pending products", len(pending))
        qdrant = await get_qdrant_service()
        synced = 0

        for product in pending:
            try:
                await qdrant.upsert_product(product)
                product.sync_pending = False
                synced += 1
            except Exception as exc:
                logger.error("Qdrant retry failed for product %s: %s", product.id, exc)

        if synced:
            await db.commit()
            logger.info("Qdrant sync retry: synced %d/%d products", synced, len(pending))


async def warmup_job() -> None:
    """
    Hit the local /health endpoint to keep Neon DB and Qdrant Cloud connections warm.
    """
    import httpx
    try:
        async with httpx.AsyncClient() as client:
            await client.get("http://127.0.0.1:8000/health", timeout=5.0)
    except Exception as exc:
        logger.debug("Warmup job failed: %s", exc)
