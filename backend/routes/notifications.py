"""Notification channel management API."""
from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from auth.deps import get_current_user
from db.engine import get_db
from db.models import NotificationChannel, User
from notifications.slack import SlackNotifier
from notifications.email import EmailNotifier
from utils.audit import log_audit
from utils.logging import get_logger

router = APIRouter(prefix="/api/notifications", tags=["notifications"])
logger = get_logger(__name__)

NOTIFIER_MAP = {"slack": SlackNotifier, "email": EmailNotifier}


class CreateChannelRequest(BaseModel):
    channel_type: str = Field(description="slack or email")
    name: str = Field(min_length=1, max_length=255)
    config: dict = Field(description="Channel-specific config")
    severity_filter: list[str] | None = Field(
        default=None,
        description="Severities to alert on. None = all. e.g. ['critical', 'high']",
    )


class ChannelResponse(BaseModel):
    id: str
    channel_type: str
    name: str
    severity_filter: list[str] | None
    is_active: bool
    created_at: str


@router.post("", response_model=ChannelResponse, status_code=201)
async def create_channel(
    body: CreateChannelRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Add a notification channel (Slack webhook, email)."""
    if body.channel_type not in NOTIFIER_MAP:
        raise HTTPException(status_code=400, detail=f"Unsupported type. Use: {list(NOTIFIER_MAP.keys())}")

    channel = NotificationChannel(
        org_id=user.org_id,
        channel_type=body.channel_type,
        name=body.name,
        config=body.config,
        severity_filter=body.severity_filter,
    )
    db.add(channel)
    await db.flush()
    await log_audit(db, user, "create", "notification_channel", str(channel.id), {"type": body.channel_type})
    logger.info("notification_channel_created", id=str(channel.id), type=body.channel_type)
    return _to_response(channel)


@router.get("", response_model=list[ChannelResponse])
async def list_channels(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """List notification channels."""
    result = await db.execute(
        select(NotificationChannel)
        .where(NotificationChannel.org_id == user.org_id)
        .order_by(NotificationChannel.created_at.desc())
    )
    return [_to_response(c) for c in result.scalars().all()]


@router.delete("/{channel_id}", status_code=204)
async def delete_channel(
    channel_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Deactivate a notification channel."""
    try:
        cid = uuid.UUID(channel_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid ID")

    result = await db.execute(
        select(NotificationChannel).where(
            NotificationChannel.id == cid, NotificationChannel.org_id == user.org_id
        )
    )
    channel = result.scalar_one_or_none()
    if not channel:
        raise HTTPException(status_code=404, detail="Channel not found")
    channel.is_active = False


@router.post("/{channel_id}/test")
async def test_channel(
    channel_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Test a notification channel."""
    try:
        cid = uuid.UUID(channel_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid ID")

    result = await db.execute(
        select(NotificationChannel).where(
            NotificationChannel.id == cid, NotificationChannel.org_id == user.org_id
        )
    )
    channel = result.scalar_one_or_none()
    if not channel:
        raise HTTPException(status_code=404, detail="Channel not found")

    cls = NOTIFIER_MAP.get(channel.channel_type)
    if not cls:
        return {"success": False, "message": "Unknown channel type"}

    notifier = cls(channel.config or {})
    success = await notifier.test()
    return {"success": success, "message": "OK" if success else "Test failed"}


def _to_response(c: NotificationChannel) -> ChannelResponse:
    return ChannelResponse(
        id=str(c.id),
        channel_type=c.channel_type,
        name=c.name,
        severity_filter=c.severity_filter,
        is_active=c.is_active,
        created_at=c.created_at.isoformat(),
    )
