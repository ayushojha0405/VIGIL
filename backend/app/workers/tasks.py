"""Celery audit worker tasks with idempotency, exponential-backoff retries, and dead-lettering."""

from __future__ import annotations

import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timezone
from threading import RLock
from typing import Any

from celery import Task
from celery.exceptions import MaxRetriesExceededError, Retry
from sqlalchemy.exc import OperationalError

from ..core.config import Settings, get_settings
from ..core.exceptions import NotFoundError
from ..core.logging import get_logger
from ..db.session import create_db_engine, create_session_factory, init_db
from ..engine.audit_pipeline import AuditPipeline
from ..repositories import (
    AuditRepository,
    CallRepository,
    InMemoryAuditRepository,
    InMemoryCallRepository,
    SqlAuditRepository,
    SqlCallRepository,
)
from ..schemas.call import CallStatus
from .celery_app import celery_app
from .job_store import AuditJobRecord, InMemoryJobStore, JobStatus, JobStore, RedisJobStore
from .redis_client import create_redis_client

logger = get_logger("workers.audit")

TRANSIENT_EXCEPTIONS: tuple[type[Exception], ...] = (
    ConnectionError,
    TimeoutError,
    OSError,
    OperationalError,
)


class TransientAuditError(Exception):
    """Explicit retryable runtime failure during worker audit execution."""


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


@dataclass
class WorkerRuntime:
    """Resolved dependencies used by Celery tasks inside workers or eager execution."""

    settings: Settings
    call_repository: CallRepository
    audit_repository: AuditRepository
    job_store: JobStore
    audit_pipeline: AuditPipeline


_RUNTIME_LOCK = RLock()
_OVERRIDE_RUNTIME: WorkerRuntime | None = None
_CACHED_DB_RUNTIMES: dict[tuple[str, str], WorkerRuntime] = {}


def configure_worker_runtime(runtime: WorkerRuntime | None) -> None:
    """Bind or clear an explicit WorkerRuntime (used for FastAPI eager mode and tests)."""
    global _OVERRIDE_RUNTIME
    with _RUNTIME_LOCK:
        _OVERRIDE_RUNTIME = runtime


@contextmanager
def worker_runtime_override(runtime: WorkerRuntime) -> Iterator[None]:
    """Temporarily bind an explicit WorkerRuntime and restore the prior state on exit."""
    global _OVERRIDE_RUNTIME
    with _RUNTIME_LOCK:
        previous = _OVERRIDE_RUNTIME
        _OVERRIDE_RUNTIME = runtime
    try:
        yield
    finally:
        with _RUNTIME_LOCK:
            _OVERRIDE_RUNTIME = previous


def _build_runtime(settings: Settings) -> WorkerRuntime:
    if settings.storage_backend == "database":
        engine = create_db_engine(
            settings.database_url,
            echo=settings.database_echo,
            pool_size=settings.database_pool_size,
            max_overflow=settings.database_max_overflow,
        )
        if settings.database_auto_create:
            init_db(engine)
        session_factory = create_session_factory(engine)
        call_repo: CallRepository = SqlCallRepository(session_factory)
        audit_repo: AuditRepository = SqlAuditRepository(session_factory)
    else:
        call_repo = InMemoryCallRepository()
        audit_repo = InMemoryAuditRepository()

    if settings.job_store_backend == "redis":
        redis_client = create_redis_client(settings.redis_url)
        job_store: JobStore = RedisJobStore(redis_client, ttl_seconds=settings.async_job_ttl_seconds)
    else:
        job_store = InMemoryJobStore()

    return WorkerRuntime(
        settings=settings,
        call_repository=call_repo,
        audit_repository=audit_repo,
        job_store=job_store,
        audit_pipeline=AuditPipeline(settings=settings),
    )


def get_worker_runtime(*, settings: Settings | None = None) -> WorkerRuntime:
    """Return active WorkerRuntime override or cached backend runtime for workers."""
    with _RUNTIME_LOCK:
        if _OVERRIDE_RUNTIME is not None:
            return _OVERRIDE_RUNTIME

        active = settings or get_settings()
        cache_key = (active.storage_backend, active.database_url)
        cached = _CACHED_DB_RUNTIMES.get(cache_key)
        if cached is not None:
            return cached

        created = _build_runtime(active)
        _CACHED_DB_RUNTIMES[cache_key] = created
        return created


