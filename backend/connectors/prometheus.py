"""Prometheus connector — fetches metrics and alerts from Prometheus HTTP API."""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

import httpx

from connectors.base import BaseConnector, ConnectorHealth, LogEntry, MetricPoint
from utils.logging import get_logger

logger = get_logger(__name__)


class PrometheusConnector(BaseConnector):
    connector_type = "prometheus"

    AVAILABLE_METRICS = [
        "up", "process_cpu_seconds_total",
        "node_cpu_seconds_total", "node_memory_MemAvailable_bytes",
        "node_filesystem_avail_bytes", "node_network_receive_bytes_total",
        "http_requests_total", "http_request_duration_seconds",
        "http_requests_errors_total",
        "container_cpu_usage_seconds_total", "container_memory_usage_bytes",
    ]

    def __init__(self, config: dict[str, Any]):
        super().__init__(config)
        self._url = config.get("url", "http://localhost:9090").rstrip("/")
        self._auth = None
        if config.get("username") and config.get("password"):
            self._auth = (config["username"], config["password"])
        self._headers = {}
        if config.get("bearer_token"):
            self._headers["Authorization"] = f"Bearer {config['bearer_token']}"

    def validate_config(self) -> list[str]:
        errors = []
        if not self.config.get("url"):
            errors.append("url is required (e.g., http://prometheus:9090)")
        return errors

    async def test_connection(self) -> ConnectorHealth:
        try:
            async with httpx.AsyncClient(timeout=10) as client:
                resp = await client.get(
                    f"{self._url}/api/v1/status/buildinfo",
                    headers=self._headers,
                    auth=self._auth,
                )
                if resp.status_code == 200:
                    data = resp.json()
                    version = data.get("data", {}).get("version", "unknown")
                    return ConnectorHealth(is_healthy=True, message=f"Prometheus v{version}")
                return ConnectorHealth(is_healthy=False, message=f"Prometheus returned {resp.status_code}")
        except Exception as e:
            return ConnectorHealth(is_healthy=False, message=f"Prometheus error: {e}")

    async def fetch_metrics(self, since: datetime, metric_names: list[str] | None = None) -> list[MetricPoint]:
        metrics = metric_names or self.AVAILABLE_METRICS[:5]
        results: list[MetricPoint] = []
        now = datetime.now(timezone.utc)
        step = self.config.get("step", "60s")

        # Also fetch custom queries if configured
        custom_queries = self.config.get("custom_queries", [])
        all_queries = [(m, m) for m in metrics] + [(q.get("name", q.get("query", "")), q["query"]) for q in custom_queries if q.get("query")]

        async with httpx.AsyncClient(timeout=30) as client:
            for name, query in all_queries:
                try:
                    resp = await client.get(
                        f"{self._url}/api/v1/query_range",
                        params={
                            "query": query,
                            "start": since.timestamp(),
                            "end": now.timestamp(),
                            "step": step,
                        },
                        headers=self._headers,
                        auth=self._auth,
                    )
                    if resp.status_code != 200:
                        logger.warning("prometheus_query_error", query=name, status=resp.status_code)
                        continue

                    data = resp.json()
                    if data.get("status") != "success":
                        continue

                    for series in data.get("data", {}).get("result", []):
                        labels = series.get("metric", {})
                        service = labels.get("job", labels.get("instance", labels.get("service", "")))
                        for ts_val, val in series.get("values", []):
                            try:
                                results.append(MetricPoint(
                                    metric_name=name,
                                    value=float(val),
                                    timestamp=datetime.fromtimestamp(float(ts_val), tz=timezone.utc),
                                    service=service,
                                    labels=labels,
                                ))
                            except (ValueError, TypeError):
                                pass
                except Exception as e:
                    logger.warning("prometheus_query_error", query=name, error=str(e))

        logger.info("prometheus_fetch_metrics", count=len(results))
        return results

    async def fetch_logs(self, since: datetime, query: str = "", level: str = "error") -> list[LogEntry]:
        """Prometheus doesn't store logs natively. Check for active alerts instead."""
        results: list[LogEntry] = []

        try:
            async with httpx.AsyncClient(timeout=10) as client:
                resp = await client.get(
                    f"{self._url}/api/v1/alerts",
                    headers=self._headers,
                    auth=self._auth,
                )
                if resp.status_code != 200:
                    return results

                data = resp.json()
                for alert in data.get("data", {}).get("alerts", []):
                    if alert.get("state") != "firing":
                        continue

                    ts_str = alert.get("activeAt", "")
                    try:
                        ts = datetime.fromisoformat(ts_str.replace("Z", "+00:00"))
                    except (ValueError, AttributeError):
                        ts = datetime.now(timezone.utc)

                    if ts < since:
                        continue

                    labels = alert.get("labels", {})
                    results.append(LogEntry(
                        message=f"ALERT {labels.get('alertname', 'unknown')}: {alert.get('annotations', {}).get('summary', '')}",
                        timestamp=ts,
                        level="error",
                        service=labels.get("job", labels.get("instance", "")),
                        source="prometheus",
                        metadata={"labels": labels, "annotations": alert.get("annotations", {})},
                    ))
        except Exception as e:
            logger.warning("prometheus_alerts_error", error=str(e))

        logger.info("prometheus_fetch_alerts", count=len(results))
        return results

    def get_available_metrics(self) -> list[str]:
        return self.AVAILABLE_METRICS
