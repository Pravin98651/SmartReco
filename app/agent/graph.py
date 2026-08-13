"""
app/agent/graph.py — LangGraph-powered recommendation agent (Bonus ⭐).

Pipeline (nodes in order):
  load_recent_activity
    → summarize_interests        (Mesh API call #1)
    → retrieve_products          (Qdrant semantic search)
    → generate_narrative         (Mesh API call #2 — GPT-4o via Mesh)
    → persist_recommendation     (DB write)

All Mesh API calls use the OpenAI SDK pointed at https://api.meshapi.ai/v1.
All nodes are decorated with @traceable for LangSmith observability (Bonus ⭐).
"""
import json
import logging
import os
import uuid
from datetime import datetime, timedelta, timezone
from typing import Annotated, Optional, TypedDict

from app.config import get_settings
settings = get_settings()

from langchain_core.messages import HumanMessage
from langsmith import traceable
from openai import AsyncOpenAI
from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Event, Product, Recommendation, User
from app.db.session import AsyncSessionLocal
from app.products.vector import get_qdrant_service

logger = logging.getLogger(__name__)

# Mesh API client — ALL LLM calls go through Mesh API
_mesh = AsyncOpenAI(
    base_url=settings.mesh_base_url,
    api_key=settings.mesh_api_key,
)


# ─── Agent State ─────────────────────────────────────────────────────────────

class AgentState(TypedDict):
    user_id: str
    trigger_reason: str
    # Activity data
    recent_events: list[dict]
    total_event_count: int
    interest_profile: dict  # existing profile from DB
    # Interest profile
    interest_summary: str
    inferred_categories: list[str]
    inferred_max_price: Optional[float]
    inferred_level: Optional[str]
    # Retrieval
    retrieval_query: str
    retrieved_products: list[dict]
    # Generation
    narrative: str
    recommended_product_ids: list[str]
    # Output
    recommendation_id: Optional[str]
    llm_calls_made: int
    error: Optional[str]


FALLBACK_MESSAGE = (
    "We're still learning your preferences — here are some popular courses "
    "in categories you've recently explored."
)


# ─── Node functions ────────────────────────────────────────────────────────────

@traceable(name="load_recent_activity")
async def load_recent_activity(state: AgentState, db: AsyncSession) -> AgentState:
    """
    Load the user's recent behavioral events from PostgreSQL.
    Fetches the last 100 events (last 7 days) to build interest profile.
    """
    user_id = uuid.UUID(state["user_id"])
    since = datetime.now(timezone.utc) - timedelta(days=7)

    result = await db.execute(
        select(Event)
        .where(Event.user_id == user_id, Event.created_at > since)
        .order_by(desc(Event.created_at))
        .limit(100)
    )
    events = result.scalars().all()

    count_result = await db.execute(
        select(Event).where(Event.user_id == user_id).limit(1)
    )

    # Build lightweight event representations (avoid passing ORM objects)
    event_dicts = []
    for ev in events:
        event_dicts.append({
            "type": ev.event_type,
            "product_id": str(ev.product_id) if ev.product_id else None,
            "search_query": ev.search_query,
            "metadata": ev.__dict__.get("metadata", {}),
            "at": ev.created_at.isoformat() if ev.created_at else None,
        })

    # Enrich product_view events with product titles
    product_ids = {
        uuid.UUID(e["product_id"])
        for e in event_dicts
        if e["product_id"]
    }
    product_titles: dict[str, str] = {}
    if product_ids:
        prod_result = await db.execute(
            select(Product.id, Product.title, Product.category).where(
                Product.id.in_(product_ids)
            )
        )
        for row in prod_result.all():
            product_titles[str(row[0])] = f"{row[1]} ({row[2]})"

    for ev in event_dicts:
        if ev["product_id"] and ev["product_id"] in product_titles:
            ev["product_title"] = product_titles[ev["product_id"]]

    # Load existing user profile
    user_result = await db.execute(select(User).where(User.id == user_id))
    user_obj = user_result.scalars().first()
    state["interest_profile"] = user_obj.interest_profile if user_obj and user_obj.interest_profile else {}

    state["recent_events"] = event_dicts
    state["total_event_count"] = len(event_dicts)
    logger.info("Loaded %d events for user %s", len(event_dicts), state["user_id"])
    return state


