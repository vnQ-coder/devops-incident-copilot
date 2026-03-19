"""Webhook receiver endpoints — instant push-mode detection.

Instead of polling every 30 seconds, monitoring systems can push alerts directly:
- CloudWatch → SNS → this webhook
- Datadog → Webhook integration → this webhook
- Prometheus Alertmanager → this webhook

This gives near-instant detection (vs waiting for the next poll cycle).
"""
from __future__ import annotations

import hashlib
import hmac
import json
import uuid
from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter, Depends, Header, HTTPException, Request
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from db.engine import get_db
from db.models import ConnectorConfig, AnomalyEvent, Analysis
from detection.detectors import AnomalyResult
from utils.logging import get_logger

router = APIRouter(prefix="/api/webhooks", tags=["webhooks"])
logger = get_logger(__name__)


class WebhookResponse(BaseModel):
    status: str
    events_created: int


# ---------- CloudWatch / SNS ----------

@router.post("/cloudwatch/{connector_id}", response_model=WebhookResponse)
async def cloudwatch_webhook(
    connector_id: str,
    request: Request,
    db: AsyncSession = Depends(get_db),
):
    """Receive CloudWatch Alarm notifications via SNS.

    Configure SNS to POST to: {base_url}/api/webhooks/cloudwatch/{connector_id}
    """
    body = await request.json()

    # Handle SNS subscription confirmation
    if body.get("Type") == "SubscriptionConfirmation":
        subscribe_url = body.get("SubscribeURL")
        if subscribe_url:
            import httpx
            async with httpx.AsyncClient() as client:
                await client.get(subscribe_url)
            return WebhookResponse(status="subscription_confirmed", events_created=0)

    connector = await _get_connector(connector_id, "cloudwatch", db)
    if not connector:
        raise HTTPException(status_code=404, detail="Connector not found")

    events_created = 0

    # Parse SNS notification
    if body.get("Type") == "Notification":
        message = json.loads(body.get("Message", "{}"))
        alarm_name = message.get("AlarmName", "unknown")
        new_state = message.get("NewStateValue", "")
        reason = message.get("NewStateReason", "")
        metric_name = message.get("Trigger", {}).get("MetricName", alarm_name)
        namespace = message.get("Trigger", {}).get("Namespace", "")

        if new_state == "ALARM":
            event = AnomalyEvent(
                org_id=connector.org_id,
                connector_id=connector.id,
                detector_type="webhook_cloudwatch_alarm",
                metric_name=metric_name,
                service_name=namespace,
                current_value=1.0,
                baseline_value=0.0,
                severity_score=0.8,
                description=f"CloudWatch Alarm: {alarm_name} — {reason[:200]}",
                raw_data={"alarm_name": alarm_name, "reason": reason, "source": "webhook"},
                status="new",
            )
            db.add(event)
            await db.flush()
            events_created += 1

            # Trigger AI analysis
            await _trigger_analysis(db, connector, event, reason)

    return WebhookResponse(status="processed", events_created=events_created)


# ---------- Datadog ----------

@router.post("/datadog/{connector_id}", response_model=WebhookResponse)
async def datadog_webhook(
    connector_id: str,
    request: Request,
    db: AsyncSession = Depends(get_db),
):
    """Receive Datadog webhook notifications.

    Configure Datadog webhook integration to POST to: {base_url}/api/webhooks/datadog/{connector_id}
    """
    body = await request.json()
    connector = await _get_connector(connector_id, "datadog", db)
    if not connector:
        raise HTTPException(status_code=404, detail="Connector not found")

    events_created = 0

    # Datadog sends different formats, handle common ones
    alert_type = body.get("alert_type", "")
    title = body.get("title", body.get("event_title", "Datadog Alert"))
    body_text = body.get("body", body.get("event_msg", ""))
    tags = body.get("tags", "")
    priority = body.get("priority", "normal")

    severity_score = 0.5
    if alert_type == "error" or priority == "high":
        severity_score = 0.8
    elif alert_type == "warning":
        severity_score = 0.6

    # Extract metric/service from tags
    service = ""
    metric = "datadog_alert"
    if isinstance(tags, str):
        for tag in tags.split(","):
            tag = tag.strip()
            if tag.startswith("service:"):
                service = tag.split(":", 1)[1]
            elif tag.startswith("metric:"):
                metric = tag.split(":", 1)[1]

    event = AnomalyEvent(
        org_id=connector.org_id,
        connector_id=connector.id,
        detector_type="webhook_datadog",
        metric_name=metric,
        service_name=service,
        current_value=1.0,
        baseline_value=0.0,
        severity_score=severity_score,
        description=f"Datadog: {title[:300]}",
        raw_data={"title": title, "body": body_text[:2000], "tags": tags, "source": "webhook"},
        status="new",
    )
    db.add(event)
    await db.flush()
    events_created += 1

    await _trigger_analysis(db, connector, event, f"{title}\n{body_text}")
    return WebhookResponse(status="processed", events_created=events_created)


