"""Datadog connector — fetches logs and metrics from Datadog API."""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

import httpx

from connectors.base import BaseConnector, ConnectorHealth, LogEntry, MetricPoint
from utils.logging import get_logger

logger = get_logger(__name__)


class DatadogConnector(BaseConnector):
    connector_type = "datadog"

    AVAILABLE_METRICS = [
        "system.cpu.user", "system.mem.used", "system.disk.used",
        "system.net.bytes_rcvd", "system.net.bytes_sent",
        "trace.http.request.errors", "trace.http.request.hits",
        "trace.http.request.duration",
        "aws.elb.httpcode_5xx", "aws.elb.httpcode_4xx",
        "docker.cpu.usage", "docker.mem.rss",
    ]

    def __init__(self, config: dict[str, Any]):
        super().__init__(config)
        self._api_key = config.get("api_key", "")
        self._app_key = config.get("app_key", "")
        site = config.get("site", "datadoghq.com")
        self._base_url = f"https://api.{site}"
        self._headers = {
            "DD-API-KEY": self._api_key,
            "DD-APPLICATION-KEY": self._app_key,
            "Content-Type": "application/json",
        }

    def validate_config(self) -> list[str]:
        errors = []
        if not self._api_key:
            errors.append("api_key is required")
        if not self._app_key:
            errors.append("app_key is required")
        return errors

    async def test_connection(self) -> ConnectorHealth:
        try:
            async with httpx.AsyncClient(timeout=10) as client:
                resp = await client.get(f"{self._base_url}/api/v1/validate", headers=self._headers)
                if resp.status_code == 200:
                    return ConnectorHealth(is_healthy=True, message="Connected to Datadog")
                return ConnectorHealth(is_healthy=False, message=f"Datadog auth failed: {resp.status_code}")
        except Exception as e:
            return ConnectorHealth(is_healthy=False, message=f"Datadog error: {e}")

    async def fetch_metrics(self, since: datetime, metric_names: list[str] | None = None) -> list[MetricPoint]:
        metrics = metric_names or self.AVAILABLE_METRICS[:5]
        results: list[MetricPoint] = []
        now = datetime.now(timezone.utc)
        from_ts = int(since.timestamp())
        to_ts = int(now.timestamp())

        async with httpx.AsyncClient(timeout=30) as client:
            for metric_name in metrics:
                try:
                    query = self.config.get("metric_query_template", "{metric}{{*}}").format(metric=metric_name)
                    resp = await client.get(
                        f"{self._base_url}/api/v1/query",
                        params={"from": from_ts, "to": to_ts, "query": query},
                        headers=self._headers,
                    )
                    if resp.status_code != 200:
                        logger.warning("datadog_metric_error", metric=metric_name, status=resp.status_code)
                        continue

                    data = resp.json()
                    for series in data.get("series", []):
                        scope = series.get("scope", "")
                        for point in series.get("pointlist", []):
                            if len(point) >= 2 and point[1] is not None:
                                results.append(MetricPoint(
                                    metric_name=metric_name,
                                    value=float(point[1]),
                                    timestamp=datetime.fromtimestamp(point[0] / 1000, tz=timezone.utc),
                                    service=scope,
                                    labels={"scope": scope},
                                    unit=series.get("unit", [{}])[0].get("name", "") if series.get("unit") else "",
                                ))
                except Exception as e:
                    logger.warning("datadog_metric_error", metric=metric_name, error=str(e))

        logger.info("datadog_fetch_metrics", count=len(results))
        return results

    async def fetch_logs(self, since: datetime, query: str = "", level: str = "error") -> list[LogEntry]:
        results: list[LogEntry] = []
        search_query = query or f"status:{level}"

        body = {
            "filter": {
                "query": search_query,
                "from": since.isoformat(),
                "to": datetime.now(timezone.utc).isoformat(),
            },
            "sort": "timestamp",
            "page": {"limit": 100},
        }

        try:
            async with httpx.AsyncClient(timeout=30) as client:
                resp = await client.post(
                    f"{self._base_url}/api/v2/logs/events/search",
                    json=body,
                    headers=self._headers,
                )
                if resp.status_code != 200:
                    logger.warning("datadog_log_error", status=resp.status_code)
                    return results

                data = resp.json()
                for log in data.get("data", []):
                    attrs = log.get("attributes", {})
                    ts_str = attrs.get("timestamp", "")
                    try:
                        ts = datetime.fromisoformat(ts_str.replace("Z", "+00:00")) if ts_str else datetime.now(timezone.utc)
                    except ValueError:
                        ts = datetime.now(timezone.utc)

                    results.append(LogEntry(
                        message=attrs.get("message", ""),
                        timestamp=ts,
                        level=attrs.get("status", level),
                        service=attrs.get("service", ""),
                        source="datadog",
                        metadata={
                            "host": attrs.get("host", ""),
                            "tags": attrs.get("tags", []),
                        },
                    ))
        except Exception as e:
            logger.warning("datadog_log_error", error=str(e))

        logger.info("datadog_fetch_logs", count=len(results))
        return results

    def get_available_metrics(self) -> list[str]:
        return self.AVAILABLE_METRICS
