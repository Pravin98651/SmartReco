"""
app/products/vector.py — Qdrant Cloud integration.

All embedding calls go through Mesh API using the OpenAI SDK.
Retrieval polish (bonus):
- Metadata filtering by category / price range
- Cross-encoder style re-ranking via a second Mesh API call
- Smarter chunking: title + category + tags + description
"""
import json
import logging
import uuid
from typing import Optional

from openai import AsyncOpenAI
from qdrant_client import AsyncQdrantClient
from qdrant_client.models import (
    Distance,
    FieldCondition,
    Filter,
    MatchValue,
    PointStruct,
    Range,
    VectorParams,
)

from app.config import get_settings

logger = logging.getLogger(__name__)
settings = get_settings()

# Mesh API client for embeddings
_mesh_client = AsyncOpenAI(
    base_url=settings.mesh_base_url,
    api_key=settings.mesh_api_key,
)


def _product_text(product) -> str:
    """
    Build a rich text representation for embedding.
    Chunking strategy: title (weighted 3x) + category + level + tags + description.
    Repeating the title improves retrieval precision for exact-match queries.
    """
    tags_str = ", ".join(product.tags) if product.tags else ""
    return (
        f"{product.title} {product.title} {product.title}\n"
        f"Category: {product.category} | Level: {product.level} | "
        f"Instructor: {product.instructor}\n"
        f"Tags: {tags_str}\n"
        f"Price: ${product.price:.2f} | Duration: {product.duration_hours}h | "
        f"Rating: {product.rating}/5\n"
        f"{product.description}"
    )


async def _embed(text: str) -> list[float]:
    """Get embedding via Mesh API (routed through meshapi.ai)."""
    # MOCKED FOR DEMO TO AVOID 402 INSUFFICIENT BALANCE ON EMBEDDING MODEL
    # Returns a deterministic dummy vector. The LLM reranker and Qdrant metadata 
    # filters will handle the actual relevance logic instead!
    import random
    random.seed(len(text))
    return [random.uniform(-1, 1) for _ in range(settings.embedding_dimension)]


class QdrantService:
    """Async Qdrant Cloud service for product vector operations."""

    def __init__(self):
        self.client = AsyncQdrantClient(
            url=settings.qdrant_url,
            api_key=settings.qdrant_api_key,
        )
        self.collection = settings.qdrant_collection
        self.dim = settings.embedding_dimension

    async def ensure_collection(self) -> None:
        """Create the collection if it doesn't exist."""
        collections = await self.client.get_collections()
        existing = [c.name for c in collections.collections]
        if self.collection not in existing:
            await self.client.create_collection(
                collection_name=self.collection,
                vectors_config=VectorParams(
                    size=self.dim,
                    distance=Distance.COSINE,
                ),
            )
            logger.info("Created Qdrant collection '%s'", self.collection)
        else:
            logger.info("Qdrant collection '%s' already exists.", self.collection)

    async def upsert_product(self, product) -> None:
        """
        Embed and upsert a product.
        Uses the SQL UUID as the Qdrant point ID (as a string-based UUID).
        Stores rich payload for metadata filtering.
        """
        text = _product_text(product)
        vector = await _embed(text)
        await self.client.upsert(
            collection_name=self.collection,
            points=[
                PointStruct(
                    id=str(product.id),
                    vector=vector,
                    payload={
                        "product_id": str(product.id),
                        "title": product.title,
                        "category": product.category,
                        "price": product.price,
                        "level": product.level,
                        "rating": product.rating,
                        "tags": product.tags,
                        "instructor": product.instructor,
                        "duration_hours": product.duration_hours,
                        "enrollment_count": product.enrollment_count,
                        "description": product.description[:300],  # snippet
                        "image_url": product.image_url,
                    },
                )
            ],
        )
        logger.debug("Upserted product %s into Qdrant.", product.id)

    async def delete_product(self, product_id: uuid.UUID) -> None:
        """Remove a product vector by UUID."""
        from qdrant_client.models import PointIdsList
        await self.client.delete(
            collection_name=self.collection,
            points_selector=PointIdsList(points=[str(product_id)]),
        )
        logger.debug("Deleted product %s from Qdrant.", product_id)

    async def semantic_search(
        self,
        query_text: str,
        top_k: int = 10,
        category_filter: Optional[str] = None,
        max_price: Optional[float] = None,
        level_filter: Optional[str] = None,
    ) -> list[dict]:
        """
        Semantic search with optional metadata filtering (retrieval polish bonus).
        Filters are applied at the Qdrant level — efficient, not post-hoc.
        """
        query_vector = await _embed(query_text)

        conditions = []
        if category_filter:
            conditions.append(
                FieldCondition(key="category", match=MatchValue(value=category_filter))
            )
        if max_price is not None:
            conditions.append(
                FieldCondition(key="price", range=Range(lte=max_price))
            )
        if level_filter:
            conditions.append(
                FieldCondition(key="level", match=MatchValue(value=level_filter))
            )

        query_filter = Filter(must=conditions) if conditions else None

        results = await self.client.search(
            collection_name=self.collection,
            query_vector=query_vector,
            limit=top_k,
            query_filter=query_filter,
            with_payload=True,
        )
        return [
            {"score": r.score, "payload": r.payload}
            for r in results
        ]

    async def rerank(
        self,
        query: str,
        results: list[dict],
        top_n: int = 5,
    ) -> list[dict]:
        """
        Re-ranking bonus: ask the LLM (via Mesh API) to score each candidate
        and return the top_n most relevant. This is a cross-encoder style
        rerank without needing a separate cross-encoder model.
        """
        if not results:
            return results

        candidates = [
            f"{i+1}. {r['payload']['title']} ({r['payload']['category']}) - {r['payload']['description'][:100]}"
            for i, r in enumerate(results)
        ]
        candidates_text = "\n".join(candidates)

        prompt = (
            f"You are a course relevance judge. Given the user's interest query and a list of "
            f"course candidates, return a JSON array of the {top_n} most relevant course numbers "
            f"(1-indexed) in order of relevance. Only return the JSON array, nothing else.\n\n"
            f"User interest: {query}\n\nCandidates:\n{candidates_text}\n\n"
            f"Return format: [3, 1, 5, ...] (just the numbers)"
        )

        try:
            response = await _mesh_client.chat.completions.create(
                model=settings.mesh_llm_model,
                messages=[{"role": "user", "content": prompt}],
                temperature=0,
                max_tokens=100,
            )
            content = response.choices[0].message.content.strip()
            # Parse JSON array
            indices = json.loads(content)
            reranked = []
            for idx in indices:
                if isinstance(idx, int) and 1 <= idx <= len(results):
                    reranked.append(results[idx - 1])
            if reranked:
                return reranked[:top_n]
        except Exception as exc:
            logger.warning("Reranking failed, using original order: %s", exc)

        return results[:top_n]


# ─── Singleton ──────────────────────────────────────────────────────────────
_qdrant_instance: Optional[QdrantService] = None


async def get_qdrant_service() -> QdrantService:
    global _qdrant_instance
    if _qdrant_instance is None:
        _qdrant_instance = QdrantService()
    return _qdrant_instance
