"""API request/response schemas (API contract)."""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


# ----- Success response (POST /api/analyze) -----


class FixItem(BaseModel):
    """A single suggested fix with optional command."""

    title: str
    description: str
    command: str | None = None


class AnalysisMetadata(BaseModel):
    """Metadata about the uploaded file."""

    filename: str
    size: int


class AnalysisResponse(BaseModel):
    """Structured analysis result returned by POST /api/analyze."""

    id: str
    severity: Literal["critical", "high", "medium", "low"]
    confidence: float = Field(ge=0.0, le=1.0)
    summary: str
    explanation_advanced: str
    root_cause: str
    fixes: list[FixItem]
    metadata: AnalysisMetadata


# ----- Error response (4xx/5xx) -----

ErrorCode = Literal["VALIDATION_ERROR", "RATE_LIMIT", "ANALYSIS_FAILED", "INTERNAL"]


class ErrorResponse(BaseModel):
    """Stable API error schema."""

    error: bool = True
    code: ErrorCode
    message: str
