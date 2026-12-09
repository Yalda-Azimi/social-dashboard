"""Shared API schemas."""
from __future__ import annotations

import uuid
from datetime import datetime
from typing import Generic, TypeVar

from pydantic import BaseModel, ConfigDict, Field

T = TypeVar("T")


class APIModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class Message(APIModel):
    message: str


class Page(APIModel, Generic[T]):
    items: list[T]
    total: int
    page: int = 1
    page_size: int = 20


class UserBrief(APIModel):
    id: uuid.UUID
    full_name: str
    email: str | None = None
    role: str | None = None
    phone: str | None = None


class ErrorDetail(APIModel):
    code: str
    message: str
    details: object | None = None


class ErrorResponse(APIModel):
    error: ErrorDetail


class HealthResponse(APIModel):
    status: str
    database: str
    environment: str
    version: str = "0.1.0"


class PaginationParams(APIModel):
    page: int = Field(default=1, ge=1)
    page_size: int = Field(default=20, ge=1, le=100)


class DateRange(APIModel):
    start: str | None = None
    end: str | None = None


class TimestampedModel(APIModel):
    created_at: datetime
    updated_at: datetime | None = None
