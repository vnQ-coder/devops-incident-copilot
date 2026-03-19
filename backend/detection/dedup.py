"""Alert deduplication and cooldown — prevents alert storms.

When Redis goes down, every dependent service will fire alerts. Without dedup,
you get 50 alerts per minute. This module groups them and enforces cooldowns.

Dedup key = "{connector_id}:{detector_type}:{metric_name}:{service_name}"
Cooldown = 15 minutes (configurable) — no re-alert during cooldown window.
"""
from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from db.models import AlertDedupState, AnomalyEvent
from utils.logging import get_logger

logger = get_logger(__name__)

DEFAULT_COOLDOWN_MINUTES = 15
ESCALATION_THRESHOLD = 5  # After N events during cooldown, re-alert with escalation


def build_dedup_key(event: AnomalyEvent) -> str:
    """Build a deduplication key from an anomaly event."""
    return f"{event.connector_id}:{event.detector_type}:{event.metric_name}:{event.service_name}"


async def should_alert(
    db: AsyncSession,
    org_id: uuid.UUID,
    event: AnomalyEvent,
    cooldown_minutes: int = DEFAULT_COOLDOWN_MINUTES,
) -> tuple[bool, str]:
    """Check if an alert should be sent for this event.

    Returns:
        (should_send, reason) — True if alert should fire, with reason string.
    """
    dedup_key = build_dedup_key(event)
    now = datetime.now(timezone.utc)

    result = await db.execute(
        select(AlertDedupState).where(
            AlertDedupState.org_id == org_id,
            AlertDedupState.dedup_key == dedup_key,
        )
    )
    state = result.scalar_one_or_none()

    if state is None:
        # First occurrence — always alert
        state = AlertDedupState(
            org_id=org_id,
            dedup_key=dedup_key,
            first_seen_at=now,
            last_seen_at=now,
            event_count=1,
            last_alerted_at=now,
            cooldown_until=now + timedelta(minutes=cooldown_minutes),
            status="active",
        )
        db.add(state)
        await db.flush()
        return True, "first_occurrence"

    # Update tracking
    state.last_seen_at = now
    state.event_count += 1

    # Check if in cooldown
    if state.cooldown_until and now < state.cooldown_until:
        # In cooldown — check for escalation
        if state.event_count % ESCALATION_THRESHOLD == 0:
            # Escalation: too many events during cooldown = re-alert
            state.last_alerted_at = now
            state.cooldown_until = now + timedelta(minutes=cooldown_minutes)
            await db.flush()
            return True, f"escalation_after_{state.event_count}_events"

        await db.flush()
        return False, f"cooldown_active_until_{state.cooldown_until.isoformat()}"

    # Cooldown expired — allow alert
    state.last_alerted_at = now
    state.cooldown_until = now + timedelta(minutes=cooldown_minutes)
    state.event_count = 1  # Reset count for new window
    await db.flush()
    return True, "cooldown_expired"


async def clear_dedup_for_connector(db: AsyncSession, org_id: uuid.UUID, connector_id: uuid.UUID):
    """Clear dedup state when a connector is resolved/removed."""
    result = await db.execute(
        select(AlertDedupState).where(
            AlertDedupState.org_id == org_id,
            AlertDedupState.dedup_key.like(f"{connector_id}:%"),
        )
    )
    for state in result.scalars():
        state.status = "resolved"
    await db.flush()
