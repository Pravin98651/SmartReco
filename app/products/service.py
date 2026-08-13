"""
app/products/service.py — ProductService with dual-write consistency.

Dual-write strategy:
1. Write to PostgreSQL first (source of truth).
2. Write to Qdrant Cloud (derived store).
3. If Qdrant write fails: set sync_pending=True on the SQL row.
4. A periodic background job retries all sync_pending rows.
   (scheduled in app/scheduler/jobs.py)

This ensures no data loss and eventual consistency.
"""
import logging
import uuid
from typing import Optional

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Product
from app.products.schemas import ProductCreate, ProductUpdate
from app.products.vector import get_qdrant_service

logger = logging.getLogger(__name__)


class ProductService:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def create(self, data: ProductCreate) -> Product:
        """Create product in SQL, then upsert to Qdrant."""
        product = Product(
            title=data.title,
            description=data.description,
            category=data.category,
            price=data.price,
            instructor=data.instructor,
            level=data.level,
            duration_hours=data.duration_hours,
            tags=data.tags,
            image_url=data.image_url,
            rating=data.rating,
            enrollment_count=data.enrollment_count,
        )
        self.db.add(product)
        await self.db.commit()
        await self.db.refresh(product)

        await self._sync_to_qdrant(product)
        return product

    async def update(self, product_id: uuid.UUID, data: ProductUpdate) -> Optional[Product]:
        """Update product in SQL, then re-upsert to Qdrant."""
        result = await self.db.execute(
            select(Product).where(Product.id == product_id, Product.is_deleted == False)
        )
        product = result.scalars().first()
        if not product:
            return None

        update_data = data.model_dump(exclude_unset=True)
        for field, value in update_data.items():
            setattr(product, field, value)

        await self.db.commit()
        await self.db.refresh(product)

        await self._sync_to_qdrant(product)
        return product

    async def delete(self, product_id: uuid.UUID) -> bool:
        """Soft-delete in SQL, then remove from Qdrant."""
        result = await self.db.execute(
            select(Product).where(Product.id == product_id, Product.is_deleted == False)
        )
        product = result.scalars().first()
        if not product:
            return False

        product.is_deleted = True
        await self.db.commit()

        # Remove from Qdrant
        try:
            qdrant = await get_qdrant_service()
            await qdrant.delete_product(product_id)
        except Exception as exc:
            logger.error(
                "Qdrant delete failed for product %s: %s (product is soft-deleted in SQL)",
                product_id, exc
            )

        return True

    async def _sync_to_qdrant(self, product: Product) -> None:
        """Attempt to upsert product to Qdrant. Sets sync_pending on failure."""
        try:
            qdrant = await get_qdrant_service()
            await qdrant.upsert_product(product)
            if product.sync_pending:
                product.sync_pending = False
                await self.db.commit()
        except Exception as exc:
            logger.error(
                "Qdrant sync failed for product %s: %s — marking sync_pending=True",
                product.id, exc
            )
            product.sync_pending = True
            await self.db.commit()
