"""Incident and anomaly event API — live feed + timeline."""
from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sse_starlette.sse import EventSourceResponse

from auth.deps import get_current_user, get_optional_user
from db.engine import get_db
from db.models import AnomalyEvent, Analysis, ConnectorConfig, User
from utils.logging import get_logger

router = APIRouter(prefix="/api/incidents", tags=["incidents"])
logger = get_logger(__name__)


class AnomalyEventResponse(BaseModel):
    id: str
    connector_id: str
    connector_type: str | None = None
    connector_name: str | None = None
    detector_type: str
    metric_name: str
    service_name: str
    current_value: float
    baseline_value: float
    severity_score: float
    description: str
    status: str
    analysis_id: str | None
    created_at: str
    resolved_at: str | None


class IncidentSummary(BaseModel):
    total_events_24h: int
    critical_count: int
    high_count: int
    medium_count: int
    active_connectors: int
    services_monitored: int


class EventListResponse(BaseModel):
    items: list[AnomalyEventResponse]
    total: int
    page: int


@router.get("/summary", response_model=IncidentSummary)
async def get_summary(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Get incident summary for dashboard."""
    since = datetime.now(timezone.utc) - timedelta(hours=24)

    # Count events by severity in last 24h
    result = await db.execute(
        select(func.count()).select_from(AnomalyEvent)
        .where(AnomalyEvent.org_id == user.org_id, AnomalyEvent.created_at >= since)
    )
    total = result.scalar() or 0

    result = await db.execute(
        select(func.count()).select_from(AnomalyEvent)
        .where(AnomalyEvent.org_id == user.org_id, AnomalyEvent.created_at >= since, AnomalyEvent.severity_score >= 0.8)
    )
    critical = result.scalar() or 0

    result = await db.execute(
        select(func.count()).select_from(AnomalyEvent)
        .where(AnomalyEvent.org_id == user.org_id, AnomalyEvent.created_at >= since,
               AnomalyEvent.severity_score >= 0.5, AnomalyEvent.severity_score < 0.8)
    )
    high = result.scalar() or 0

    medium = total - critical - high

    # Active connectors
    result = await db.execute(
        select(func.count()).select_from(ConnectorConfig)
        .where(ConnectorConfig.org_id == user.org_id, ConnectorConfig.is_active.is_(True))
    )
    active_connectors = result.scalar() or 0

    # Unique services
    result = await db.execute(
        select(func.count(func.distinct(AnomalyEvent.service_name)))
        .where(AnomalyEvent.org_id == user.org_id, AnomalyEvent.created_at >= since)
    )
    services = result.scalar() or 0

    return IncidentSummary(
        total_events_24h=total,
        critical_count=critical,
        high_count=high,
        medium_count=medium,
        active_connectors=active_connectors,
        services_monitored=services,
    )


@router.get("/events", response_model=EventListResponse)
async def list_events(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=50, ge=1, le=100),
    status: str | None = Query(default=None),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """List anomaly events (incident timeline)."""
    query = select(AnomalyEvent).where(AnomalyEvent.org_id == user.org_id)
    if status:
        query = query.where(AnomalyEvent.status == status)
    query = query.order_by(AnomalyEvent.created_at.desc())

    # Count
    count_q = select(func.count()).select_from(AnomalyEvent).where(AnomalyEvent.org_id == user.org_id)
    if status:
        count_q = count_q.where(AnomalyEvent.status == status)
    total = (await db.execute(count_q)).scalar() or 0

    # Page
    result = await db.execute(query.offset((page - 1) * page_size).limit(page_size))
    events = result.scalars().all()

    items = []
    for e in events:
        items.append(AnomalyEventResponse(
            id=str(e.id),
            connector_id=str(e.connector_id),
            detector_type=e.detector_type,
            metric_name=e.metric_name,
            service_name=e.service_name,
            current_value=e.current_value,
            baseline_value=e.baseline_value,
            severity_score=e.severity_score,
            description=e.description,
            status=e.status,
            analysis_id=str(e.analysis_id) if e.analysis_id else None,
            created_at=e.created_at.isoformat(),
            resolved_at=e.resolved_at.isoformat() if e.resolved_at else None,
        ))

    return EventListResponse(items=items, total=total, page=page)


@router.post("/events/{event_id}/resolve", status_code=200)
async def resolve_event(
    event_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Mark an anomaly event as resolved."""
    try:
        eid = uuid.UUID(event_id)
    except ValueError:
        return JSONResponse(status_code=400, content={"error": "Invalid ID"})

    result = await db.execute(
        select(AnomalyEvent).where(AnomalyEvent.id == eid, AnomalyEvent.org_id == user.org_id)
    )
    event = result.scalar_one_or_none()
    if not event:
        return JSONResponse(status_code=404, content={"error": "Not found"})

    event.status = "resolved"
    event.resolved_at = datetime.now(timezone.utc)
    await db.flush()
    return {"status": "resolved"}


@router.get("/stream")
async def stream_events(
    request: Request,
    user: User | None = Depends(get_optional_user),
    db: AsyncSession = Depends(get_db),
):
    """SSE endpoint: stream new anomaly events in real-time."""
    import redis.asyncio as aioredis
    from app.config import get_settings

    org_id = str(user.org_id) if user else "00000000-0000-0000-0000-000000000000"

    async def event_generator():
        settings = get_settings()
        r = aioredis.from_url(settings.redis_url)
        pubsub = r.pubsub()
        await pubsub.subscribe(f"incidents:{org_id}")

        try:
            timeout_count = 0
            while timeout_count < 360:  # 30 min max
                if await request.is_disconnected():
                    break

                message = await pubsub.get_message(ignore_subscribe_messages=True, timeout=5.0)
                if message and message["type"] == "message":
                    data = message["data"].decode() if isinstance(message["data"], bytes) else str(message["data"])
                    yield {"event": "incident", "data": data}
                    timeout_count = 0
                else:
                    timeout_count += 1
                    yield {"event": "ping", "data": "keepalive"}
        finally:
            await pubsub.unsubscribe(f"incidents:{org_id}")
            await r.aclose()

    return EventSourceResponse(event_generator())
