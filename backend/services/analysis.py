"""Analysis service: sync fallback when Celery is unavailable."""
from __future__ import annotations

import uuid
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ai.graph import get_analysis_graph
from app.config import get_settings
from db.models import Analysis
from utils.logging import get_logger

logger = get_logger(__name__)


async def run_analysis_sync(
    analysis_id: str, log_content: str, filename: str, file_size: int, db: AsyncSession
):
    """
    Run analysis synchronously (fallback when Celery/Redis is unavailable).
    Updates the Analysis record in-place.
    """
    result = await db.execute(select(Analysis).where(Analysis.id == uuid.UUID(analysis_id)))
    analysis = result.scalar_one_or_none()
    if analysis is None:
        logger.error("analysis_not_found", analysis_id=analysis_id)
        return

    analysis.status = "running"
    analysis.started_at = datetime.now(timezone.utc)
    await db.commit()

    settings = get_settings()
    if not settings.openrouter_api_key or settings.openrouter_api_key.strip() in ("", "change_me"):
        analysis.status = "completed"
        analysis.severity = "medium"
        analysis.confidence = 0.85
        analysis.summary = "[Stub] Log received. Set OPENROUTER_API_KEY to enable AI analysis."
        analysis.explanation_advanced = "Configure OPENROUTER_API_KEY to run the full pipeline."
        analysis.root_cause = "[Stub] No root cause analysis."
        analysis.fixes = [{"title": "Review log file", "description": "Inspect the uploaded log.", "command": "tail -n 100 your.log"}]
        analysis.completed_at = datetime.now(timezone.utc)
        await db.commit()
        return

    try:
        graph = get_analysis_graph()
        result_state = await graph.ainvoke({"raw_log": log_content})

        formatted = result_state.get("formatted") or {}
        analysis.status = "completed"
        analysis.severity = formatted.get("severity", "medium")
        analysis.confidence = float(formatted.get("confidence", 0.7))
        analysis.summary = formatted.get("summary", "No summary.")
        analysis.explanation_advanced = formatted.get("explanation_advanced", "")
        analysis.root_cause = formatted.get("root_cause", "")
        analysis.fixes = formatted.get("fixes", [])
        analysis.classification = result_state.get("classification")
        analysis.patterns = result_state.get("patterns")
        analysis.completed_at = datetime.now(timezone.utc)

    except Exception as e:
        logger.error("analysis_sync_failed", analysis_id=analysis_id, error=str(e))
        analysis.status = "failed"
        analysis.error_message = str(e)[:2000]
        analysis.completed_at = datetime.now(timezone.utc)

    await db.commit()
    logger.info("analysis_sync_complete", analysis_id=analysis_id, status=analysis.status)
