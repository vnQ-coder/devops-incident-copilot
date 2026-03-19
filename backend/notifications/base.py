"""Abstract base notifier and shared types."""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any


@dataclass
class IncidentAlert:
    """Structured alert data sent through notification channels."""
    incident_id: str
    severity: str  # critical, high, medium, low
    title: str
    root_cause: str
    confidence: float
    service: str
    source: str  # connector name
    fixes: list[dict[str, str]]  # [{title, description, command}]
    similar_incidents: list[dict[str, Any]]  # past incidents from RAG
    detected_at: str
    detector_type: str
    metric_value: float | None = None
    baseline_value: float | None = None
    dashboard_url: str = ""


class BaseNotifier(ABC):
    """Abstract base for notification channels."""

    channel_type: str = "base"

    def __init__(self, config: dict[str, Any]):
        self.config = config

    @abstractmethod
    async def send(self, alert: IncidentAlert) -> bool:
        """Send an alert. Returns True on success."""
        ...

    @abstractmethod
    async def test(self) -> bool:
        """Test the notification channel. Returns True if working."""
        ...
