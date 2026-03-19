"""Notification dispatcher — sends alerts to all configured channels for an org.

Includes deduplication to prevent alert storms.
"""
from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from db.models import NotificationChannel, NotificationLog, AnomalyEvent
from detection.dedup import should_alert
from notifications.base import BaseNotifier, IncidentAlert
from notifications.slack import SlackNotifier
from notifications.email import EmailNotifier
from utils.logging import get_logger

logger = get_logger(__name__)

NOTIFIER_MAP: dict[str, type[BaseNotifier]] = {
    "slack": SlackNotifier,
    "email": EmailNotifier,
}


async def dispatch_alert(
    db: AsyncSession,
    org_id: uuid.UUID,
    alert: IncidentAlert,
    anomaly_event: AnomalyEvent | None = None,
):
    """Send an alert to all active notification channels for the organization.

    Respects severity filters and deduplication cooldowns.
    """
    # Check dedup if we have an anomaly event
    if anomaly_event is not None:
        send, reason = await should_alert(db, org_id, anomaly_event)
        if not send:
            logger.info("alert_deduplicated", reason=reason, incident_id=alert.incident_id)
            return
        logger.info("alert_passing_dedup", reason=reason, incident_id=alert.incident_id)

    result = await db.execute(
        select(NotificationChannel).where(
            NotificationChannel.org_id == org_id,
            NotificationChannel.is_active.is_(True),
        )
    )
    channels = result.scalars().all()

    if not channels:
        logger.info("no_notification_channels", org_id=str(org_id))
        return

    sent_count = 0
    for channel in channels:
        # Check severity filter
        severity_filter = channel.severity_filter or ["critical", "high", "medium", "low"]
        if alert.severity not in severity_filter:
            continue

        notifier_cls = NOTIFIER_MAP.get(channel.channel_type)
        if notifier_cls is None:
            logger.warning("unknown_channel_type", channel_type=channel.channel_type)
            continue

        notifier = notifier_cls(channel.config or {})
        success = False
        error_msg = None

        try:
            success = await notifier.send(alert)
            if success:
                sent_count += 1
        except Exception as e:
            error_msg = str(e)
            logger.error("notification_dispatch_error", channel_type=channel.channel_type, error=error_msg)

        # Log the notification attempt
        log = NotificationLog(
            channel_id=channel.id,
            org_id=org_id,
            incident_id=alert.incident_id,
            severity=alert.severity,
            success=success,
            error_message=error_msg,
        )
        db.add(log)

    await db.flush()
    logger.info("alerts_dispatched", total_channels=len(channels), sent=sent_count)
