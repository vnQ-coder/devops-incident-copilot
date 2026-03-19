"""Abstract base connector and shared data types for monitoring system integrations."""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any


@dataclass
class MetricPoint:
    """A single metric data point from a monitoring system."""
    metric_name: str
    value: float
    timestamp: datetime
    service: str = ""
    labels: dict[str, str] = field(default_factory=dict)
    unit: str = ""


@dataclass
class LogEntry:
    """A single log entry from a monitoring system."""
    message: str
    timestamp: datetime
    level: str = "info"  # debug, info, warn, error, fatal
    service: str = ""
    source: str = ""
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass
class ConnectorHealth:
    """Health status of a connector."""
    is_healthy: bool
    message: str = ""
    last_successful_poll: datetime | None = None
    error_count: int = 0


class BaseConnector(ABC):
    """Abstract base for all monitoring system connectors.

    Each connector knows how to:
    1. Test its connection (validate credentials)
    2. Fetch metrics (CPU, memory, error rates, latencies)
    3. Fetch logs (error logs, application logs)
    """

    connector_type: str = "base"

    def __init__(self, config: dict[str, Any]):
        """Initialize with connector-specific config (API keys, endpoints, etc)."""
        self.config = config

    @abstractmethod
    async def test_connection(self) -> ConnectorHealth:
        """Validate credentials and connectivity. Called when user adds a connector."""
        ...

    @abstractmethod
    async def fetch_metrics(self, since: datetime, metric_names: list[str] | None = None) -> list[MetricPoint]:
        """Fetch metric data points since the given timestamp.

        Args:
            since: Only fetch data newer than this timestamp.
            metric_names: Optional filter — only these metrics. None = all available.

        Returns:
            List of MetricPoint objects.
        """
        ...

    @abstractmethod
    async def fetch_logs(self, since: datetime, query: str = "", level: str = "error") -> list[LogEntry]:
        """Fetch log entries since the given timestamp.

        Args:
            since: Only fetch logs newer than this timestamp.
            query: Optional search query / filter.
            level: Minimum log level to fetch (default: error).

        Returns:
            List of LogEntry objects.
        """
        ...

    @abstractmethod
    def get_available_metrics(self) -> list[str]:
        """Return list of metric names this connector can fetch."""
        ...

    def validate_config(self) -> list[str]:
        """Validate connector config, return list of error messages (empty = valid)."""
        return []
