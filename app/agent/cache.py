"""
app/agent/cache.py — In-memory TTL cache for recommendation trigger state.

Prevents re-triggering LLM calls within the cooldown window without
needing an extra DB query on every event batch. Cache is per user_id.

TTL = rec_min_minutes_since_last (from settings) + buffer.
"""
import logging
import uuid
from datetime import datetime, timezone

from cachetools import TTLCache

from app.config import get_settings

logger = logging.getLogger(__name__)
settings = get_settings()

# Cache: user_id (str) → last trigger datetime
# TTL = cooldown period + 60s buffer so the timer resets properly
_trigger_cache: TTLCache = TTLCache(
    maxsize=10_000,
    ttl=(settings.rec_min_minutes_since_last + 1) * 60,
)


def record_trigger(user_id: uuid.UUID) -> None:
    """Record that a recommendation was triggered for this user."""
    _trigger_cache[str(user_id)] = datetime.now(timezone.utc)
    logger.debug("Trigger recorded for user %s", user_id)


def get_last_trigger_time(user_id: uuid.UUID) -> datetime | None:
    """Return the last time a recommendation was triggered, or None."""
    return _trigger_cache.get(str(user_id))


def clear_trigger(user_id: uuid.UUID) -> None:
    """Manually clear cached trigger state (e.g. for testing)."""
    _trigger_cache.pop(str(user_id), None)
