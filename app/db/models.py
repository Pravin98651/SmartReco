"""
app/db/models.py — SQLAlchemy async ORM models.
Tables: users, products, events, recommendations
"""
import uuid
from datetime import datetime
from enum import Enum as PyEnum

from sqlalchemy import (
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class Base(DeclarativeBase):
    pass


class UserRole(str, PyEnum):
    user = "user"
    admin = "admin"


class User(Base):
    __tablename__ = "users"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    email: Mapped[str] = mapped_column(String(255), unique=True, nullable=False, index=True)
    hashed_password: Mapped[str] = mapped_column(String(255), nullable=False)
    full_name: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    role: Mapped[str] = mapped_column(String(20), nullable=False, default=UserRole.user)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    # Evolving behavioral profile
    interest_profile: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)

    events: Mapped[list["Event"]] = relationship("Event", back_populates="user", lazy="select")
    recommendations: Mapped[list["Recommendation"]] = relationship(
        "Recommendation", back_populates="user", lazy="select"
    )


class Product(Base):
    __tablename__ = "products"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    title: Mapped[str] = mapped_column(String(500), nullable=False, index=True)
    description: Mapped[str] = mapped_column(Text, nullable=False, default="")
    category: Mapped[str] = mapped_column(String(100), nullable=False, default="", index=True)
    price: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    instructor: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    level: Mapped[str] = mapped_column(String(50), nullable=False, default="Beginner")
    duration_hours: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    tags: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)
    image_url: Mapped[str] = mapped_column(String(1000), nullable=False, default="")
    rating: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    enrollment_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    is_deleted: Mapped[bool] = mapped_column(Boolean, default=False, index=True)
    # Dual-write sync flag — True means Qdrant is out of sync and needs retry
    sync_pending: Mapped[bool] = mapped_column(Boolean, default=False, index=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    events: Mapped[list["Event"]] = relationship("Event", back_populates="product", lazy="select")


class EventType(str, PyEnum):
    page_view = "page_view"
    product_view = "product_view"
    search = "search"
    click = "click"
    time_on_page = "time_on_page"
    add_to_cart = "add_to_cart"
    recommendation_view = "recommendation_view"
    recommendation_click = "recommendation_click"


class Event(Base):
    __tablename__ = "events"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    event_type: Mapped[str] = mapped_column(String(50), nullable=False, index=True)
    product_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("products.id", ondelete="SET NULL"), nullable=True, index=True
    )
    search_query: Mapped[str | None] = mapped_column(String(500), nullable=True)
    # Flexible metadata: page URL, time_spent_seconds, referrer, etc.
    event_metadata: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    client_timestamp: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), index=True
    )

    user: Mapped["User"] = relationship("User", back_populates="events")
    product: Mapped["Product | None"] = relationship("Product", back_populates="events")


class Recommendation(Base):
    __tablename__ = "recommendations"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    narrative: Mapped[str] = mapped_column(Text, nullable=False)
    # Ordered list of product UUIDs as strings
    product_ids: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)
    # Snapshot of recommended products for display (avoids join on every render)
    products_snapshot: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)
    trigger_reason: Mapped[str] = mapped_column(String(500), nullable=False, default="")
    event_count_at_generation: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    llm_calls_made: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    # LangSmith run URL for this generation
    langsmith_run_url: Mapped[str | None] = mapped_column(String(1000), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), index=True
    )

    user: Mapped["User"] = relationship("User", back_populates="recommendations")
