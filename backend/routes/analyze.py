"""POST /api/analyze: async job dispatch, GET status/SSE, and analysis history."""
from __future__ import annotations

import asyncio
import uuid

import structlog.contextvars
from fastapi import APIRouter, Depends, File, Query, Request, UploadFile
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession
from sse_starlette.sse import EventSourceResponse

from app.config import get_settings
from auth.deps import get_current_user, get_optional_user
from db.engine import get_db
from db.models import Analysis, User
from models.request_response import AnalysisResponse, AnalysisMetadata, ErrorResponse, FixItem
from utils.logging import get_logger
from utils.security import (
    validate_file_extension,
    validate_file_size,
    read_upload_safe,
    sanitize_log_content,
)

router = APIRouter(prefix="/api", tags=["analyze"])
logger = get_logger(__name__)


# --- Response schemas ---

class JobCreatedResponse(BaseModel):
    id: str
    status: str
    message: str


class AnalysisStatusResponse(BaseModel):
    id: str
    status: str  # pending, running, completed, failed
    current_step: str | None = None
    severity: str | None = None
    confidence: float | None = None
    summary: str | None = None
    explanation_advanced: str | None = None
    root_cause: str | None = None
    fixes: list[dict] | None = None
    error_message: str | None = None
    filename: str
    file_size: int
    created_at: str
    completed_at: str | None = None


class AnalysisListItem(BaseModel):
    id: str
    status: str
    severity: str | None
    confidence: float | None
    summary: str | None
    filename: str
    file_size: int
    created_at: str
    completed_at: str | None


class AnalysisListResponse(BaseModel):
    items: list[AnalysisListItem]
    total: int
    page: int
    page_size: int


# --- Routes ---

@router.post(
    "/analyze",
    response_model=JobCreatedResponse,
    status_code=202,
    responses={
        400: {"model": ErrorResponse, "description": "Validation error"},
        413: {"model": ErrorResponse, "description": "File too large"},
        500: {"model": ErrorResponse, "description": "Internal error"},
    },
)
async def analyze(
    request: Request,
    file: UploadFile = File(..., alias="file"),
    user: User | None = Depends(get_optional_user),
    db: AsyncSession = Depends(get_db),
) -> JobCreatedResponse | JSONResponse:
    """
    Upload a log file and start async analysis.
    Returns a job ID immediately; poll GET /api/analysis/{id} or connect to SSE for results.
    Auth is optional — unauthenticated requests use a default org.
    """
    request_id = request.headers.get("x-request-id") or str(uuid.uuid4())
    structlog.contextvars.bind_contextvars(request_id=request_id)
    log = logger.bind(request_id=request_id)

    try:
        log.info("analyze_phase", phase="request_received", filename=file.filename or "unknown")
        settings = get_settings()

        # Validate extension
        if not file.filename:
            return JSONResponse(
                status_code=400,
                content=ErrorResponse(code="VALIDATION_ERROR", message="Filename is required").model_dump(),
            )
        try:
            validate_file_extension(file.filename, settings.allowed_extensions_list)
        except ValueError as e:
            return JSONResponse(
                status_code=400,
                content=ErrorResponse(code="VALIDATION_ERROR", message=str(e)).model_dump(),
            )

        # Read and check size
        try:
            content = await read_upload_safe(file, settings.max_upload_bytes)
        except ValueError as e:
            return JSONResponse(
                status_code=413,
                content=ErrorResponse(code="VALIDATION_ERROR", message=str(e)).model_dump(),
            )

        size = len(content)
        try:
            validate_file_size(size, settings.max_upload_bytes)
        except ValueError as e:
            return JSONResponse(
                status_code=413,
                content=ErrorResponse(code="VALIDATION_ERROR", message=str(e)).model_dump(),
            )

        # Decode and sanitize
        try:
            log_content = content.decode("utf-8", errors="replace")
        except Exception:
            return JSONResponse(
                status_code=400,
                content=ErrorResponse(code="VALIDATION_ERROR", message="File could not be decoded as text.").model_dump(),
            )
        log_content = sanitize_log_content(log_content)

        # Create analysis record
        analysis = Analysis(
            org_id=user.org_id if user else uuid.UUID("00000000-0000-0000-0000-000000000000"),
            user_id=user.id if user else None,
            filename=file.filename or "unknown",
            file_size=size,
            status="pending",
        )
        db.add(analysis)
        await db.flush()
        analysis_id = str(analysis.id)

        log.info("analyze_phase", phase="job_created", analysis_id=analysis_id)

        # Dispatch to Celery
        try:
            from workers.tasks import run_analysis_task
            run_analysis_task.delay(analysis_id, log_content, file.filename or "unknown", size)
            log.info("analyze_phase", phase="job_dispatched", analysis_id=analysis_id)
        except Exception as e:
            # If Celery/Redis is down, run synchronously as fallback
            log.warning("celery_dispatch_failed", error=str(e), fallback="sync")
            from services.analysis import run_analysis_sync
            await run_analysis_sync(analysis_id, log_content, file.filename or "unknown", size, db)

        return JobCreatedResponse(id=analysis_id, status="pending", message="Analysis started")

    except Exception as e:
        log.exception("analyze_internal_error", error=str(e))
        return JSONResponse(
            status_code=500,
            content=ErrorResponse(code="INTERNAL", message="An internal error occurred.").model_dump(),
        )
    finally:
        structlog.contextvars.clear_contextvars()


