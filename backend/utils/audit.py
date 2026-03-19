"""Audit logging — tracks all sensitive operations for compliance."""
from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from db.models import AuditLog, User
from utils.logging import get_logger

logger = get_logger(__name__)


async def log_audit(
    db: AsyncSession,
    user: User | None,
    action: str,
    resource_type: str,
    resource_id: str | None = None,
    details: dict[str, Any] | None = None,
    ip_address: str | None = None,
):
    """Record an audit log entry.

    Args:
        db: Database session.
        user: The user performing the action (None for system actions).
        action: What happened (create, update, delete, login, test, resolve, etc.)
        resource_type: What was acted on (connector, notification_channel, incident, etc.)
        resource_id: ID of the resource.
        details: Additional context.
        ip_address: Client IP address.
    """
    entry = AuditLog(
        org_id=user.org_id if user else uuid.UUID("00000000-0000-0000-0000-000000000000"),
        user_id=user.id if user else None,
        action=action,
        resource_type=resource_type,
        resource_id=resource_id,
        details=details,
        ip_address=ip_address,
    )
    db.add(entry)
    await db.flush()
    logger.info(
        "audit_log",
        action=action,
        resource_type=resource_type,
        resource_id=resource_id,
        user_id=str(user.id) if user else None,
    )
