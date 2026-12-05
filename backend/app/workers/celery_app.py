"""Celery application factory configured for VIGIL asynchronous compliance auditing."""

from __future__ import annotations

from celery import Celery

from ..core.config import Settings, get_settings


def create_celery_app(settings: Settings | None = None) -> Celery:
    """Create and configure a Celery application bound to settings."""
    active = settings or get_settings()
    broker_url = "memory://" if active.celery_task_always_eager else active.celery_broker_url
    result_backend = (
        "cache+memory://" if active.celery_task_always_eager else active.celery_result_backend
    )

    app = Celery(
        "vigil",
        broker=broker_url,
        backend=result_backend,
        include=["app.workers.tasks"],
    )
    app.conf.update(
        task_serializer="json",
        result_serializer="json",
        accept_content=["json"],
        timezone="UTC",
        enable_utc=True,
        task_acks_late=True,
        task_reject_on_worker_lost=True,
        worker_prefetch_multiplier=1,
        task_track_started=True,
        task_always_eager=active.celery_task_always_eager,
        task_eager_propagates=active.celery_task_eager_propagates,
        broker_connection_retry_on_startup=True,
        result_expires=active.async_job_ttl_seconds,
        task_default_queue="vigil.audits",
    )
    return app


celery_app = create_celery_app()