@traceable(name="summarize_interests")
async def summarize_interests(state: AgentState) -> AgentState:
    """
    Mesh API call #1 — summarize user's behavioral events into a structured interest profile.
    Output: interest summary + inferred categories/price/level for retrieval filtering.
    """
    events = state["recent_events"]
    if not events:
        state["interest_summary"] = "New user with no activity yet."
        state["inferred_categories"] = []
        state["inferred_max_price"] = None
        state["inferred_level"] = None
        state["retrieval_query"] = "popular AI machine learning data science courses"
        return state

    # Format events for the prompt
    event_lines = []
    now = datetime.now(timezone.utc)
    for ev in events[:50]:  # Cap at 50 for context efficiency
        parts = [f"[{ev['type']}]"]
        
        # Structural decay: explicitly tell the LLM how old this event is
        if ev.get("at"):
            try:
                ev_time = datetime.fromisoformat(ev["at"].replace('Z', '+00:00'))
                days_ago = (now - ev_time).days
                parts.append(f"({days_ago} days ago)")
            except ValueError:
                pass
                
        if ev.get("product_title"):
            parts.append(f"viewed: {ev['product_title']}")
        if ev.get("search_query"):
            parts.append(f"searched: '{ev['search_query']}'")
        if ev.get("metadata", {}).get("time_spent_seconds"):
            parts.append(f"spent {ev['metadata']['time_spent_seconds']}s")
        event_lines.append(" | ".join(parts))

    events_text = "\n".join(event_lines)
    existing_profile_text = json.dumps(state.get("interest_profile", {}))

    prompt = f"""You are an expert at understanding learning interests from browsing behavior.

Analyze this user's recent activity on an online learning platform and merge it with their existing profile to create an updated, evolving interest profile.
Crucially, apply time-decay: strongly emphasize the new user activity, and allow older or shifting interests from the existing profile to fade.

Existing Profile:
{existing_profile_text}

New User activity (last 7 days, most recent first):
{events_text}

Respond with ONLY valid JSON in this exact format:
{{
  "interest_summary": "2-3 sentence description of what this user is interested in and why",
  "retrieval_query": "a detailed natural language query to find the most relevant courses for this user",
  "inferred_categories": ["category1", "category2"],
  "inferred_max_price": null_or_number,
  "inferred_level": null_or_"Beginner"_or_"Intermediate"_or_"Advanced",
  "key_topics": ["topic1", "topic2", "topic3"]
}}

Categories available: Machine Learning, Deep Learning, NLP, Data Science, Agentic AI, LLM Engineering, MLOps, Computer Vision, Data Engineering, Statistics, Reinforcement Learning, Generative AI, Backend Engineering"""

    response = await _mesh.chat.completions.create(
        model=settings.mesh_llm_model,
        messages=[{"role": "user", "content": prompt}],
        temperature=0.3,
        max_tokens=500,
    )

    try:
        content = response.choices[0].message.content
        if "```json" in content:
            content = content.split("```json")[1].split("```")[0].strip()
        elif "```" in content:
            content = content.split("```")[1].strip()
            
        data = json.loads(content)
        state["interest_summary"] = data.get("interest_summary", "")
        state["retrieval_query"] = data.get("retrieval_query", "")
        state["inferred_categories"] = data.get("inferred_categories", [])
        state["inferred_max_price"] = data.get("inferred_max_price")
        state["inferred_level"] = data.get("inferred_level")
    except Exception as exc:
        logger.warning("Failed to parse interest summary JSON: %s", exc)
        state["interest_summary"] = "User interested in AI and data science."
        state["retrieval_query"] = "AI machine learning data science courses"
        state["inferred_categories"] = []
        state["inferred_max_price"] = None
        state["inferred_level"] = None

    logger.info("Interest summary for user %s: %s", state["user_id"], state["interest_summary"][:100])
    return state


