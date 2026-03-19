"""AWS CloudWatch connector — fetches logs and metrics from CloudWatch."""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

import boto3
from botocore.exceptions import ClientError, NoCredentialsError

from connectors.base import BaseConnector, ConnectorHealth, LogEntry, MetricPoint
from utils.logging import get_logger

logger = get_logger(__name__)


class CloudWatchConnector(BaseConnector):
    connector_type = "cloudwatch"

    AVAILABLE_METRICS = [
        "CPUUtilization", "MemoryUtilization", "NetworkIn", "NetworkOut",
        "DiskReadOps", "DiskWriteOps", "StatusCheckFailed",
        "4XXError", "5XXError", "Latency", "RequestCount",
        "HealthyHostCount", "UnHealthyHostCount",
    ]

    def __init__(self, config: dict[str, Any]):
        super().__init__(config)
        self._session = boto3.Session(
            aws_access_key_id=config.get("aws_access_key_id"),
            aws_secret_access_key=config.get("aws_secret_access_key"),
            region_name=config.get("region", "us-east-1"),
        )

    def validate_config(self) -> list[str]:
        errors = []
        if not self.config.get("aws_access_key_id"):
            errors.append("aws_access_key_id is required")
        if not self.config.get("aws_secret_access_key"):
            errors.append("aws_secret_access_key is required")
        if not self.config.get("region"):
            errors.append("region is required")
        return errors

    async def test_connection(self) -> ConnectorHealth:
        try:
            client = self._session.client("cloudwatch")
            client.list_metrics(Namespace="AWS/EC2", MaxRecords=1)
            return ConnectorHealth(is_healthy=True, message="Connected to CloudWatch")
        except (ClientError, NoCredentialsError) as e:
            return ConnectorHealth(is_healthy=False, message=f"CloudWatch auth failed: {e}")
        except Exception as e:
            return ConnectorHealth(is_healthy=False, message=f"CloudWatch error: {e}")

    async def fetch_metrics(self, since: datetime, metric_names: list[str] | None = None) -> list[MetricPoint]:
        metrics = metric_names or self.AVAILABLE_METRICS[:5]
        client = self._session.client("cloudwatch")
        results: list[MetricPoint] = []
        now = datetime.now(timezone.utc)

        namespaces = self.config.get("namespaces", ["AWS/EC2", "AWS/ELB", "AWS/RDS"])

        for namespace in namespaces:
            for metric_name in metrics:
                try:
                    response = client.get_metric_statistics(
                        Namespace=namespace,
                        MetricName=metric_name,
                        StartTime=since,
                        EndTime=now,
                        Period=60,
                        Statistics=["Average", "Maximum"],
                    )
                    for dp in response.get("Datapoints", []):
                        results.append(MetricPoint(
                            metric_name=metric_name,
                            value=dp.get("Average", dp.get("Maximum", 0)),
                            timestamp=dp["Timestamp"],
                            service=namespace,
                            labels={"namespace": namespace},
                            unit=dp.get("Unit", ""),
                        ))
                except ClientError as e:
                    logger.warning("cloudwatch_metric_error", metric=metric_name, error=str(e))

        logger.info("cloudwatch_fetch_metrics", count=len(results))
        return results

    async def fetch_logs(self, since: datetime, query: str = "", level: str = "error") -> list[LogEntry]:
        client = self._session.client("logs")
        log_groups = self.config.get("log_groups", [])
        results: list[LogEntry] = []

        # Default query: filter for errors
        if not query:
            query = '?ERROR ?error ?Error ?FATAL ?fatal ?Exception ?exception'

        since_ms = int(since.timestamp() * 1000)

        for group in log_groups:
            try:
                response = client.filter_log_events(
                    logGroupName=group,
                    startTime=since_ms,
                    filterPattern=query,
                    limit=100,
                    interleaved=True,
                )
                for event in response.get("events", []):
                    ts = datetime.fromtimestamp(event["timestamp"] / 1000, tz=timezone.utc)
                    message = event.get("message", "")

                    # Determine level from message content
                    entry_level = "error"
                    msg_upper = message.upper()
                    if "FATAL" in msg_upper:
                        entry_level = "fatal"
                    elif "WARN" in msg_upper:
                        entry_level = "warn"
                    elif "INFO" in msg_upper:
                        entry_level = "info"

                    results.append(LogEntry(
                        message=message,
                        timestamp=ts,
                        level=entry_level,
                        service=group,
                        source="cloudwatch",
                        metadata={"log_stream": event.get("logStreamName", "")},
                    ))
            except ClientError as e:
                logger.warning("cloudwatch_log_error", group=group, error=str(e))

        logger.info("cloudwatch_fetch_logs", count=len(results))
        return results

    def get_available_metrics(self) -> list[str]:
        return self.AVAILABLE_METRICS
