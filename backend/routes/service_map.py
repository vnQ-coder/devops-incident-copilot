"""Service map API — manage infrastructure dependency graph."""
from __future__ import annotations

import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from auth.deps import get_current_user
from db.engine import get_db
from db.models import ServiceMapEntry, User
from utils.audit import log_audit
from utils.logging import get_logger

router = APIRouter(prefix="/api/service-map", tags=["service-map"])
logger = get_logger(__name__)


class ServiceMapRequest(BaseModel):
    service_name: str = Field(min_length=1, max_length=255)
    depends_on: list[str] = Field(default_factory=list)
    team: str | None = None
    slack_channel: str | None = None
    metadata: dict | None = None


class ServiceMapResponse(BaseModel):
    id: str
    service_name: str
    depends_on: list[str]
    team: str | None
    slack_channel: str | None
    metadata: dict | None
    created_at: str
    updated_at: str


class ServiceGraphResponse(BaseModel):
    """Full service dependency graph."""
    nodes: list[ServiceMapResponse]
    edges: list[dict]  # [{from: "service-a", to: "service-b"}]


@router.post("", response_model=ServiceMapResponse, status_code=201)
async def create_service(
    body: ServiceMapRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Add a service to the infrastructure map."""
    # Check for duplicate
    existing = await db.execute(
        select(ServiceMapEntry).where(
            ServiceMapEntry.org_id == user.org_id,
            ServiceMapEntry.service_name == body.service_name,
        )
    )
    if existing.scalar_one_or_none():
        raise HTTPException(status_code=409, detail=f"Service '{body.service_name}' already exists")

    entry = ServiceMapEntry(
        org_id=user.org_id,
        service_name=body.service_name,
        depends_on=body.depends_on,
        team=body.team,
        slack_channel=body.slack_channel,
        metadata_=body.metadata,
    )
    db.add(entry)
    await db.flush()
    await log_audit(db, user, "create", "service_map", str(entry.id), {"service": body.service_name})
    return _to_response(entry)


@router.get("", response_model=ServiceGraphResponse)
async def get_service_graph(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Get the full service dependency graph."""
    result = await db.execute(
        select(ServiceMapEntry).where(ServiceMapEntry.org_id == user.org_id)
    )
    entries = result.scalars().all()

    nodes = [_to_response(e) for e in entries]
    edges = []
    for entry in entries:
        deps = entry.depends_on if isinstance(entry.depends_on, list) else []
        for dep in deps:
            edges.append({"from": entry.service_name, "to": dep})

    return ServiceGraphResponse(nodes=nodes, edges=edges)


@router.put("/{service_name}", response_model=ServiceMapResponse)
async def update_service(
    service_name: str,
    body: ServiceMapRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Update a service in the infrastructure map."""
    result = await db.execute(
        select(ServiceMapEntry).where(
            ServiceMapEntry.org_id == user.org_id,
            ServiceMapEntry.service_name == service_name,
        )
    )
    entry = result.scalar_one_or_none()
    if not entry:
        raise HTTPException(status_code=404, detail="Service not found")

    entry.service_name = body.service_name
    entry.depends_on = body.depends_on
    entry.team = body.team
    entry.slack_channel = body.slack_channel
    entry.metadata_ = body.metadata
    entry.updated_at = datetime.now(timezone.utc)
    await db.flush()
    return _to_response(entry)


@router.delete("/{service_name}", status_code=204)
async def delete_service(
    service_name: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Remove a service from the infrastructure map."""
    result = await db.execute(
        select(ServiceMapEntry).where(
            ServiceMapEntry.org_id == user.org_id,
            ServiceMapEntry.service_name == service_name,
        )
    )
    entry = result.scalar_one_or_none()
    if not entry:
        raise HTTPException(status_code=404, detail="Service not found")

    await db.delete(entry)
    await log_audit(db, user, "delete", "service_map", str(entry.id), {"service": service_name})


@router.get("/impact/{service_name}")
async def get_impact_analysis(
    service_name: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Get impact analysis: what services would be affected if this service goes down."""
    result = await db.execute(
        select(ServiceMapEntry).where(ServiceMapEntry.org_id == user.org_id)
    )
    all_services = result.scalars().all()

    # Build reverse dependency map: who depends on this service?
    dependents: dict[str, list[str]] = {}
    for svc in all_services:
        deps = svc.depends_on if isinstance(svc.depends_on, list) else []
        for dep in deps:
            dependents.setdefault(dep, []).append(svc.service_name)

    # BFS to find all transitively affected services
    affected = set()
    queue = [service_name]
    while queue:
        current = queue.pop(0)
        for dependent in dependents.get(current, []):
            if dependent not in affected:
                affected.add(dependent)
                queue.append(dependent)

    return {
        "service": service_name,
        "directly_affected": dependents.get(service_name, []),
        "transitively_affected": sorted(affected),
        "total_impact": len(affected),
    }


def _to_response(e: ServiceMapEntry) -> ServiceMapResponse:
    return ServiceMapResponse(
        id=str(e.id),
        service_name=e.service_name,
        depends_on=e.depends_on if isinstance(e.depends_on, list) else [],
        team=e.team,
        slack_channel=e.slack_channel,
        metadata=e.metadata_,
        created_at=e.created_at.isoformat(),
        updated_at=e.updated_at.isoformat(),
    )