@traceable(name="retrieve_products")
async def retrieve_products(state: AgentState) -> AgentState:
    """
    Qdrant semantic search with metadata filtering (retrieval polish bonus).
    If no results match the filters, falls back to a broad search.
    """
    qdrant = await get_qdrant_service()
    query = state["retrieval_query"]

    # Apply metadata filters from interest profile
    category_filter = (
        state["inferred_categories"][0]
        if state["inferred_categories"] else None
    )
    max_price = state["inferred_max_price"]
    level_filter = state["inferred_level"]

    results = await qdrant.semantic_search(
        query_text=query,
        top_k=15,
        category_filter=category_filter,
        max_price=max_price,
        level_filter=level_filter,
    )

    if not results:
        # Retry without filters
        results = await qdrant.semantic_search(query_text=query, top_k=15)

    # Apply re-ranking (bonus)
    if results:
        results = await qdrant.rerank(query=query, results=results, top_n=8)

    state["retrieved_products"] = results
    logger.info(
        "Retrieved %d products for user %s",
        len(results), state["user_id"]
    )
    return state


@traceable(name="generate_narrative")
async def generate_narrative(state: AgentState) -> AgentState:
    """
    Mesh API call #2 (GPT-4o via Mesh API) — generate a personalized,
    persuasive recommendation narrative grounded in the actual catalog.

    The narrative is tailored to THIS user's specific interests as inferred
    from their behavior — not a generic popular-products list.
    """
    products = state["retrieved_products"]
    if not products:
        state["narrative"] = "We're still learning your preferences. Browse some courses to get personalized recommendations!"
        state["recommended_product_ids"] = []
        return state

    # Build detailed product context
    product_context = []
    for i, p in enumerate(products[:5]):
        pl = p["payload"]
        product_context.append(
            f"{i+1}. **{pl['title']}** (ID: {pl['product_id']})\n"
            f"   Category: {pl['category']} | Level: {pl['level']} | "
            f"Price: ${pl['price']:.2f} | Rating: {pl['rating']}/5\n"
            f"   {pl.get('description', '')[:150]}..."
        )

    products_text = "\n".join(product_context)

    # Get user's recent searches and viewed titles for personalization
    searches = [
        ev["search_query"] for ev in state["recent_events"]
        if ev.get("search_query")
    ][:5]
    viewed = [
        ev.get("product_title", "")
        for ev in state["recent_events"]
        if ev.get("product_title")
    ][:5]

    system_prompt = """You are SmartReco's personal AI learning advisor. Your job is to write 
personalized, persuasive course recommendations that feel like they come from a knowledgeable mentor 
who knows the user's learning journey. Be warm, specific, and compelling. Always ground your 
recommendations in the actual courses provided — never invent courses."""

    user_prompt = f"""Write a personalized course recommendation for this learner.

Their learning profile:
{state['interest_summary']}

Recent searches: {', '.join(searches) if searches else 'None'}
Recently viewed: {', '.join([v for v in viewed if v]) if viewed else 'None'}

Available courses to recommend (choose the best 3-5):
{products_text}

Write:
1. A compelling 2-3 paragraph opening narrative that:
   - References their specific interests (use their searches/viewed courses naturally)
   - Builds excitement about their learning path
   - Feels personal, not generic

2. Then list your top 3-5 course recommendations with a one-sentence "why this fits you" for each

3. End with a brief motivational closing sentence

Return ONLY valid JSON:
{{
  "narrative": "full narrative text with course recommendations woven in",
  "recommended_product_ids": ["uuid1", "uuid2", "uuid3"]
}}

The recommended_product_ids must be EXACTLY the IDs from the provided courses above."""

    retrieved_ids = {str(p["payload"]["product_id"]) for p in products}
    narrative = ""
    recommended_ids = []
    
    # Max 2 attempts to guarantee grounding
    for attempt in range(2):
        response = await _mesh.chat.completions.create(
            model=settings.mesh_llm_model,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            temperature=0.7,
            max_tokens=1000,
        )

        try:
            content = response.choices[0].message.content
            if "```json" in content:
                content = content.split("```json")[1].split("```")[0].strip()
            elif "```" in content:
                content = content.split("```")[1].strip()
                
            data = json.loads(content)
            narrative = data.get("narrative", "")
            recommended_ids = data.get("recommended_product_ids", [])
            
            invalid_ids = [pid for pid in recommended_ids if pid not in retrieved_ids]
            if invalid_ids:
                logger.warning("LLM hallucinated IDs %s on attempt %d", invalid_ids, attempt + 1)
                if attempt == 0:
                    continue  # Retry
                else:
                    recommended_ids = [pid for pid in recommended_ids if pid in retrieved_ids]
            break
        except Exception as exc:
            logger.error("Narrative generation parse error: %s", exc)
            narrative = FALLBACK_MESSAGE
            recommended_ids = [p["payload"]["product_id"] for p in products[:3]]
            break

    if not recommended_ids:
        narrative = FALLBACK_MESSAGE
        recommended_ids = [p["payload"]["product_id"] for p in products[:3]]
        state["trigger_reason"] = state.get("trigger_reason", "") + "|grounding_fallback"

    state["narrative"] = narrative
    state["recommended_product_ids"] = recommended_ids
    state["llm_calls_made"] = attempt + 1

    logger.info(
        "Generated narrative for user %s (%d chars, %d products) after %d calls",
        state["user_id"], len(state["narrative"]), len(state["recommended_product_ids"]), attempt + 1
    )
    return state