# ---------- Prometheus Alertmanager ----------

@router.post("/prometheus/{connector_id}", response_model=WebhookResponse)
async def prometheus_webhook(
    connector_id: str,
    request: Request,
    db: AsyncSession = Depends(get_db),
):
    """Receive Prometheus Alertmanager webhook notifications.

    Configure Alertmanager receiver to POST to: {base_url}/api/webhooks/prometheus/{connector_id}
    """
    body = await request.json()
    connector = await _get_connector(connector_id, "prometheus", db)
    if not connector:
        raise HTTPException(status_code=404, detail="Connector not found")

    events_created = 0
    alerts = body.get("alerts", [])

    for alert in alerts:
        if alert.get("status") != "firing":
            continue

        labels = alert.get("labels", {})
        annotations = alert.get("annotations", {})
        alert_name = labels.get("alertname", "unknown")
        severity = labels.get("severity", "warning")
        service = labels.get("service", labels.get("job", labels.get("instance", "")))
        summary = annotations.get("summary", annotations.get("description", alert_name))

        severity_score = {"critical": 0.9, "warning": 0.6, "info": 0.3}.get(severity, 0.5)

        event = AnomalyEvent(
            org_id=connector.org_id,
            connector_id=connector.id,
            detector_type="webhook_prometheus_alert",
            metric_name=alert_name,
            service_name=service,
            current_value=1.0,
            baseline_value=0.0,
            severity_score=severity_score,
            description=f"Prometheus Alert: {alert_name} — {summary[:200]}",
            raw_data={
                "alert_name": alert_name,
                "labels": labels,
                "annotations": annotations,
                "source": "webhook",
            },
            status="new",
        )
        db.add(event)
        await db.flush()
        events_created += 1

        await _trigger_analysis(db, connector, event, f"{alert_name}: {summary}")

    return WebhookResponse(status="processed", events_created=events_created)


# ---------- Generic Webhook ----------

@router.post("/generic/{connector_id}", response_model=WebhookResponse)
async def generic_webhook(
    connector_id: str,
    request: Request,
    db: AsyncSession = Depends(get_db),
):
    """Generic webhook for any monitoring system.

    Expects JSON: {"title": "...", "description": "...", "severity": "critical|high|medium|low", "service": "...", "metric": "..."}
    """
    body = await request.json()

    # Try to find connector by ID, allowing any type
    try:
        cid = uuid.UUID(connector_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid connector ID")

    result = await db.execute(
        select(ConnectorConfig).where(ConnectorConfig.id == cid, ConnectorConfig.is_active.is_(True))
    )
    connector = result.scalar_one_or_none()
    if not connector:
        raise HTTPException(status_code=404, detail="Connector not found")

    title = body.get("title", "Generic Alert")
    description = body.get("description", "")
    severity = body.get("severity", "medium")
    service = body.get("service", "")
    metric = body.get("metric", "generic_alert")

    severity_score = {"critical": 0.9, "high": 0.7, "medium": 0.5, "low": 0.3}.get(severity, 0.5)

    event = AnomalyEvent(
        org_id=connector.org_id,
        connector_id=connector.id,
        detector_type="webhook_generic",
        metric_name=metric,
        service_name=service,
        current_value=1.0,
        baseline_value=0.0,
        severity_score=severity_score,
        description=f"{title[:300]}",
        raw_data={"title": title, "description": description[:2000], "source": "webhook"},
        status="new",
    )
    db.add(event)
    await db.flush()

    await _trigger_analysis(db, connector, event, f"{title}\n{description}")
    return WebhookResponse(status="processed", events_created=1)


# ---------- Helpers ----------

async def _get_connector(connector_id: str, expected_type: str, db: AsyncSession) -> ConnectorConfig | None:
    try:
        cid = uuid.UUID(connector_id)
    except ValueError:
        return None
    result = await db.execute(
        select(ConnectorConfig).where(
            ConnectorConfig.id == cid,
            ConnectorConfig.is_active.is_(True),
        )
    )
    return result.scalar_one_or_none()


async def _trigger_analysis(db: AsyncSession, connector: ConnectorConfig, event: AnomalyEvent, log_content: str):
    """Create an analysis record and dispatch to Celery."""
    analysis = Analysis(
        org_id=connector.org_id,
        source_type="anomaly",
        anomaly_event_id=event.id,
        filename=f"webhook-{event.detector_type}-{event.metric_name}",
        file_size=len(log_content),
        status="pending",
    )
    db.add(analysis)
    await db.flush()

    event.analysis_id = analysis.id
    event.status = "analyzing"

    # Dispatch to Celery
    try:
        from workers.tasks import run_analysis_task
        run_analysis_task.delay(str(analysis.id), log_content, analysis.filename, len(log_content))
        logger.info("webhook_analysis_dispatched", event_id=str(event.id), analysis_id=str(analysis.id))
    except Exception as e:
        logger.error("webhook_analysis_dispatch_failed", error=str(e))
