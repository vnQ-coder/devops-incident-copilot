"""Celery tasks for connector polling, anomaly detection, and notification dispatch.

This is the core loop:
1. poll_connector_task — fetches data from monitoring system
2. Runs anomaly detection on fetched data
3. If anomaly found → triggers AI analysis
4. After analysis → dispatches notifications
"""
from __future__ import annotations

import asyncio
import uuid
from datetime import datetime, timedelta, timezone

from workers.celery_app import celery_app
from utils.logging import get_logger

logger = get_logger(__name__)


def _run_async(coro):
    """Run async code from sync Celery task."""
    try:
        loop = asyncio.get_event_loop()
        if loop.is_closed():
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)
    except RuntimeError:
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
    return loop.run_until_complete(coro)


async def _poll_and_detect(connector_id: str):
    """Core polling loop: fetch data → detect anomalies → trigger analysis."""
    from sqlalchemy import select
    from db.engine import get_session_factory
    from db.models import ConnectorConfig, AnomalyEvent, Analysis
    from connectors.registry import get_connector
    from detection.engine import AnomalyDetectionEngine

    factory = get_session_factory()
    engine = AnomalyDetectionEngine()

    async with factory() as db:
        # Load connector config
        result = await db.execute(
            select(ConnectorConfig).where(
                ConnectorConfig.id == uuid.UUID(connector_id),
                ConnectorConfig.is_active.is_(True),
            )
        )
        config = result.scalar_one_or_none()
        if config is None:
            logger.warning("connector_not_found", connector_id=connector_id)
            return

        # Calculate time window
        since = config.last_poll_at or (datetime.now(timezone.utc) - timedelta(minutes=5))

        try:
            from utils.crypto import decrypt_config
            decrypted_config = decrypt_config(config.config or {})
            connector = get_connector(config.connector_type, decrypted_config)

            # Fetch metrics
            metric_names = config.enabled_metrics if isinstance(config.enabled_metrics, list) else None
            metrics = await connector.fetch_metrics(since, metric_names)
            logger.info("connector_poll_metrics", connector_id=connector_id, count=len(metrics))

            # Fetch logs
            logs = await connector.fetch_logs(since)
            logger.info("connector_poll_logs", connector_id=connector_id, count=len(logs))

            # Run anomaly detection on metrics
            thresholds = config.thresholds if isinstance(config.thresholds, dict) else {}
            metric_events = await engine.process_metrics(
                db, config.org_id, config.id, metrics, thresholds
            )

            # Run anomaly detection on logs
            log_events = await engine.process_logs(db, config.org_id, config.id, logs)

            all_events = metric_events + log_events

            # Update last_poll_at
            config.last_poll_at = datetime.now(timezone.utc)
            config.last_error = None

            # Correlate events across connectors
            from detection.correlation import correlate_event
            for event in all_events:
                try:
                    await correlate_event(db, config.org_id, event)
                except Exception as ce:
                    logger.warning("correlation_failed", error=str(ce))

            # For each anomaly, trigger AI analysis
            for event in all_events:
                # Build log content from anomaly data
                log_content = _build_analysis_input(event, metrics, logs)

                # Create analysis record
                analysis = Analysis(
                    org_id=config.org_id,
                    source_type="anomaly",
                    anomaly_event_id=event.id,
                    filename=f"anomaly-{event.detector_type}-{event.metric_name}",
                    file_size=len(log_content),
                    status="pending",
                )
                db.add(analysis)
                await db.flush()

                # Link anomaly to analysis
                event.analysis_id = analysis.id
                event.status = "analyzing"

                # Dispatch analysis task
                from workers.tasks import run_analysis_task
                run_analysis_task.delay(str(analysis.id), log_content, analysis.filename, len(log_content))
                logger.info("anomaly_analysis_dispatched", event_id=str(event.id), analysis_id=str(analysis.id))

            await db.commit()
            logger.info(
                "connector_poll_complete",
                connector_id=connector_id,
                anomalies=len(all_events),
            )

        except Exception as e:
            config.last_error = str(e)[:2000]
            await db.commit()
            logger.error("connector_poll_failed", connector_id=connector_id, error=str(e))
            raise


def _build_analysis_input(event, metrics, logs) -> str:
    """Build a text input for the AI analysis pipeline from anomaly data."""
    parts = [
        f"ANOMALY DETECTED: {event.description}",
        f"Detector: {event.detector_type}",
        f"Metric: {event.metric_name}",
        f"Service: {event.service_name}",
        f"Current value: {event.current_value}",
        f"Baseline: {event.baseline_value}",
        f"Severity score: {event.severity_score}",
        "",
        "--- RECENT METRICS ---",
    ]

    # Add relevant metrics
    for m in metrics[-50:]:  # Last 50 points
        parts.append(f"[{m.timestamp.isoformat()}] {m.metric_name}: {m.value} ({m.service})")

    parts.append("")
    parts.append("--- RECENT ERROR LOGS ---")

    # Add error logs
    for log in logs[-50:]:
        if log.level in ("error", "fatal", "warn"):
            parts.append(f"[{log.timestamp.isoformat()}] [{log.level.upper()}] {log.service}: {log.message[:500]}")

    return "\n".join(parts)


