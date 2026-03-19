"""Anomaly detection orchestrator — runs all detectors against incoming data."""
from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from connectors.base import LogEntry, MetricPoint
from db.models import AnomalyEvent, MetricBaseline
from detection.detectors import (
    AnomalyResult,
    ErrorRateSpikeDetector,
    NewErrorPatternDetector,
    RateOfChangeDetector,
    ThresholdBreachDetector,
    update_baseline,
)
from utils.logging import get_logger

logger = get_logger(__name__)


class AnomalyDetectionEngine:
    """Orchestrates anomaly detection across all detector types."""

    def __init__(self):
        self.spike_detector = ErrorRateSpikeDetector(z_threshold=3.0)
        self.threshold_detector = ThresholdBreachDetector()
        self.roc_detector = RateOfChangeDetector(change_pct_threshold=50.0)
        self.pattern_detector = NewErrorPatternDetector()

    async def process_metrics(
        self,
        db: AsyncSession,
        org_id: uuid.UUID,
        connector_id: uuid.UUID,
        metrics: list[MetricPoint],
        thresholds: dict[str, dict] | None = None,
    ) -> list[AnomalyEvent]:
        """Process incoming metrics through all detectors.

        Args:
            db: Database session.
            org_id: Organization ID.
            connector_id: Source connector ID.
            metrics: Incoming metric data points.
            thresholds: User-configured thresholds like {"CPUUtilization": {"value": 90, "direction": "above"}}.

        Returns:
            List of AnomalyEvent records created.
        """
        thresholds = thresholds or {}
        events: list[AnomalyEvent] = []

        # Group metrics by (name, service) for aggregation
        grouped: dict[tuple[str, str], list[MetricPoint]] = {}
        for m in metrics:
            key = (m.metric_name, m.service)
            grouped.setdefault(key, []).append(m)

        for (metric_name, service), points in grouped.items():
            if not points:
                continue

            # Calculate current average value
            current_avg = sum(p.value for p in points) / len(points)
            latest_value = points[-1].value if points else 0

            # Get or create baseline
            baseline = await self._get_or_create_baseline(db, connector_id, metric_name, service)

            # 1. Error rate spike detection
            if baseline.sample_count > 10:  # Need enough data for meaningful baseline
                result = self.spike_detector.check(
                    metric_name, current_avg, baseline.baseline_mean, baseline.baseline_stddev, service
                )
                if result.detected:
                    event = await self._create_event(db, org_id, connector_id, result, points)
                    events.append(event)

            # 2. Threshold breach detection
            if metric_name in thresholds:
                t = thresholds[metric_name]
                result = self.threshold_detector.check(
                    metric_name, latest_value, t.get("value", 90), t.get("direction", "above"), service
                )
                if result.detected:
                    event = await self._create_event(db, org_id, connector_id, result, points)
                    events.append(event)

            # 3. Rate of change detection
            if baseline.sample_count > 5:
                result = self.roc_detector.check(metric_name, baseline.baseline_mean, current_avg, service)
                if result.detected:
                    event = await self._create_event(db, org_id, connector_id, result, points)
                    events.append(event)

            # Update baseline with new data
            new_mean, new_std, new_count = update_baseline(
                baseline.baseline_mean, baseline.baseline_stddev, baseline.sample_count, current_avg
            )
            baseline.baseline_mean = new_mean
            baseline.baseline_stddev = new_std
            baseline.sample_count = new_count
            baseline.last_updated_at = datetime.now(timezone.utc)

        await db.flush()
        if events:
            logger.info("anomalies_detected", count=len(events), connector_id=str(connector_id))
        return events

    async def process_logs(
        self,
        db: AsyncSession,
        org_id: uuid.UUID,
        connector_id: uuid.UUID,
        logs: list[LogEntry],
    ) -> list[AnomalyEvent]:
        """Process incoming logs — detect new error patterns."""
        events: list[AnomalyEvent] = []

        # Load known error hashes for this connector
        known_hashes = await self._get_known_error_hashes(db, connector_id)

        new_patterns: dict[str, LogEntry] = {}  # hash -> first occurrence
        for log_entry in logs:
            if log_entry.level not in ("error", "fatal"):
                continue

            result = self.pattern_detector.check(log_entry, known_hashes)
            if result.detected:
                msg_hash = result.raw_data["hash"]
                if msg_hash not in new_patterns:
                    new_patterns[msg_hash] = log_entry
                    known_hashes.add(msg_hash)  # Don't alert twice for same pattern

        # Create events for genuinely new patterns
        for msg_hash, log_entry in new_patterns.items():
            result = AnomalyResult(
                detected=True,
                detector_type="new_error_pattern",
                metric_name="error_pattern",
                service=log_entry.service,
                current_value=1,
                baseline_value=0,
                severity_score=0.7,
                description=f"New error pattern: {log_entry.message[:200]}",
                raw_data={
                    "hash": msg_hash,
                    "message": log_entry.message[:2000],
                    "level": log_entry.level,
                    "timestamp": log_entry.timestamp.isoformat(),
                },
            )
            event = await self._create_event(db, org_id, connector_id, result, [])
            events.append(event)

        if events:
            logger.info("new_error_patterns", count=len(events), connector_id=str(connector_id))
        return events

    async def _get_or_create_baseline(
        self, db: AsyncSession, connector_id: uuid.UUID, metric_name: str, service: str
    ) -> MetricBaseline:
        """Get existing baseline or create a new one."""
        result = await db.execute(
            select(MetricBaseline).where(
                MetricBaseline.connector_id == connector_id,
                MetricBaseline.metric_name == metric_name,
                MetricBaseline.service_name == service,
            )
        )
        baseline = result.scalar_one_or_none()
        if baseline is None:
            baseline = MetricBaseline(
                connector_id=connector_id,
                metric_name=metric_name,
                service_name=service,
                baseline_mean=0.0,
                baseline_stddev=0.0,
                sample_count=0,
            )
            db.add(baseline)
            await db.flush()
        return baseline

    async def _get_known_error_hashes(self, db: AsyncSession, connector_id: uuid.UUID) -> set[str]:
        """Load known error pattern hashes from past anomaly events."""
        result = await db.execute(
            select(AnomalyEvent.raw_data).where(
                AnomalyEvent.connector_id == connector_id,
                AnomalyEvent.detector_type == "new_error_pattern",
            )
        )
        hashes = set()
        for (raw_data,) in result:
            if isinstance(raw_data, dict):
                h = raw_data.get("hash")
                if h:
                    hashes.add(h)
        return hashes

    async def _create_event(
        self,
        db: AsyncSession,
        org_id: uuid.UUID,
        connector_id: uuid.UUID,
        result: AnomalyResult,
        source_metrics: list[MetricPoint],
    ) -> AnomalyEvent:
        """Create an AnomalyEvent record in the database."""
        raw_data = result.raw_data.copy()
        raw_data["source_points"] = [
            {"metric": m.metric_name, "value": m.value, "ts": m.timestamp.isoformat(), "service": m.service}
            for m in source_metrics[:20]  # Cap at 20 points
        ]

        event = AnomalyEvent(
            org_id=org_id,
            connector_id=connector_id,
            detector_type=result.detector_type,
            metric_name=result.metric_name,
            service_name=result.service,
            current_value=result.current_value,
            baseline_value=result.baseline_value,
            severity_score=result.severity_score,
            description=result.description,
            raw_data=raw_data,
            status="new",
        )
        db.add(event)
        await db.flush()
        return event
