"""Background audit job status tracking, idempotent lookup, and failed-job dead-lettering."""

from __future__ import annotations

from datetime import datetime, timezone
from enum import StrEnum
from threading import RLock
from typing import Any, Protocol

from pydantic import BaseModel, Field

from ..schemas.audit_result import Verdict


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class JobStatus(StrEnum):
    """Lifecycle states of an asynchronous compliance audit job."""

    PENDING = "pending"
    QUEUED = "queued"
    PROCESSING = "processing"
    RETRYING = "retrying"
    COMPLETED = "completed"
    FAILED = "failed"


_ACTIVE_JOB_STATES = frozenset(
    {
        JobStatus.PENDING,
        JobStatus.QUEUED,
        JobStatus.PROCESSING,
        JobStatus.RETRYING,
    }
)


class AuditJobRecord(BaseModel):
    """Persistent or cached status snapshot for an asynchronous call audit job."""

    job_id: str
    call_id: str
    policy_version: str
    status: JobStatus = JobStatus.QUEUED
    attempts: int = Field(default=0, ge=0)
    max_retries: int = Field(default=3, ge=0)
    audit_id: str | None = None
    verdict: Verdict | None = None
    error_message: str | None = None
    dead_lettered: bool = False
    created_at: datetime = Field(default_factory=_utcnow)
    updated_at: datetime = Field(default_factory=_utcnow)
    completed_at: datetime | None = None


