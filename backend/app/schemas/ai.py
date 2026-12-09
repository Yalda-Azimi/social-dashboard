"""Optional AI-assistance schemas."""
from __future__ import annotations

import uuid
from datetime import date, datetime

from pydantic import Field

from app.schemas.common import APIModel


class WeeklySummaryRequest(APIModel):
    week_start: date | None = None
    include_suggestions: bool = True


class AISummaryOut(APIModel):
    source_type: str
    source_id: uuid.UUID
    provider: str
    is_ai_generated: bool
    disclaimer: str
    summary: str
    highlights: list[str] = []
    suggestions: list[str] = []
    generated_at: datetime
    context: dict = Field(default_factory=dict)


class AIAvailabilityOut(APIModel):
    enabled: bool
    provider: str
    configured: bool
    message: str
