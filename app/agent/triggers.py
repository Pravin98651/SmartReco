"""
app/agent/triggers.py — Smart recommendation trigger logic.

Trigger conditions (checked in order):
1. Cache guard: if we recently triggered (within cooldown window), skip.
2. New events: user must have ≥ REC_MIN_NEW_EVENTS events since last recommendation.
3. Cooldown: at least REC_MIN_MINUTES_SINCE_LAST minutes must have passed.

Trigger reason is logged alongside each stored recommendation for transparency.
"""
import logging
import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.agent.cache import get_last_trigger_time, record_trigger
from app.config import get_settings
from app.db.models import Event, Recommendation

logger = logging.getLogger(__name__)
settings = get_settings()


async def should_trigger(
    user_id: uuid.UUID,
    db: AsyncSession,
) -> tuple[bool, str]:
    """
    Determines whether the recommendation agent should run for this user.
    Returns (should_run: bool, reason: str).

    Design: fast cache check first, then DB queries only if needed.
    """
    # 1. Check in-memory TTL cache first (avoids DB query most of the time)
    cached_time = get_last_trigger_time(user_id)
    if cached_time is not None:
        elapsed = (datetime.now(timezone.utc) - cached_time).total_seconds()
        cooldown_secs = settings.rec_min_minutes_since_last * 60
        if elapsed < cooldown_secs:
            logger.debug(
                "User %s: trigger suppressed by cache (%.0fs remaining in cooldown)",
                user_id, cooldown_secs - elapsed
            )
            return False, "cooldown_cache"

    # 2. Get the latest stored recommendation for this user
    rec_result = await db.execute(
        select(Recommendation)
        .where(Recommendation.user_id == user_id)
        .order_by(Recommendation.created_at.desc())
        .limit(1)
    )
    last_rec = rec_result.scalars().first()

    # 3. Check cooldown against DB timestamp
    if last_rec is not None:
        last_rec_time = last_rec.created_at
        if last_rec_time.tzinfo is None:
            last_rec_time = last_rec_time.replace(tzinfo=timezone.utc)
        elapsed_minutes = (datetime.now(timezone.utc) - last_rec_time).total_seconds() / 60
        if elapsed_minutes < settings.rec_min_minutes_since_last:
            logger.debug(
                "User %s: trigger suppressed by DB cooldown (%.1f min remaining)",
                user_id, settings.rec_min_minutes_since_last - elapsed_minutes
            )
            return False, "cooldown_db"

    # 4. Count new events since last recommendation
    since_time = last_rec.created_at if last_rec else datetime.now(timezone.utc) - timedelta(days=7)
    if since_time.tzinfo is None:
        since_time = since_time.replace(tzinfo=timezone.utc)

    count_result = await db.execute(
        select(func.count())
        .select_from(Event)
        .where(
            Event.user_id == user_id,
            Event.created_at > since_time,
        )
    )
    new_event_count = count_result.scalar() or 0

    if new_event_count < settings.rec_min_new_events:
        logger.debug(
            "User %s: only %d new events (need %d) — skipping trigger",
            user_id, new_event_count, settings.rec_min_new_events
        )
        return False, f"insufficient_events:{new_event_count}/{settings.rec_min_new_events}"

    # 5. All conditions met — trigger!
    reason = (
        f"triggered:{new_event_count}_new_events,"
        f"last_rec={'never' if not last_rec else last_rec.created_at.strftime('%Y-%m-%dT%H:%M:%SZ')}"
    )
    record_trigger(user_id)  # Update cache to prevent immediate re-trigger
    logger.info("Triggering recommendation agent for user %s: %s", user_id, reason)
    return True, reason


async def should_trigger_for_page_load(
    user_id: uuid.UUID,
    db: AsyncSession,
) -> tuple[bool, str]:
    """
    Stale-check for when a user visits the recommendations page.
    Triggers if last recommendation is older than REC_STALE_HOURS.
    """
    rec_result = await db.execute(
        select(Recommendation)
        .where(Recommendation.user_id == user_id)
        .order_by(Recommendation.created_at.desc())
        .limit(1)
    )
    last_rec = rec_result.scalars().first()

    if last_rec is None:
        # No recommendations yet — check if user has any events
        count_result = await db.execute(
            select(func.count()).select_from(Event).where(Event.user_id == user_id)
        )
        event_count = count_result.scalar() or 0
        if event_count > 0:
            record_trigger(user_id)
            return True, f"first_recommendation:user_has_{event_count}_events"
        return False, "no_events_yet"

    last_rec_time = last_rec.created_at
    if last_rec_time.tzinfo is None:
        last_rec_time = last_rec_time.replace(tzinfo=timezone.utc)

    age_hours = (datetime.now(timezone.utc) - last_rec_time).total_seconds() / 3600
    if age_hours > settings.rec_stale_hours:
        record_trigger(user_id)
        return True, f"stale_recommendation:{age_hours:.1f}h_old"

    return False, "recommendation_is_fresh"