@traceable(name="persist_recommendation")
async def persist_recommendation(state: AgentState, db: AsyncSession) -> AgentState:
    """
    Store the generated recommendation in PostgreSQL.
    Builds a product snapshot (denormalized) to avoid join on every render.
    """
    if not state["narrative"]:
        state["recommendation_id"] = None
        return state

    # Fetch product details for snapshot
    product_ids_to_fetch = []
    for pid_str in state["recommended_product_ids"]:
        try:
            product_ids_to_fetch.append(uuid.UUID(pid_str))
        except ValueError:
            pass

    products_snapshot = []
    if product_ids_to_fetch:
        result = await db.execute(
            select(Product).where(
                Product.id.in_(product_ids_to_fetch),
                Product.is_deleted == False,
            )
        )
        db_products = {str(p.id): p for p in result.scalars().all()}

        for pid_str in state["recommended_product_ids"]:
            p = db_products.get(pid_str)
            if p:
                products_snapshot.append({
                    "id": str(p.id),
                    "title": p.title,
                    "category": p.category,
                    "price": p.price,
                    "level": p.level,
                    "rating": p.rating,
                    "instructor": p.instructor,
                    "duration_hours": p.duration_hours,
                    "image_url": p.image_url,
                    "tags": p.tags,
                    "description": p.description[:200],
                })

    # Also include retrieved-but-not-in-DB products from Qdrant payload
    if not products_snapshot:
        for p in state["retrieved_products"][:5]:
            pl = p["payload"]
            products_snapshot.append({
                "id": pl.get("product_id", ""),
                "title": pl.get("title", ""),
                "category": pl.get("category", ""),
                "price": pl.get("price", 0),
                "level": pl.get("level", ""),
                "rating": pl.get("rating", 0),
                "instructor": pl.get("instructor", ""),
                "duration_hours": pl.get("duration_hours", 0),
                "image_url": pl.get("image_url", ""),
                "tags": pl.get("tags", []),
                "description": pl.get("description", ""),
            })

    user_id_obj = uuid.UUID(state["user_id"])
    rec = Recommendation(
        user_id=user_id_obj,
        narrative=state["narrative"],
        product_ids=state["recommended_product_ids"],
        products_snapshot=products_snapshot,
        trigger_reason=state.get("trigger_reason", "unknown"),
        event_count_at_generation=state.get("total_event_count", 0),
        llm_calls_made=state.get("llm_calls_made", 1) + 1,  # summarize + generate
    )
    db.add(rec)
    
    # Save the evolving interest profile to the user
    user_result = await db.execute(select(User).where(User.id == user_id_obj))
    user_obj = user_result.scalars().first()
    if user_obj:
        user_obj.interest_profile = {
            "interest_summary": state.get("interest_summary", ""),
            "inferred_categories": state.get("inferred_categories", []),
            "inferred_max_price": state.get("inferred_max_price"),
            "inferred_level": state.get("inferred_level"),
            "last_updated": datetime.now(timezone.utc).isoformat()
        }

    await db.commit()
    await db.refresh(rec)

    state["recommendation_id"] = str(rec.id)
    logger.info("Persisted recommendation %s for user %s", rec.id, state["user_id"])
    return state


