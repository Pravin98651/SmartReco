"""
app/events/router.py — Behavioral event ingestion endpoint.

Design decisions:
- Single /events/batch endpoint accepts up to 50 events per call.
- Bulk INSERT via SQLAlchemy for one DB round-trip instead of N.
- Returns immediately (fire-and-forget trigger check runs async).
- Invalid product_ids are silently dropped to avoid JS errors breaking tracking.
"""
import asyncio
import logging
import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.dependencies import get_current_user
from app.db.models import Event, EventType, Product, User
from app.db.session import get_db
from app.events.schemas import EventBatch, EventOut

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/events", tags=["events"])

VALID_EVENT_TYPES = {e.value for e in EventType}


@router.post("/batch", status_code=202)
async def ingest_batch(
    body: EventBatch,
    background_tasks: BackgroundTasks,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """
    Accepts a batch of up to 50 events. Validates and bulk-inserts.
    After commit, enqueues a background check to see if recommendations
    should be refreshed (smart trigger — not every event causes an LLM call).
    """
    if not body.events:
        return {"ingested": 0}

    # Collect product IDs to validate in one query
    product_ids = {
        e.product_id for e in body.events if e.product_id is not None
    }
    valid_product_ids: set[uuid.UUID] = set()
    if product_ids:
        result = await db.execute(
            select(Product.id).where(
                Product.id.in_(product_ids),
                Product.is_deleted == False,
            )
        )
        valid_product_ids = {row[0] for row in result.all()}

    events_to_insert = []
    for ev in body.events:
        event_type = ev.event_type if ev.event_type in VALID_EVENT_TYPES else "click"
        product_id = ev.product_id if ev.product_id in valid_product_ids else None
        events_to_insert.append(
            Event(
                user_id=current_user.id,
                event_type=event_type,
                product_id=product_id,
                search_query=ev.search_query,
                event_metadata=ev.event_metadata,
                client_timestamp=ev.client_timestamp
                or datetime.now(timezone.utc),
            )
        )

    for ev in events_to_insert:
        db.add(ev)
    await db.commit()

    # Enqueue async trigger check (non-blocking — returns 202 immediately)
    background_tasks.add_task(
        _check_recommendation_trigger, str(current_user.id)
    )

    return {"ingested": len(events_to_insert)}


async def _check_recommendation_trigger(user_id: str) -> None:
    """Background task: check if we should regenerate recommendations."""
    try:
        from app.agent.triggers import should_trigger
        from app.agent.graph import run_recommendation_agent
        from app.db.session import AsyncSessionLocal

        async with AsyncSessionLocal() as session:
            trigger, reason = await should_trigger(uuid.UUID(user_id), session)
            if trigger:
                logger.info("Trigger fired for user %s: %s", user_id, reason)
                await run_recommendation_agent(uuid.UUID(user_id), reason)
    except Exception as exc:
        logger.error("Recommendation trigger error for user %s: %s", user_id, exc)


@router.get("/me", response_model=list[EventOut])
async def my_events(
    limit: int = 50,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Return the current user's recent events (for debugging)."""
    from sqlalchemy import desc
    result = await db.execute(
        select(Event)
        .where(Event.user_id == current_user.id)
        .order_by(desc(Event.created_at))
        .limit(min(limit, 200))
    )
    return result.scalars().all()
