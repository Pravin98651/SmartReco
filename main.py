"""
main.py — SmartReco FastAPI application entry point.

Lifecycle:
1. Startup: init DB tables, seed catalog, bootstrap Qdrant, start scheduler
2. Runtime: serve all routes
3. Shutdown: stop scheduler cleanly

All LLM/AI calls in this application go through Mesh API
(https://api.meshapi.ai/v1) via the OpenAI SDK — mandatory requirement.
"""
import logging
import os
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from app.config import get_settings

# Configure logging before anything else
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger(__name__)
settings = get_settings()

# Set LangSmith env vars from settings (must happen before langgraph imports)
os.environ["LANGCHAIN_API_KEY"] = settings.langchain_api_key
os.environ["LANGCHAIN_TRACING_V2"] = settings.langchain_tracing_v2
os.environ["LANGCHAIN_PROJECT"] = settings.langchain_project


@asynccontextmanager
async def lifespan(app: FastAPI):
    """FastAPI lifespan: startup → yield → shutdown."""
    logger.info("=== SmartReco starting up ===")

    # 1. Initialise database (create tables + seed catalog + admin user)
    try:
        from app.db.init_db import init_db
        await init_db()
        logger.info("Database initialised.")
    except Exception as exc:
        logger.error("DB init failed: %s", exc, exc_info=True)

    # 2. Ensure Qdrant collection exists
    try:
        from app.products.vector import get_qdrant_service
        qdrant = await get_qdrant_service()
        await qdrant.ensure_collection()
        logger.info("Qdrant collection verified.")
    except Exception as exc:
        logger.error("Qdrant init failed: %s", exc, exc_info=True)

    # 3. Start APScheduler (daily digest + Qdrant sync retry)
    try:
        from app.scheduler.setup import setup_scheduler
        sched = setup_scheduler()
        sched.start()
        logger.info("Scheduler started.")
    except Exception as exc:
        logger.error("Scheduler start failed: %s", exc, exc_info=True)
        sched = None

    logger.info("=== SmartReco ready ===")
    yield  # App runs here

    # Shutdown
    logger.info("=== SmartReco shutting down ===")
    if sched and sched.running:
        sched.shutdown(wait=False)
        logger.info("Scheduler stopped.")


# ─── App creation ─────────────────────────────────────────────────────────────

app = FastAPI(
    title="SmartReco",
    description="AI-Powered Behavioral Recommendation Platform — SmartReco Build Challenge 2026",
    version="1.0.0",
    lifespan=lifespan,
    docs_url="/api/docs",
    redoc_url="/api/redoc",
)

# Static files and templates
app.mount("/static", StaticFiles(directory="static"), name="static")
templates = Jinja2Templates(directory="templates")


# ─── Register routers ─────────────────────────────────────────────────────────

from app.auth.router import router as auth_router
from app.products.router import router as products_router
from app.events.router import router as events_router
from app.recommendations.router import router as recommendations_router

app.include_router(auth_router)
app.include_router(products_router)
app.include_router(events_router)
app.include_router(recommendations_router)


# ─── Root redirect ────────────────────────────────────────────────────────────

@app.get("/api/recommendations")
async def recommendations_stub():
    return {"status": "moved to frontend templates"}


@app.get("/health")
async def health_check():
    """
    Warms up Neon (Postgres) and Qdrant Cloud connections.
    Crucial for preventing cold-start timeouts during live judging.
    """
    from sqlalchemy import text
    from app.db.session import engine
    from app.products.vector import get_qdrant_service

    status = {"db": "ok", "qdrant": "ok"}
    try:
        async with engine.begin() as conn:
            await conn.execute(text("SELECT 1"))
    except Exception as e:
        status["db"] = f"error: {str(e)}"
    
    try:
        qdrant = await get_qdrant_service()
        await qdrant.client.get_collections()
    except Exception as e:
        status["qdrant"] = f"error: {str(e)}"
        
    return status


# ─── Global exception handler ─────────────────────────────────────────────────

@app.exception_handler(404)
async def not_found_handler(request: Request, exc):
    return templates.TemplateResponse(
        "base.html",
        {
            "request": request,
            "current_user": None,
            "error_404": True,
        },
        status_code=404,
    )
