"""Cross-system event correlation — groups related anomalies into incidents.

When multiple connectors fire anomalies within a time window, this module
determines if they're related (e.g., "Redis down" causing errors in
payment-service, cart-service, and auth-service).

Correlation strategies:
1. Time proximity: Events within 5 minutes of each other
2. Service dependency: Using the service map to find upstream/downstream impact
3. Common root cause: Same metric type across different connectors
"""
from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy import select, and_
from sqlalchemy.ext.asyncio import AsyncSession

from db.models import AnomalyEvent, CorrelationGroup, ServiceMapEntry
from utils.logging import get_logger

logger = get_logger(__name__)

CORRELATION_WINDOW_MINUTES = 5  # Events within this window may be correlated


async def correlate_event(
    db: AsyncSession,
    org_id: uuid.UUID,
    new_event: AnomalyEvent,
) -> CorrelationGroup | None:
    """Try to correlate a new anomaly event with existing events.

    Returns the correlation group if the event was correlated, None otherwise.
    """
    now = datetime.now(timezone.utc)
    window_start = now - timedelta(minutes=CORRELATION_WINDOW_MINUTES)

    # Find recent events in the same org
    result = await db.execute(
        select(AnomalyEvent).where(
            AnomalyEvent.org_id == org_id,
            AnomalyEvent.id != new_event.id,
            AnomalyEvent.created_at >= window_start,
            AnomalyEvent.status.in_(["new", "analyzing", "alerted"]),
        ).order_by(AnomalyEvent.created_at.desc()).limit(50)
    )
    recent_events = result.scalars().all()

    if not recent_events:
        return None

    # Load service map for dependency analysis
    service_deps = await _load_service_deps(db, org_id)

    # Find correlated events
    correlated = []
    for event in recent_events:
        score = _correlation_score(new_event, event, service_deps)
        if score > 0.5:
            correlated.append((event, score))

    if not correlated:
        return None

    # Check if any correlated event is already in a group
    correlated_event_ids = [str(e.id) for e, _ in correlated]
    result = await db.execute(
        select(CorrelationGroup).where(
            CorrelationGroup.org_id == org_id,
            CorrelationGroup.status == "active",
        )
    )
    existing_groups = result.scalars().all()

    for group in existing_groups:
        group_event_ids = group.event_ids or []
        if any(eid in group_event_ids for eid in correlated_event_ids):
            # Add to existing group
            new_ids = list(set(group_event_ids + [str(new_event.id)]))
            group.event_ids = new_ids

            # Update affected services
            services = list(set((group.services_affected or []) + [new_event.service_name]))
            group.services_affected = services

            await db.flush()
            logger.info("event_added_to_group", group_id=str(group.id), event_id=str(new_event.id))
            return group

    # Create new correlation group
    all_event_ids = [str(new_event.id)] + correlated_event_ids
    all_services = list(set(
        [new_event.service_name] + [e.service_name for e, _ in correlated]
    ))

    # Determine root event (highest severity or first in chain)
    all_events_with_new = [(new_event, 1.0)] + correlated
    root_event = max(all_events_with_new, key=lambda x: x[0].severity_score)

    group = CorrelationGroup(
        org_id=org_id,
        title=f"Correlated incident: {root_event[0].description[:200]}",
        root_event_id=root_event[0].id,
        event_ids=all_event_ids,
        services_affected=all_services,
        status="active",
    )
    db.add(group)
    await db.flush()
    logger.info(
        "correlation_group_created",
        group_id=str(group.id),
        events=len(all_event_ids),
        services=all_services,
    )
    return group


def _correlation_score(
    event_a: AnomalyEvent,
    event_b: AnomalyEvent,
    service_deps: dict[str, set[str]],
) -> float:
    """Calculate correlation score between two events (0.0 - 1.0)."""
    score = 0.0

    # Time proximity (events closer in time = higher score)
    if event_a.created_at and event_b.created_at:
        time_diff = abs((event_a.created_at - event_b.created_at).total_seconds())
        if time_diff < 60:
            score += 0.4  # Within 1 minute — very likely related
        elif time_diff < 180:
            score += 0.3  # Within 3 minutes
        elif time_diff < 300:
            score += 0.2  # Within 5 minutes

    # Same service = likely related
    if event_a.service_name and event_a.service_name == event_b.service_name:
        score += 0.3

    # Service dependency (A depends on B or B depends on A)
    if event_a.service_name and event_b.service_name:
        a_deps = service_deps.get(event_a.service_name, set())
        b_deps = service_deps.get(event_b.service_name, set())
        if event_b.service_name in a_deps or event_a.service_name in b_deps:
            score += 0.4  # Direct dependency = strong correlation

    # Same detector type (both error rate spikes, both threshold breaches)
    if event_a.detector_type == event_b.detector_type:
        score += 0.1

    # Same metric type
    if event_a.metric_name == event_b.metric_name:
        score += 0.2

    return min(1.0, score)


async def _load_service_deps(db: AsyncSession, org_id: uuid.UUID) -> dict[str, set[str]]:
    """Load service dependency map."""
    result = await db.execute(
        select(ServiceMapEntry).where(ServiceMapEntry.org_id == org_id)
    )
    deps: dict[str, set[str]] = {}
    for entry in result.scalars():
        depends = entry.depends_on if isinstance(entry.depends_on, list) else []
        deps[entry.service_name] = set(depends)
    return deps


async def get_correlation_context(
    db: AsyncSession,
    org_id: uuid.UUID,
    event_id: uuid.UUID,
) -> dict[str, Any] | None:
    """Get correlation context for an event (for enriching AI analysis)."""
    result = await db.execute(
        select(CorrelationGroup).where(
            CorrelationGroup.org_id == org_id,
            CorrelationGroup.status == "active",
        )
    )
    for group in result.scalars():
        if str(event_id) in (group.event_ids or []):
            return {
                "correlation_group_id": str(group.id),
                "title": group.title,
                "total_events": len(group.event_ids or []),
                "services_affected": group.services_affected or [],
                "root_event_id": str(group.root_event_id) if group.root_event_id else None,
            }
    return None
