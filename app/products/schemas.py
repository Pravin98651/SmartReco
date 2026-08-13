"""
app/products/schemas.py — Pydantic schemas for product endpoints.
"""
import uuid
from datetime import datetime
from typing import Optional

from pydantic import BaseModel, Field


class ProductCreate(BaseModel):
    title: str = Field(min_length=3, max_length=500)
    description: str = Field(default="", max_length=5000)
    category: str = Field(default="", max_length=100)
    price: float = Field(default=0.0, ge=0)
    instructor: str = Field(default="", max_length=255)
    level: str = Field(default="Beginner", max_length=50)
    duration_hours: float = Field(default=0.0, ge=0)
    tags: list[str] = Field(default_factory=list)
    image_url: str = Field(default="", max_length=1000)
    rating: float = Field(default=0.0, ge=0, le=5)
    enrollment_count: int = Field(default=0, ge=0)


class ProductUpdate(BaseModel):
    title: Optional[str] = Field(default=None, min_length=3, max_length=500)
    description: Optional[str] = Field(default=None, max_length=5000)
    category: Optional[str] = Field(default=None, max_length=100)
    price: Optional[float] = Field(default=None, ge=0)
    instructor: Optional[str] = Field(default=None, max_length=255)
    level: Optional[str] = Field(default=None, max_length=50)
    duration_hours: Optional[float] = Field(default=None, ge=0)
    tags: Optional[list[str]] = None
    image_url: Optional[str] = Field(default=None, max_length=1000)
    rating: Optional[float] = Field(default=None, ge=0, le=5)
    enrollment_count: Optional[int] = Field(default=None, ge=0)


class ProductOut(BaseModel):
    id: uuid.UUID
    title: str
    description: str
    category: str
    price: float
    instructor: str
    level: str
    duration_hours: float
    tags: list[str]
    image_url: str
    rating: float
    enrollment_count: int
    sync_pending: bool
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}
