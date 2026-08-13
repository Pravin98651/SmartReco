"""
app/events/schemas.py — Pydantic schemas for behavioral event tracking.
"""
from datetime import datetime
from typing import Any, Optional
import uuid

from pydantic import BaseModel, Field


class EventIn(BaseModel):
    """A single behavioral event from the frontend tracker."""
    event_type: str = Field(description="e.g. page_view, product_view, search, click, time_on_page")
    product_id: Optional[uuid.UUID] = None
    search_query: Optional[str] = Field(default=None, max_length=500)
    event_metadata: dict[str, Any] = Field(default_factory=dict)
    client_timestamp: Optional[datetime] = None


class EventBatch(BaseModel):
    """Batch of up to 50 events flushed from the frontend buffer."""
    events: list[EventIn] = Field(max_length=50)


class EventOut(BaseModel):
    id: uuid.UUID
    event_type: str
    product_id: Optional[uuid.UUID]
    search_query: Optional[str]
    event_metadata: dict[str, Any]
    created_at: datetime

    model_config = {"from_attributes": True}