@router.get("/analysis/{analysis_id}", response_model=AnalysisStatusResponse)
async def get_analysis(
    analysis_id: str,
    user: User | None = Depends(get_optional_user),
    db: AsyncSession = Depends(get_db),
):
    """Get analysis status and results."""
    try:
        aid = uuid.UUID(analysis_id)
    except ValueError:
        return JSONResponse(status_code=400, content={"error": True, "code": "VALIDATION_ERROR", "message": "Invalid ID"})

    result = await db.execute(select(Analysis).where(Analysis.id == aid))
    analysis = result.scalar_one_or_none()
    if analysis is None:
        return JSONResponse(status_code=404, content={"error": True, "code": "VALIDATION_ERROR", "message": "Not found"})

    return AnalysisStatusResponse(
        id=str(analysis.id),
        status=analysis.status,
        current_step=analysis.current_step,
        severity=analysis.severity,
        confidence=analysis.confidence,
        summary=analysis.summary,
        explanation_advanced=analysis.explanation_advanced,
        root_cause=analysis.root_cause,
        fixes=analysis.fixes,
        error_message=analysis.error_message,
        filename=analysis.filename,
        file_size=analysis.file_size,
        created_at=analysis.created_at.isoformat(),
        completed_at=analysis.completed_at.isoformat() if analysis.completed_at else None,
    )


@router.get("/analysis/{analysis_id}/stream")
async def stream_analysis(
    analysis_id: str,
    request: Request,
    user: User | None = Depends(get_optional_user),
    db: AsyncSession = Depends(get_db),
):
    """SSE endpoint: stream analysis progress in real-time."""
    try:
        aid = uuid.UUID(analysis_id)
    except ValueError:
        return JSONResponse(status_code=400, content={"error": True, "message": "Invalid ID"})

    # Verify analysis exists
    result = await db.execute(select(Analysis).where(Analysis.id == aid))
    analysis = result.scalar_one_or_none()
    if analysis is None:
        return JSONResponse(status_code=404, content={"error": True, "message": "Not found"})

    async def event_generator():
        import redis.asyncio as aioredis

        settings = get_settings()
        r = aioredis.from_url(settings.redis_url)
        pubsub = r.pubsub()
        channel = f"analysis:{analysis_id}"
        await pubsub.subscribe(channel)

        try:
            # Send current status first
            yield {"event": "status", "data": analysis.status}

            if analysis.status in ("completed", "failed"):
                yield {"event": analysis.status, "data": analysis.status}
                return

            # Listen for updates
            timeout_count = 0
            while timeout_count < 60:  # Max 5 min (60 * 5s)
                if await request.is_disconnected():
                    break

                message = await pubsub.get_message(ignore_subscribe_messages=True, timeout=5.0)
                if message and message["type"] == "message":
                    step = message["data"].decode() if isinstance(message["data"], bytes) else str(message["data"])
                    yield {"event": "step", "data": step}

                    if step in ("completed", "failed"):
                        break
                else:
                    timeout_count += 1
                    yield {"event": "ping", "data": "keepalive"}

        finally:
            await pubsub.unsubscribe(channel)
            await r.aclose()

    return EventSourceResponse(event_generator())


@router.get("/analyses", response_model=AnalysisListResponse)
async def list_analyses(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """List analyses for the current user's organization."""
    offset = (page - 1) * page_size

    # Count total
    count_result = await db.execute(
        select(func.count()).select_from(Analysis).where(Analysis.org_id == user.org_id)
    )
    total = count_result.scalar() or 0

    # Get page
    result = await db.execute(
        select(Analysis)
        .where(Analysis.org_id == user.org_id)
        .order_by(Analysis.created_at.desc())
        .offset(offset)
        .limit(page_size)
    )
    analyses = result.scalars().all()

    return AnalysisListResponse(
        items=[
            AnalysisListItem(
                id=str(a.id),
                status=a.status,
                severity=a.severity,
                confidence=a.confidence,
                summary=a.summary[:200] if a.summary else None,
                filename=a.filename,
                file_size=a.file_size,
                created_at=a.created_at.isoformat(),
                completed_at=a.completed_at.isoformat() if a.completed_at else None,
            )
            for a in analyses
        ],
        total=total,
        page=page,
        page_size=page_size,
    )