# ─── Graph construction ─────────────────────────────────────────────────────

def build_graph():
    """Build and compile the LangGraph StateGraph."""
    from langgraph.graph import StateGraph, END

    graph = StateGraph(AgentState)

    # Add nodes (each is an async function; db is injected at runtime)
    graph.add_node("load_recent_activity", _node_wrapper_load)
    graph.add_node("summarize_interests", summarize_interests)
    graph.add_node("retrieve_products", retrieve_products)
    graph.add_node("generate_narrative", generate_narrative)
    graph.add_node("persist_recommendation", _node_wrapper_persist)

    # Add edges
    graph.set_entry_point("load_recent_activity")
    graph.add_edge("load_recent_activity", "summarize_interests")
    graph.add_edge("summarize_interests", "retrieve_products")
    graph.add_edge("retrieve_products", "generate_narrative")
    graph.add_edge("generate_narrative", "persist_recommendation")
    graph.add_edge("persist_recommendation", END)

    return graph.compile()


# DB-injecting wrappers for nodes that need database access
_current_db: Optional[AsyncSession] = None


async def _node_wrapper_load(state: AgentState) -> AgentState:
    global _current_db
    return await load_recent_activity(state, _current_db)


async def _node_wrapper_persist(state: AgentState) -> AgentState:
    global _current_db
    return await persist_recommendation(state, _current_db)


# ─── Public entry point ─────────────────────────────────────────────────────

@traceable(name="recommendation_agent_run", run_type="chain")
async def run_recommendation_agent(
    user_id: uuid.UUID,
    trigger_reason: str = "manual",
) -> Optional[str]:
    """
    Run the full recommendation pipeline for a user.
    Returns the recommendation_id if successful, None otherwise.

    This is the single entry point used by:
    - Event batch background task (automatic triggers)
    - Recommendations page (stale check)
    - APScheduler daily digest job
    """
    global _current_db

    initial_state: AgentState = {
        "user_id": str(user_id),
        "trigger_reason": trigger_reason,
        "recent_events": [],
        "total_event_count": 0,
        "interest_profile": {},
        "interest_summary": "",
        "inferred_categories": [],
        "inferred_max_price": None,
        "inferred_level": None,
        "retrieval_query": "",
        "retrieved_products": [],
        "narrative": "",
        "recommended_product_ids": [],
        "recommendation_id": None,
        "llm_calls_made": 0,
        "error": None,
    }

    try:
        graph = build_graph()
        async with AsyncSessionLocal() as db:
            _current_db = db
            final_state = await graph.ainvoke(initial_state)
            return final_state.get("recommendation_id")
    except Exception as exc:
        logger.error("Agent pipeline failed for user %s: %s", user_id, exc, exc_info=True)
        return None
    finally:
        _current_db = None
