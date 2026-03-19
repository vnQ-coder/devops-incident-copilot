"""Analytics API — MTTR tracking, incident trends, and operational insights."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel
from sqlalchemy import func, select, and_, extract
from sqlalchemy.ext.asyncio import AsyncSession

from auth.deps import get_current_user
from db.engine import get_db
from db.models import AnomalyEvent, Analysis, ConnectorConfig, CorrelationGroup, User, NotificationLog
from utils.logging import get_logger

router = APIRouter(prefix="/api/analytics", tags=["analytics"])
logger = get_logger(__name__)


class MttrStats(BaseModel):
    overall_mttr_minutes: float | None
    mttr_by_severity: dict[str, float | None]
    mttr_trend: list[dict]  # [{period, mttr_minutes}]
    total_incidents: int
    total_resolved: int


class IncidentTrends(BaseModel):
    daily_counts: list[dict]  # [{date, total, critical, high, medium, low}]
    top_services: list[dict]  # [{service, count}]
    top_detectors: list[dict]  # [{detector_type, count}]
    by_connector: list[dict]  # [{connector_name, count}]


class OverallHealth(BaseModel):
    status: str  # healthy, degraded, critical
    uptime_pct: float
    total_events_24h: int
    critical_events_24h: int
    active_connectors: int
    avg_detection_to_alert_seconds: float | None
    mttr_minutes: float | None
    alerts_sent_24h: int


@router.get("/mttr", response_model=MttrStats)
async def get_mttr(
    days: int = Query(default=30, ge=1, le=365),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Get Mean Time To Resolve statistics."""
    since = datetime.now(timezone.utc) - timedelta(days=days)

    # Overall MTTR
    result = await db.execute(
        select(func.avg(
            extract("epoch", AnomalyEvent.resolved_at - AnomalyEvent.created_at) / 60
        )).where(
            AnomalyEvent.org_id == user.org_id,
            AnomalyEvent.status == "resolved",
            AnomalyEvent.resolved_at.isnot(None),
            AnomalyEvent.created_at >= since,
        )
    )
    overall_mttr = result.scalar()

    # MTTR by severity bucket
    mttr_by_severity = {}
    for sev, low, high in [("critical", 0.8, 1.1), ("high", 0.5, 0.8), ("medium", 0.3, 0.5), ("low", 0.0, 0.3)]:
        result = await db.execute(
            select(func.avg(
                extract("epoch", AnomalyEvent.resolved_at - AnomalyEvent.created_at) / 60
            )).where(
                AnomalyEvent.org_id == user.org_id,
                AnomalyEvent.status == "resolved",
                AnomalyEvent.resolved_at.isnot(None),
                AnomalyEvent.severity_score >= low,
                AnomalyEvent.severity_score < high,
                AnomalyEvent.created_at >= since,
            )
        )
        val = result.scalar()
        mttr_by_severity[sev] = round(float(val), 1) if val else None

    # MTTR trend (weekly)
    mttr_trend = []
    for week in range(min(days // 7, 12)):
        week_end = datetime.now(timezone.utc) - timedelta(weeks=week)
        week_start = week_end - timedelta(weeks=1)
        result = await db.execute(
            select(func.avg(
                extract("epoch", AnomalyEvent.resolved_at - AnomalyEvent.created_at) / 60
            )).where(
                AnomalyEvent.org_id == user.org_id,
                AnomalyEvent.status == "resolved",
                AnomalyEvent.resolved_at.isnot(None),
                AnomalyEvent.created_at >= week_start,
                AnomalyEvent.created_at < week_end,
            )
        )
        val = result.scalar()
        mttr_trend.append({
            "period": week_start.strftime("%Y-%m-%d"),
            "mttr_minutes": round(float(val), 1) if val else None,
        })

    # Total counts
    result = await db.execute(
        select(func.count()).select_from(AnomalyEvent).where(
            AnomalyEvent.org_id == user.org_id, AnomalyEvent.created_at >= since
        )
    )
    total_incidents = result.scalar() or 0

    result = await db.execute(
        select(func.count()).select_from(AnomalyEvent).where(
            AnomalyEvent.org_id == user.org_id,
            AnomalyEvent.status == "resolved",
            AnomalyEvent.created_at >= since,
        )
    )
    total_resolved = result.scalar() or 0

    return MttrStats(
        overall_mttr_minutes=round(float(overall_mttr), 1) if overall_mttr else None,
        mttr_by_severity=mttr_by_severity,
        mttr_trend=list(reversed(mttr_trend)),
        total_incidents=total_incidents,
        total_resolved=total_resolved,
    )


@router.get("/trends", response_model=IncidentTrends)
async def get_trends(
    days: int = Query(default=7, ge=1, le=90),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Get incident trends over time."""
    since = datetime.now(timezone.utc) - timedelta(days=days)

    # Daily counts by severity
    daily_counts = []
    for day in range(days):
        day_start = (datetime.now(timezone.utc) - timedelta(days=days - day - 1)).replace(
            hour=0, minute=0, second=0, microsecond=0
        )
        day_end = day_start + timedelta(days=1)

        counts = {"date": day_start.strftime("%Y-%m-%d"), "total": 0, "critical": 0, "high": 0, "medium": 0, "low": 0}
        for sev, low, high in [("critical", 0.8, 1.1), ("high", 0.5, 0.8), ("medium", 0.3, 0.5), ("low", 0.0, 0.3)]:
            result = await db.execute(
                select(func.count()).select_from(AnomalyEvent).where(
                    AnomalyEvent.org_id == user.org_id,
                    AnomalyEvent.created_at >= day_start,
                    AnomalyEvent.created_at < day_end,
                    AnomalyEvent.severity_score >= low,
                    AnomalyEvent.severity_score < high,
                )
            )
            c = result.scalar() or 0
            counts[sev] = c
            counts["total"] += c
        daily_counts.append(counts)

    # Top services
    result = await db.execute(
        select(AnomalyEvent.service_name, func.count().label("count"))
        .where(AnomalyEvent.org_id == user.org_id, AnomalyEvent.created_at >= since)
        .group_by(AnomalyEvent.service_name)
        .order_by(func.count().desc())
        .limit(10)
    )
    top_services = [{"service": row[0], "count": row[1]} for row in result]

    # Top detectors
    result = await db.execute(
        select(AnomalyEvent.detector_type, func.count().label("count"))
        .where(AnomalyEvent.org_id == user.org_id, AnomalyEvent.created_at >= since)
        .group_by(AnomalyEvent.detector_type)
        .order_by(func.count().desc())
        .limit(10)
    )
    top_detectors = [{"detector_type": row[0], "count": row[1]} for row in result]

    # By connector
    result = await db.execute(
        select(ConnectorConfig.name, func.count(AnomalyEvent.id))
        .join(ConnectorConfig, AnomalyEvent.connector_id == ConnectorConfig.id)
        .where(AnomalyEvent.org_id == user.org_id, AnomalyEvent.created_at >= since)
        .group_by(ConnectorConfig.name)
        .order_by(func.count(AnomalyEvent.id).desc())
        .limit(10)
    )
    by_connector = [{"connector_name": row[0], "count": row[1]} for row in result]

    return IncidentTrends(
        daily_counts=daily_counts,
        top_services=top_services,
        top_detectors=top_detectors,
        by_connector=by_connector,
    )


@router.get("/health", response_model=OverallHealth)
async def get_overall_health(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Get overall system health score."""
    now = datetime.now(timezone.utc)
    since_24h = now - timedelta(hours=24)

    # Events in 24h
    result = await db.execute(
        select(func.count()).select_from(AnomalyEvent).where(
            AnomalyEvent.org_id == user.org_id, AnomalyEvent.created_at >= since_24h
        )
    )
    total_24h = result.scalar() or 0

    # Critical events in 24h
    result = await db.execute(
        select(func.count()).select_from(AnomalyEvent).where(
            AnomalyEvent.org_id == user.org_id,
            AnomalyEvent.created_at >= since_24h,
            AnomalyEvent.severity_score >= 0.8,
        )
    )
    critical_24h = result.scalar() or 0

    # Active connectors
    result = await db.execute(
        select(func.count()).select_from(ConnectorConfig).where(
            ConnectorConfig.org_id == user.org_id, ConnectorConfig.is_active.is_(True)
        )
    )
    active_connectors = result.scalar() or 0

    # MTTR (last 7 days)
    result = await db.execute(
        select(func.avg(
            extract("epoch", AnomalyEvent.resolved_at - AnomalyEvent.created_at) / 60
        )).where(
            AnomalyEvent.org_id == user.org_id,
            AnomalyEvent.status == "resolved",
            AnomalyEvent.resolved_at.isnot(None),
            AnomalyEvent.created_at >= now - timedelta(days=7),
        )
    )
    mttr = result.scalar()

    # Alerts sent in 24h
    result = await db.execute(
        select(func.count()).select_from(NotificationLog).where(
            NotificationLog.org_id == user.org_id,
            NotificationLog.created_at >= since_24h,
            NotificationLog.success.is_(True),
        )
    )
    alerts_sent = result.scalar() or 0

    # Determine health status
    if critical_24h >= 5:
        status = "critical"
    elif critical_24h >= 1 or total_24h >= 20:
        status = "degraded"
    else:
        status = "healthy"

    # Simple uptime estimate (hours without critical events / 24)
    uptime_pct = max(0, min(100, 100 - (critical_24h * 5)))

    return OverallHealth(
        status=status,
        uptime_pct=uptime_pct,
        total_events_24h=total_24h,
        critical_events_24h=critical_24h,
        active_connectors=active_connectors,
        avg_detection_to_alert_seconds=None,  # TODO: track in notification log
        mttr_minutes=round(float(mttr), 1) if mttr else None,
        alerts_sent_24h=alerts_sent,
    )
