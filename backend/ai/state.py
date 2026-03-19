"""LangGraph state schema: carries outputs of each pipeline step."""
from __future__ import annotations

from typing import TypedDict


class AnalysisState(TypedDict, total=False):
    """State passed through the 6-step pipeline."""

    raw_log: str
    cleaned_log: str
    classification: dict  # severity, error_types
    patterns: dict  # stack_traces, error_codes, timestamps, services
    root_cause: dict  # description, evidence
    fixes: list[dict]  # [{title, description, command}]
    formatted: dict  # final AnalysisResponse-shaped dict
    error: str  # set if a step fails
