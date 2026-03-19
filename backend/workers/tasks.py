"""Celery tasks for async log analysis."""
from __future__ import annotations

import asyncio
import uuid
from datetime import datetime, timezone

from workers.celery_app import celery_app
from utils.logging import get_logger

logger = get_logger(__name__)


def _run_async(coro):
    """Run an async coroutine from a sync Celery task."""
    try:
        loop = asyncio.get_event_loop()
        if loop.is_closed():
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)
    except RuntimeError:
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
    return loop.run_until_complete(coro)


async def _run_analysis_pipeline(analysis_id: str, log_content: str, filename: str, file_size: int):
    """Run the LangGraph pipeline and store results in the database."""
    from sqlalchemy import select
    from db.engine import get_session_factory
    from db.models import Analysis
    from ai.graph import get_analysis_graph
    from app.config import get_settings

    factory = get_session_factory()

    async with factory() as db:
        # Mark as running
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
            # Stub response
            analysis.status = "completed"
            analysis.severity = "medium"
            analysis.confidence = 0.85
            analysis.summary = "[Stub] Log received. Set OPENROUTER_API_KEY to enable AI analysis."
            analysis.explanation_advanced = "Configure OPENROUTER_API_KEY to run the full pipeline."
            analysis.root_cause = "[Stub] No root cause analysis."
            analysis.fixes = [{"title": "Review log file", "description": "Inspect the uploaded log.", "command": "tail -n 100 your.log"}]
            analysis.completed_at = datetime.now(timezone.utc)
            await db.commit()
            logger.info("analysis_stub_complete", analysis_id=analysis_id)
            return

        publish_status: str | None = None

        try:
            graph = get_analysis_graph()

            # Update step tracking via Redis pub/sub
            import redis as redis_lib
            r = redis_lib.Redis.from_url(settings.redis_url)
            channel = f"analysis:{analysis_id}"

            def publish_step(step: str):
                r.publish(channel, step)
                # Also update DB
                _run_async(_update_step(factory, analysis_id, step))

            # Run LangGraph pipeline
            result_state = await graph.ainvoke({"raw_log": log_content})

            # Extract results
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

            publish_status = "completed"
            r.close()

        except Exception as e:
            logger.error("analysis_pipeline_failed", analysis_id=analysis_id, error=str(e))
            analysis.status = "failed"
            analysis.error_message = str(e)[:2000]
            analysis.completed_at = datetime.now(timezone.utc)
            publish_status = "failed"

        await db.commit()

        # Publish completion *after* committing DB so the UI fetches consistent data.
        if publish_status:
            try:
                import redis as redis_lib

                r = redis_lib.Redis.from_url(settings.redis_url)
                r.publish(f"analysis:{analysis_id}", publish_status)
                r.close()
            except Exception:
                # If pub/sub fails, polling still works in the UI.
                pass

        # After analysis completes, dispatch post-analysis tasks (embedding + notifications)
        if analysis.status == "completed":
            try:
                from workers.connector_tasks import post_analysis_notify_task
                post_analysis_notify_task.delay(analysis_id)
                logger.info("post_analysis_task_dispatched", analysis_id=analysis_id)
            except Exception as e:
                logger.warning("post_analysis_dispatch_failed", error=str(e))

        logger.info("analysis_complete", analysis_id=analysis_id, status=analysis.status)


async def _update_step(factory, analysis_id: str, step: str):
    """Update the current_step in the database."""
    from sqlalchemy import select
    from db.models import Analysis

    async with factory() as db:
        result = await db.execute(select(Analysis).where(Analysis.id == uuid.UUID(analysis_id)))
        analysis = result.scalar_one_or_none()
        if analysis:
            analysis.current_step = step
            await db.commit()


@celery_app.task(name="workers.tasks.run_analysis_task", bind=True, max_retries=2)
def run_analysis_task(self, analysis_id: str, log_content: str, filename: str, file_size: int):
    """Celery task: run analysis pipeline asynchronously."""
    logger.info("celery_task_start", analysis_id=analysis_id, task_id=self.request.id)
    try:
        _run_async(_run_analysis_pipeline(analysis_id, log_content, filename, file_size))
    except Exception as e:
        logger.error("celery_task_failed", analysis_id=analysis_id, error=str(e))
        # Mark as failed in DB
        try:
            _run_async(_mark_failed(analysis_id, str(e)))
        except Exception:
            pass
        raise


async def _mark_failed(analysis_id: str, error: str):
    """Mark an analysis as failed in the database."""
    from sqlalchemy import select
    from db.engine import get_session_factory
    from db.models import Analysis

    factory = get_session_factory()
    async with factory() as db:
        result = await db.execute(select(Analysis).where(Analysis.id == uuid.UUID(analysis_id)))
        analysis = result.scalar_one_or_none()
        if analysis:
            analysis.status = "failed"
            analysis.error_message = error[:2000]
            analysis.completed_at = datetime.now(timezone.utc)
            await db.commit()
