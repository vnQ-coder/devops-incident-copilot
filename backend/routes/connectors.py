"""Connector management API — CRUD for monitoring system connections with credential encryption."""
from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from auth.deps import get_current_user
from connectors.registry import get_connector, list_connector_types
from db.engine import get_db
from db.models import ConnectorConfig, User
from utils.crypto import encrypt_config, decrypt_config, mask_config
from utils.audit import log_audit
from utils.logging import get_logger

router = APIRouter(prefix="/api/connectors", tags=["connectors"])
logger = get_logger(__name__)


class CreateConnectorRequest(BaseModel):
    connector_type: str = Field(description="cloudwatch, datadog, or prometheus")
    name: str = Field(min_length=1, max_length=255)
    config: dict = Field(description="Connector-specific config (API keys, endpoints)")
    poll_interval_seconds: int = Field(default=60, ge=30, le=3600)
    enabled_metrics: list[str] | None = None
    log_queries: list[str] | None = None
    thresholds: dict | None = None


class UpdateConnectorRequest(BaseModel):
    name: str | None = None
    config: dict | None = None
    poll_interval_seconds: int | None = Field(default=None, ge=30, le=3600)
    is_active: bool | None = None
    enabled_metrics: list[str] | None = None
    log_queries: list[str] | None = None
    thresholds: dict | None = None


class ConnectorResponse(BaseModel):
    id: str
    connector_type: str
    name: str
    poll_interval_seconds: int
    is_active: bool
    enabled_metrics: list | None
    thresholds: dict | None
    config_masked: dict | None  # Masked config for display
    last_poll_at: str | None
    last_error: str | None
    created_at: str


class ConnectorTestResult(BaseModel):
    is_healthy: bool
    message: str


@router.get("/types")
async def get_connector_types():
    """List available connector types."""
    return list_connector_types()


@router.post("", response_model=ConnectorResponse, status_code=201)
async def create_connector(
    body: CreateConnectorRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Create a new connector for monitoring."""
    # Validate connector type with decrypted (plaintext) config
    try:
        connector = get_connector(body.connector_type, body.config)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

    errors = connector.validate_config()
    if errors:
        raise HTTPException(status_code=400, detail=f"Invalid config: {'; '.join(errors)}")

    # Encrypt sensitive fields before storing
    encrypted_config = encrypt_config(body.config)

    record = ConnectorConfig(
        org_id=user.org_id,
        connector_type=body.connector_type,
        name=body.name,
        config=encrypted_config,
        poll_interval_seconds=body.poll_interval_seconds,
        enabled_metrics=body.enabled_metrics,
        log_queries=body.log_queries,
        thresholds=body.thresholds,
    )
    db.add(record)
    await db.flush()

    await log_audit(db, user, "create", "connector", str(record.id), {"type": body.connector_type, "name": body.name})
    logger.info("connector_created", connector_id=str(record.id), type=body.connector_type)
    return _to_response(record)


@router.get("", response_model=list[ConnectorResponse])
async def list_connectors(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """List all connectors for the organization."""
    result = await db.execute(
        select(ConnectorConfig)
        .where(ConnectorConfig.org_id == user.org_id)
        .order_by(ConnectorConfig.created_at.desc())
    )
    return [_to_response(c) for c in result.scalars().all()]


@router.get("/{connector_id}", response_model=ConnectorResponse)
async def get_connector_detail(
    connector_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Get connector details."""
    record = await _get_connector_or_404(connector_id, user.org_id, db)
    return _to_response(record)


@router.patch("/{connector_id}", response_model=ConnectorResponse)
async def update_connector(
    connector_id: str,
    body: UpdateConnectorRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Update connector settings."""
    record = await _get_connector_or_404(connector_id, user.org_id, db)

    if body.name is not None:
        record.name = body.name
    if body.config is not None:
        record.config = encrypt_config(body.config)
    if body.poll_interval_seconds is not None:
        record.poll_interval_seconds = body.poll_interval_seconds
    if body.is_active is not None:
        record.is_active = body.is_active
    if body.enabled_metrics is not None:
        record.enabled_metrics = body.enabled_metrics
    if body.log_queries is not None:
        record.log_queries = body.log_queries
    if body.thresholds is not None:
        record.thresholds = body.thresholds

    await db.flush()
    await log_audit(db, user, "update", "connector", connector_id)
    return _to_response(record)


@router.delete("/{connector_id}", status_code=204)
async def delete_connector(
    connector_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Deactivate a connector."""
    record = await _get_connector_or_404(connector_id, user.org_id, db)
    record.is_active = False
    await db.flush()
    await log_audit(db, user, "delete", "connector", connector_id)


@router.post("/{connector_id}/test", response_model=ConnectorTestResult)
async def test_connector(
    connector_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Test connector connectivity."""
    record = await _get_connector_or_404(connector_id, user.org_id, db)

    try:
        # Decrypt config for actual use
        decrypted = decrypt_config(record.config or {})
        connector = get_connector(record.connector_type, decrypted)
        health = await connector.test_connection()
        return ConnectorTestResult(is_healthy=health.is_healthy, message=health.message)
    except Exception as e:
        return ConnectorTestResult(is_healthy=False, message=str(e))


async def _get_connector_or_404(connector_id: str, org_id: uuid.UUID, db: AsyncSession) -> ConnectorConfig:
    try:
        cid = uuid.UUID(connector_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid ID")

    result = await db.execute(
        select(ConnectorConfig).where(ConnectorConfig.id == cid, ConnectorConfig.org_id == org_id)
    )
    record = result.scalar_one_or_none()
    if record is None:
        raise HTTPException(status_code=404, detail="Connector not found")
    return record


def _to_response(c: ConnectorConfig) -> ConnectorResponse:
    return ConnectorResponse(
        id=str(c.id),
        connector_type=c.connector_type,
        name=c.name,
        poll_interval_seconds=c.poll_interval_seconds,
        is_active=c.is_active,
        enabled_metrics=c.enabled_metrics,
        thresholds=c.thresholds,
        config_masked=mask_config(c.config) if c.config else None,
        last_poll_at=c.last_poll_at.isoformat() if c.last_poll_at else None,
        last_error=c.last_error,
        created_at=c.created_at.isoformat(),
    )
