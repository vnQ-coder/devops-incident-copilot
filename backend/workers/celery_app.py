"""Celery application configuration with beat schedule for connector polling."""
from __future__ import annotations

from celery import Celery

from app.config import get_settings

settings = get_settings()

celery_app = Celery(
    "devops_copilot",
    broker=settings.celery_broker_url,
    backend=settings.celery_result_backend,
)

celery_app.conf.update(
    task_serializer="json",
    result_serializer="json",
    accept_content=["json"],
    timezone="UTC",
    enable_utc=True,
    task_track_started=True,
    result_expires=3600,
    task_soft_time_limit=180,
    task_time_limit=300,
    worker_prefetch_multiplier=1,
    worker_max_tasks_per_child=50,
)

# Celery Beat schedule — periodic tasks
celery_app.conf.beat_schedule = {
    "poll-all-connectors": {
        "task": "workers.connector_tasks.poll_all_connectors_task",
        "schedule": 30.0,  # Every 30 seconds, check which connectors need polling
    },
}

celery_app.autodiscover_tasks(["workers"], related_name="tasks")
celery_app.autodiscover_tasks(["workers"], related_name="connector_tasks")
