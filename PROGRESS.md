# SmartReco Project State & Decisions

**Status:** Demo-ready & Polished
**Last Updated:** August 2026

## What is Built
- **Dual-Write Catalog Sync**: Postgres serves as the source of truth for products. A background scheduler (`app/scheduler`) safely syncs changes to Qdrant Cloud.
- **Agentic Recommendation Engine (`app/agent`)**: LangGraph-powered AI that analyzes user behavior, infers an interest profile with time-decay, and writes a personalized narrative.
- **Grounding Fallback**: A hard-gate cross-check that forces the LLM to only recommend actual product IDs retrieved from Qdrant. If the LLM hallucinates 100% fake IDs, it gracefully falls back to the top 3 semantic matches with a safe message.
- **Event Ingestion**: A lightweight, buffered `POST /events/batch` endpoint.
- **Admin Dashboard**: Real-time observability of triggers, vector sync status, and LLM behavior with a "Force Resync" button.

## Key Technical Decisions
1. **Efficiency Tradeoff**: We explicitly optimized the recommendation pipeline to execute exactly **2 LLM calls per trigger** (Summarization/Profile Inference -> Generation). We skipped reranking to strictly cap API costs and latency.
2. **Security**: We opted out of heavy CSRF-token libraries in favor of native mitigation using `SameSite=Lax + HttpOnly` cookies for our custom JWT implementation.
3. **Trigger Logic**: Recommendations don't run on every click. They run in the background (fire-and-forget) after 5 events, protecting the LLM rate limits.
4. **Testing**: CI is configured with `pytest`. The LLM is thoroughly mocked using `AsyncMock` so tests prove the grounding logic is structurally sound without burning real API credits.

## Pending / Future Work
- Adding user-facing profile controls (letting users explicitly delete inferred interests).
- Upgrading to a distributed task queue (Celery/Redis) if traffic exceeds FastAPI `BackgroundTasks` capacity.
- Adding full-text search fallback if vector search fails.
