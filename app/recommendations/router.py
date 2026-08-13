"""
app/recommendations/router.py — Recommendations display + refresh endpoints.

GET /recommendations — HTML page showing stored recommendation + products
POST /recommendations/refresh — Force refresh (admin/dev helper)
GET /api/recommendations/me — JSON API for current recommendation
"""
import logging
import uuid

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.dependencies import get_current_user, require_admin
from app.db.models import Recommendation, User
from app.db.session import get_db

logger = logging.getLogger(__name__)
router = APIRouter(tags=["recommendations"])
templates = Jinja2Templates(directory="templates")


@router.get("/recommendations", response_class=HTMLResponse)
async def recommendations_page(
    request: Request,
    background_tasks: BackgroundTasks,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """
    Show the user's latest personalized recommendation.
    If the recommendation is stale (> REC_STALE_HOURS old), trigger a
    background refresh — the current rec is still shown immediately.
    """
    from app.agent.triggers import should_trigger_for_page_load

    # Check if we should refresh (non-blocking — user sees current rec immediately)
    trigger, reason = await should_trigger_for_page_load(current_user.id, db)
    if trigger:
        logger.info(
            "Page-load trigger for user %s: %s — refreshing in background",
            current_user.id, reason
        )
        background_tasks.add_task(
            _run_agent_background, str(current_user.id), reason
        )

    # Fetch the latest stored recommendation
    result = await db.execute(
        select(Recommendation)
        .where(Recommendation.user_id == current_user.id)
        .order_by(desc(Recommendation.created_at))
        .limit(1)
    )
    recommendation = result.scalars().first()

    # Fetch past recommendations (for history display)
    history_result = await db.execute(
        select(Recommendation)
        .where(Recommendation.user_id == current_user.id)
        .order_by(desc(Recommendation.created_at))
        .limit(5)
    )
    history = history_result.scalars().all()

    return templates.TemplateResponse(
        "recommendations.html",
        {
            "request": request,
            "current_user": current_user,
            "recommendation": recommendation,
            "history": history[1:] if len(history) > 1 else [],
            "is_refreshing": trigger,
        },
    )


@router.post("/recommendations/refresh", response_class=HTMLResponse)
async def force_refresh(
    background_tasks: BackgroundTasks,
    current_user: User = Depends(get_current_user),
):
    """Force a recommendation refresh (ignores trigger conditions)."""
    from app.agent.cache import clear_trigger

    clear_trigger(current_user.id)
    background_tasks.add_task(
        _run_agent_background, str(current_user.id), "manual_refresh"
    )
    return RedirectResponse("/recommendations", status_code=302)


# ─── JSON API ─────────────────────────────────────────────────────────────────

@router.get("/api/recommendations/me")
async def api_my_recommendation(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Return the latest recommendation as JSON."""
    result = await db.execute(
        select(Recommendation)
        .where(Recommendation.user_id == current_user.id)
        .order_by(desc(Recommendation.created_at))
        .limit(1)
    )
    rec = result.scalars().first()
    if not rec:
        return JSONResponse({"recommendation": None})

    return JSONResponse({
        "recommendation": {
            "id": str(rec.id),
            "narrative": rec.narrative,
            "products": rec.products_snapshot,
            "trigger_reason": rec.trigger_reason,
            "created_at": rec.created_at.isoformat(),
        }
    })


# ─── Admin endpoints ──────────────────────────────────────────────────────────

@router.post("/admin/recommendations/sync-qdrant")
async def sync_pending_products(
    current_user: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    """
    Admin endpoint: manually trigger Qdrant sync for any sync_pending products.
    Normally handled by the scheduled job, but available for manual runs.
    """
    from app.db.models import Product
    from app.products.vector import get_qdrant_service

    result = await db.execute(
        select(Product).where(Product.sync_pending == True, Product.is_deleted == False)
    )
    pending = result.scalars().all()

    if not pending:
        return {"synced": 0, "message": "No pending products"}

    qdrant = await get_qdrant_service()
    synced = 0
    failed = 0
    for product in pending:
        try:
            await qdrant.upsert_product(product)
            product.sync_pending = False
            synced += 1
        except Exception as exc:
            logger.error("Sync failed for product %s: %s", product.id, exc)
            failed += 1

    await db.commit()
    return {"synced": synced, "failed": failed}


@router.get("/admin/vector-status")
async def vector_status(current_user: User = Depends(require_admin)):
    """Check Qdrant collection stats."""
    from app.products.vector import get_qdrant_service

    qdrant = await get_qdrant_service()
    try:
        info = await qdrant.client.get_collection(qdrant.collection)
        return {
            "collection": qdrant.collection,
            "vectors_count": info.vectors_count,
            "indexed_vectors_count": info.indexed_vectors_count,
            "status": str(info.status),
        }
    except Exception as exc:
        return {"error": str(exc)}


async def _run_agent_background(user_id: str, trigger_reason: str) -> None:
    """Background wrapper for the agent pipeline."""
    try:
        from app.agent.graph import run_recommendation_agent
        await run_recommendation_agent(uuid.UUID(user_id), trigger_reason)
    except Exception as exc:
        logger.error("Background agent run failed for user %s: %s", user_id, exc)