@celery_app.task(name="workers.connector_tasks.poll_connector_task", bind=True, max_retries=1)
def poll_connector_task(self, connector_id: str):
    """Celery task: poll a single connector for new data and run anomaly detection."""
    logger.info("poll_connector_start", connector_id=connector_id)
    try:
        _run_async(_poll_and_detect(connector_id))
    except Exception as e:
        logger.error("poll_connector_error", connector_id=connector_id, error=str(e))
        raise


@celery_app.task(name="workers.connector_tasks.poll_all_connectors_task")
def poll_all_connectors_task():
    """Celery beat task: find all active connectors due for polling and dispatch individual poll tasks."""
    logger.info("poll_all_connectors_start")
    _run_async(_dispatch_polls())


async def _dispatch_polls():
    """Find connectors due for polling and dispatch tasks."""
    from sqlalchemy import select, or_
    from db.engine import get_session_factory
    from db.models import ConnectorConfig

    factory = get_session_factory()
    now = datetime.now(timezone.utc)

    async with factory() as db:
        result = await db.execute(
            select(ConnectorConfig).where(
                ConnectorConfig.is_active.is_(True),
                or_(
                    ConnectorConfig.last_poll_at.is_(None),
                    # Due for polling: last_poll_at + interval < now
                    ConnectorConfig.last_poll_at < now - timedelta(seconds=30),  # Min 30s gap
                ),
            )
        )
        connectors = result.scalars().all()

        dispatched = 0
        for config in connectors:
            # Check if enough time has passed since last poll
            if config.last_poll_at:
                next_poll = config.last_poll_at + timedelta(seconds=config.poll_interval_seconds)
                if now < next_poll:
                    continue

            poll_connector_task.delay(str(config.id))
            dispatched += 1

        logger.info("poll_all_connectors_dispatched", count=dispatched, total_active=len(connectors))


@celery_app.task(name="workers.connector_tasks.post_analysis_notify_task")
def post_analysis_notify_task(analysis_id: str):
    """After analysis completes, store embedding and send notifications."""
    logger.info("post_analysis_notify_start", analysis_id=analysis_id)
    _run_async(_post_analysis(analysis_id))


async def _post_analysis(analysis_id: str):
    """Store incident embedding + dispatch notifications after analysis."""
    from sqlalchemy import select
    from db.engine import get_session_factory
    from db.models import Analysis, AnomalyEvent
    from memory.search import store_incident_embedding
    from notifications.base import IncidentAlert
    from notifications.dispatcher import dispatch_alert

    factory = get_session_factory()

    async with factory() as db:
        result = await db.execute(select(Analysis).where(Analysis.id == uuid.UUID(analysis_id)))
        analysis = result.scalar_one_or_none()
        if not analysis or analysis.status != "completed":
            return

        # Store embedding for future similarity search
        error_types = []
        if isinstance(analysis.classification, dict):
            error_types = analysis.classification.get("error_types", [])

        await store_incident_embedding(
            db, analysis.id,
            summary=analysis.summary or "",
            root_cause=analysis.root_cause or "",
            severity=analysis.severity or "",
            error_types=error_types,
        )

        # Only notify for anomaly-triggered analyses
        if analysis.source_type != "anomaly" or not analysis.anomaly_event_id:
            await db.commit()
            return

        # Build alert
        fixes = analysis.fixes if isinstance(analysis.fixes, list) else []
        similar = analysis.similar_incidents if isinstance(analysis.similar_incidents, list) else []

        alert = IncidentAlert(
            incident_id=str(analysis.id),
            severity=analysis.severity or "medium",
            title=analysis.summary[:200] if analysis.summary else "Anomaly detected",
            root_cause=analysis.root_cause or "Unknown",
            confidence=analysis.confidence or 0.5,
            service=analysis.filename.split("-")[-1] if analysis.filename else "",
            source="monitoring",
            fixes=fixes,
            similar_incidents=similar,
            detected_at=analysis.created_at.isoformat() if analysis.created_at else "",
            detector_type=analysis.source_type,
        )

        await dispatch_alert(db, analysis.org_id, alert)
        await db.commit()
        logger.info("post_analysis_notify_complete", analysis_id=analysis_id)
