"""Background audit job submission, idempotency, and status lookup service."""

from __future__ import annotations

import uuid
from collections.abc import Callable
from typing import Any

from pydantic import BaseModel, Field

from ..core.config import Settings
from ..core.exceptions import AuditEngineError, NotFoundError
from ..core.logging import get_logger
from ..engine.audit_pipeline import AuditPipeline
from ..repositories import AuditRepository, CallRepository
from ..schemas.call import CallStatus
from ..workers.job_store import AuditJobRecord, JobStatus, JobStore
from ..workers.tasks import WorkerRuntime, audit_call_task, worker_runtime_override

logger = get_logger("services.jobs")


class AuditJobSubmissionResponse(AuditJobRecord):
    """Response returned when submitting an asynchronous call audit job."""

    duplicate_job: bool = False
    message: str


class AuditJobListResponse(BaseModel):
    """Paginated list of tracked asynchronous audit jobs."""

    items: list[AuditJobRecord]
    total: int = Field(ge=0)
    limit: int = Field(ge=1)
    offset: int = Field(ge=0)


class AuditJobService:
    """Coordinates idempotent Celery audit job submission and status queries."""

    def __init__(
        self,
        *,
        settings: Settings,
        call_repository: CallRepository,
        audit_repository: AuditRepository,
        job_store: JobStore,
        audit_pipeline: AuditPipeline | None = None,
        task_dispatcher: Callable[[str, str, str, bool], Any] | None = None,
    ) -> None:
        self._settings = settings
        self._call_repository = call_repository
        self._audit_repository = audit_repository
        self._job_store = job_store
        self._audit_pipeline = audit_pipeline or AuditPipeline(settings=settings)
        self._task_dispatcher = task_dispatcher

    def submit_audit_job(
        self,
        call_id: str,
        *,
        policy_version: str | None = None,
        force: bool = False,
    ) -> tuple[AuditJobRecord, bool]:
        """Queue an async audit job or return existing audit/in-flight job idempotently."""
        record = self._call_repository.get(call_id, policy_version=policy_version)
        if record is None:
            raise NotFoundError(
                f"Call '{call_id}' not found.",
                details={"call_id": call_id, "policy_version": policy_version},
            )

        target_policy = record.policy_version

        if not force:
            existing_audit = self._audit_repository.get(record.call_id, policy_version=target_policy)
            if existing_audit is not None:
                job_snapshot = AuditJobRecord(
                    job_id=f"JOB_CACHED_{existing_audit.audit_id}",
                    call_id=record.call_id,
                    policy_version=target_policy,
                    status=JobStatus.COMPLETED,
                    attempts=0,
                    max_retries=self._settings.celery_max_retries,
                    audit_id=existing_audit.audit_id,
                    verdict=existing_audit.verdict,
                    created_at=existing_audit.audit_timestamp,
                    updated_at=existing_audit.audit_timestamp,
                    completed_at=existing_audit.audit_timestamp,
                )
                return job_snapshot, True

            active_job = self._job_store.get_active_for_call(record.call_id, target_policy)
            if active_job is not None:
                return active_job, True

        job_id = f"JOB_{uuid.uuid4().hex[:12]}"
        queued_job = self._job_store.save(
            AuditJobRecord(
                job_id=job_id,
                call_id=record.call_id,
                policy_version=target_policy,
                status=JobStatus.QUEUED,
                attempts=0,
                max_retries=self._settings.celery_max_retries,
            )
        )

        if record.status != CallStatus.COMPLETED:
            self._call_repository.save(record.model_copy(update={"status": CallStatus.QUEUED}))

        try:
            self._dispatch_task(job_id, record.call_id, target_policy, force)
        except Exception as exc:
            failed = self._job_store.save(
                queued_job.model_copy(
                    update={
                        "status": JobStatus.FAILED,
                        "dead_lettered": True,
                        "error_message": f"Failed to enqueue audit task ({type(exc).__name__}): {exc}",
                    }
                )
            )
            logger.error(
                "Failed to enqueue background audit job",
                extra={"job_id": job_id, "call_id": record.call_id, "error": str(exc)},
            )
            raise AuditEngineError(
                "Failed to enqueue background audit job.",
                status_code=503,
                error_code="QUEUE_UNAVAILABLE",
                details={"job_id": failed.job_id, "call_id": record.call_id},
            ) from exc

        latest = self._job_store.get(job_id) or queued_job
        return latest, False

    def _dispatch_task(self, job_id: str, call_id: str, policy_version: str, force: bool) -> None:
        if self._task_dispatcher is not None:
            self._task_dispatcher(job_id, call_id, policy_version, force)
            return

        if self._settings.celery_task_always_eager:
            eager_runtime = WorkerRuntime(
                settings=self._settings,
                call_repository=self._call_repository,
                audit_repository=self._audit_repository,
                job_store=self._job_store,
                audit_pipeline=self._audit_pipeline,
            )
            with worker_runtime_override(eager_runtime):
                audit_call_task.apply(
                    args=[call_id, policy_version],
                    kwargs={"job_id": job_id, "force": force},
                    task_id=job_id,
                    throw=False,
                )
            return

        audit_call_task.apply_async(
            args=[call_id, policy_version],
            kwargs={"job_id": job_id, "force": force},
            task_id=job_id,
        )

    def get_job(self, job_id: str) -> AuditJobRecord:
        """Retrieve job status record or raise NotFoundError."""
        found = self._job_store.get(job_id)
        if found is None:
            raise NotFoundError(
                f"Audit job '{job_id}' not found.",
                details={"job_id": job_id},
            )
        return found

    def list_jobs(
        self,
        *,
        status: JobStatus | None = None,
        call_id: str | None = None,
        dead_letter_only: bool = False,
        limit: int = 50,
        offset: int = 0,
    ) -> AuditJobListResponse:
        """Return paginated list of background audit jobs or dead-letter failures."""
        if dead_letter_only:
            items, total = self._job_store.list_dead_letters(limit=limit, offset=offset)
        else:
            items, total = self._job_store.list_jobs(
                status=status,
                call_id=call_id,
                limit=limit,
                offset=offset,
            )
        return AuditJobListResponse(items=items, total=total, limit=limit, offset=offset)