class JobStore(Protocol):
    """Storage interface for tracking Celery/async audit jobs and failed dead-letters."""

    def get(self, job_id: str) -> AuditJobRecord | None:
        """Fetch job status record by job_id."""
        ...

    def get_active_for_call(self, call_id: str, policy_version: str) -> AuditJobRecord | None:
        """Return an in-flight active job for (call_id, policy_version) if one exists."""
        ...

    def save(self, record: AuditJobRecord) -> AuditJobRecord:
        """Save or update a job record and maintain call-job index & dead-letter queue."""
        ...

    def list_jobs(
        self,
        *,
        status: JobStatus | None = None,
        call_id: str | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> tuple[list[AuditJobRecord], int]:
        """List tracked jobs ordered newest first."""
        ...

    def list_dead_letters(self, *, limit: int = 50, offset: int = 0) -> tuple[list[AuditJobRecord], int]:
        """List terminally failed dead-lettered jobs."""
        ...


class InMemoryJobStore:
    """Thread-safe in-memory JobStore mirroring RedisJobStore semantics."""

    def __init__(self) -> None:
        self._lock = RLock()
        self._jobs: dict[str, AuditJobRecord] = {}
        self._order: list[str] = []
        self._call_index: dict[tuple[str, str], str] = {}
        self._dead_letters: list[str] = []

    def get(self, job_id: str) -> AuditJobRecord | None:
        with self._lock:
            rec = self._jobs.get(job_id)
            return rec.model_copy(deep=True) if rec else None

    def get_active_for_call(self, call_id: str, policy_version: str) -> AuditJobRecord | None:
        with self._lock:
            job_id = self._call_index.get((call_id, policy_version))
            if not job_id:
                return None
            rec = self._jobs.get(job_id)
            if rec is None or rec.status not in _ACTIVE_JOB_STATES:
                return None
            return rec.model_copy(deep=True)

    def save(self, record: AuditJobRecord) -> AuditJobRecord:
        stored = record.model_copy(deep=True)
        with self._lock:
            if stored.job_id not in self._jobs:
                self._order.append(stored.job_id)
            self._jobs[stored.job_id] = stored

            call_key = (stored.call_id, stored.policy_version)
            if stored.status in _ACTIVE_JOB_STATES:
                self._call_index[call_key] = stored.job_id
            elif self._call_index.get(call_key) == stored.job_id:
                self._call_index.pop(call_key, None)

            if stored.dead_lettered and stored.job_id not in self._dead_letters:
                self._dead_letters.append(stored.job_id)

        return stored.model_copy(deep=True)

    def list_jobs(
        self,
        *,
        status: JobStatus | None = None,
        call_id: str | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> tuple[list[AuditJobRecord], int]:
        with self._lock:
            matched: list[AuditJobRecord] = []
            for jid in reversed(self._order):
                rec = self._jobs[jid]
                if status is not None and rec.status != status:
                    continue
                if call_id is not None and rec.call_id != call_id:
                    continue
                matched.append(rec.model_copy(deep=True))
        return matched[offset : offset + limit], len(matched)

    def list_dead_letters(self, *, limit: int = 50, offset: int = 0) -> tuple[list[AuditJobRecord], int]:
        with self._lock:
            items = [
                self._jobs[jid].model_copy(deep=True)
                for jid in reversed(self._dead_letters)
                if jid in self._jobs
            ]
        return items[offset : offset + limit], len(items)


class RedisJobStore:
    """Redis-backed JobStore using JSON snapshots, TTL expiry, and dead-letter sets."""

    _JOB_PREFIX = "vigil:job:"
    _ACTIVE_PREFIX = "vigil:call_job:"
    _ORDER_KEY = "vigil:jobs:order"
    _DLQ_KEY = "vigil:jobs:dead_letter"

    def __init__(self, client: Any, *, ttl_seconds: int = 86400) -> None:
        self._client = client
        self._ttl_seconds = max(60, int(ttl_seconds))

    def _job_key(self, job_id: str) -> str:
        return f"{self._JOB_PREFIX}{job_id}"

    def _active_key(self, call_id: str, policy_version: str) -> str:
        return f"{self._ACTIVE_PREFIX}{call_id}:{policy_version}"

    def get(self, job_id: str) -> AuditJobRecord | None:
        raw = self._client.get(self._job_key(job_id))
        if raw is None:
            return None
        if isinstance(raw, bytes):
            raw = raw.decode("utf-8")
        return AuditJobRecord.model_validate_json(raw)

    def get_active_for_call(self, call_id: str, policy_version: str) -> AuditJobRecord | None:
        active_job_id = self._client.get(self._active_key(call_id, policy_version))
        if active_job_id is None:
            return None
        if isinstance(active_job_id, bytes):
            active_job_id = active_job_id.decode("utf-8")
        rec = self.get(str(active_job_id))
        if rec is None or rec.status not in _ACTIVE_JOB_STATES:
            return None
        return rec

    def save(self, record: AuditJobRecord) -> AuditJobRecord:
        stored = record.model_copy(deep=True)
        payload = stored.model_dump_json()
        score = stored.created_at.timestamp()

        pipe = self._client.pipeline()
        pipe.set(self._job_key(stored.job_id), payload, ex=self._ttl_seconds)
        pipe.zadd(self._ORDER_KEY, {stored.job_id: score})

        active_key = self._active_key(stored.call_id, stored.policy_version)
        if stored.status in _ACTIVE_JOB_STATES:
            pipe.set(active_key, stored.job_id, ex=self._ttl_seconds)
        else:
            existing_active = self._client.get(active_key)
            if isinstance(existing_active, bytes):
                existing_active = existing_active.decode("utf-8")
            if existing_active == stored.job_id:
                pipe.delete(active_key)

        if stored.dead_lettered:
            pipe.zadd(self._DLQ_KEY, {stored.job_id: stored.updated_at.timestamp()})

        pipe.execute()
        return stored.model_copy(deep=True)

    def list_jobs(
        self,
        *,
        status: JobStatus | None = None,
        call_id: str | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> tuple[list[AuditJobRecord], int]:
        raw_ids = self._client.zrevrange(self._ORDER_KEY, 0, -1)
        matched: list[AuditJobRecord] = []
        for raw_id in raw_ids:
            jid = raw_id.decode("utf-8") if isinstance(raw_id, bytes) else str(raw_id)
            rec = self.get(jid)
            if rec is None:
                continue
            if status is not None and rec.status != status:
                continue
            if call_id is not None and rec.call_id != call_id:
                continue
            matched.append(rec)
        return matched[offset : offset + limit], len(matched)

    def list_dead_letters(self, *, limit: int = 50, offset: int = 0) -> tuple[list[AuditJobRecord], int]:
        raw_ids = self._client.zrevrange(self._DLQ_KEY, 0, -1)
        items: list[AuditJobRecord] = []
        for raw_id in raw_ids:
            jid = raw_id.decode("utf-8") if isinstance(raw_id, bytes) else str(raw_id)
            rec = self.get(jid)
            if rec is not None:
                items.append(rec)
        return items[offset : offset + limit], len(items)