def execute_audit_job(
    *,
    job_id: str,
    call_id: str,
    policy_version: str,
    force: bool = False,
    runtime: WorkerRuntime | None = None,
    attempt: int = 1,
) -> dict[str, Any]:
    """Execute one audit attempt with idempotency checks and status updates."""
    rt = runtime or get_worker_runtime()
    existing_job = rt.job_store.get(job_id) or AuditJobRecord(
        job_id=job_id,
        call_id=call_id,
        policy_version=policy_version,
        max_retries=rt.settings.celery_max_retries,
    )

    rt.job_store.save(
        existing_job.model_copy(
            update={
                "status": JobStatus.PROCESSING,
                "attempts": max(existing_job.attempts, attempt),
                "updated_at": _utcnow(),
            }
        )
    )

    # Idempotency guard (SYS-004): skip duplicate audit execution unless forced.
    if not force:
        existing_audit = rt.audit_repository.get(call_id, policy_version=policy_version)
        if existing_audit is not None:
            completed = existing_job.model_copy(
                update={
                    "status": JobStatus.COMPLETED,
                    "attempts": max(existing_job.attempts, attempt),
                    "audit_id": existing_audit.audit_id,
                    "verdict": existing_audit.verdict,
                    "error_message": None,
                    "dead_lettered": False,
                    "updated_at": _utcnow(),
                    "completed_at": _utcnow(),
                }
            )
            rt.job_store.save(completed)
            return {
                "job_id": job_id,
                "call_id": call_id,
                "policy_version": policy_version,
                "status": JobStatus.COMPLETED.value,
                "audit_id": existing_audit.audit_id,
                "verdict": existing_audit.verdict.value,
                "idempotent_hit": True,
            }

    record = rt.call_repository.get(call_id, policy_version=policy_version)
    if record is None:
        raise NotFoundError(
            f"Call '{call_id}' under policy '{policy_version}' not found for async audit.",
            details={"call_id": call_id, "policy_version": policy_version},
        )

    rt.call_repository.save(record.model_copy(update={"status": CallStatus.PROCESSING}))

    result = rt.audit_pipeline.audit_call(record)
    saved_audit = rt.audit_repository.save(result)
    rt.call_repository.save(record.model_copy(update={"status": CallStatus.COMPLETED}))

    completed = existing_job.model_copy(
        update={
            "status": JobStatus.COMPLETED,
            "attempts": max(existing_job.attempts, attempt),
            "audit_id": saved_audit.audit_id,
            "verdict": saved_audit.verdict,
            "error_message": None,
            "dead_lettered": False,
            "updated_at": _utcnow(),
            "completed_at": _utcnow(),
        }
    )
    rt.job_store.save(completed)
    return {
        "job_id": job_id,
        "call_id": call_id,
        "policy_version": policy_version,
        "status": JobStatus.COMPLETED.value,
        "audit_id": saved_audit.audit_id,
        "verdict": saved_audit.verdict.value,
        "idempotent_hit": False,
    }


def _mark_job_failed(
    rt: WorkerRuntime,
    *,
    job_id: str,
    call_id: str,
    policy_version: str,
    attempts: int,
    error_message: str,
) -> dict[str, Any]:
    existing_job = rt.job_store.get(job_id) or AuditJobRecord(
        job_id=job_id,
        call_id=call_id,
        policy_version=policy_version,
        max_retries=rt.settings.celery_max_retries,
    )
    failed_record = existing_job.model_copy(
        update={
            "status": JobStatus.FAILED,
            "attempts": max(existing_job.attempts, attempts),
            "error_message": error_message,
            "dead_lettered": True,
            "updated_at": _utcnow(),
            "completed_at": _utcnow(),
        }
    )
    rt.job_store.save(failed_record)

    call_record = rt.call_repository.get(call_id, policy_version=policy_version)
    if call_record is not None and call_record.status != CallStatus.COMPLETED:
        rt.call_repository.save(call_record.model_copy(update={"status": CallStatus.FAILED}))

    logger.error(
        "Async audit job dead-lettered after terminal failure",
        extra={
            "job_id": job_id,
            "call_id": call_id,
            "policy_version": policy_version,
            "attempts": failed_record.attempts,
            "error": error_message,
        },
    )
    return {
        "job_id": job_id,
        "call_id": call_id,
        "policy_version": policy_version,
        "status": JobStatus.FAILED.value,
        "dead_lettered": True,
        "error_message": error_message,
    }


@celery_app.task(
    bind=True,
    name="vigil.audit_call",
    acks_late=True,
)
def audit_call_task(
    self: Task,
    call_id: str,
    policy_version: str = "v1.0.0",
    *,
    job_id: str | None = None,
    force: bool = False,
) -> dict[str, Any]:
    """Celery task orchestrating asynchronous compliance auditing with retries and DLQ."""
    resolved_job_id = job_id or getattr(self.request, "id", None) or f"JOB_{uuid.uuid4().hex[:12]}"
    attempt = int(getattr(self.request, "retries", 0)) + 1
    rt = get_worker_runtime()
    max_retries = max(0, int(rt.settings.celery_max_retries))

    try:
        return execute_audit_job(
            job_id=resolved_job_id,
            call_id=call_id,
            policy_version=policy_version,
            force=force,
            runtime=rt,
            attempt=attempt,
        )
    except Retry:
        raise
    except (TransientAuditError, *TRANSIENT_EXCEPTIONS) as exc:
        current_retries = int(getattr(self.request, "retries", 0))
        if current_retries < max_retries:
            backoff_base = max(0, int(rt.settings.celery_retry_backoff_seconds))
            countdown = (
                0
                if (getattr(self.request, "is_eager", False) or rt.settings.celery_task_always_eager)
                else backoff_base * (2**current_retries)
            )
            existing_job = rt.job_store.get(resolved_job_id) or AuditJobRecord(
                job_id=resolved_job_id,
                call_id=call_id,
                policy_version=policy_version,
                max_retries=max_retries,
            )
            rt.job_store.save(
                existing_job.model_copy(
                    update={
                        "status": JobStatus.RETRYING,
                        "attempts": attempt,
                        "error_message": f"{type(exc).__name__}: {exc}",
                        "updated_at": _utcnow(),
                    }
                )
            )
            logger.warning(
                "Transient audit failure; scheduling retry",
                extra={
                    "job_id": resolved_job_id,
                    "call_id": call_id,
                    "attempt": attempt,
                    "max_retries": max_retries,
                    "countdown": countdown,
                    "error": str(exc),
                },
            )
            try:
                raise self.retry(exc=exc, countdown=countdown, max_retries=max_retries)
            except MaxRetriesExceededError:
                pass

        return _mark_job_failed(
            rt,
            job_id=resolved_job_id,
            call_id=call_id,
            policy_version=policy_version,
            attempts=attempt,
            error_message=f"{type(exc).__name__}: {exc}",
        )
    except Exception as exc:
        return _mark_job_failed(
            rt,
            job_id=resolved_job_id,
            call_id=call_id,
            policy_version=policy_version,
            attempts=attempt,
            error_message=f"{type(exc).__name__}: {exc}",
        )
