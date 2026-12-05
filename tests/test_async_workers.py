"""Tests for Phase 17 Redis connectivity, Celery worker tasks, retries, idempotency, and async APIs."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient

from app.core.config import Settings
from app.db import run_migrations
from app.engine.audit_pipeline import AuditPipeline
from app.main import create_app
from app.repositories import InMemoryAuditRepository, InMemoryCallRepository
from app.schemas import CallIngestRequest, CallStatus, Verdict
from app.services.ingestion_service import IngestionService
from app.services.job_service import AuditJobService
from app.workers import (
    InMemoryJobStore,
    JobStatus,
    RedisJobStore,
    TransientAuditError,
    WorkerRuntime,
    audit_call_task,
    check_redis_health,
    create_celery_app,
    worker_runtime_override,
)


class _FakePipeline:
    def __init__(self, client: "_FakeRedis") -> None:
        self._ops: list[tuple[str, tuple[Any, ...], dict[str, Any]]] = []
        self._client = client

    def set(self, key: str, value: str, ex: int | None = None) -> "_FakePipeline":
        self._ops.append(("set", (key, value), {"ex": ex}))
        return self

    def delete(self, key: str) -> "_FakePipeline":
        self._ops.append(("delete", (key,), {}))
        return self

    def zadd(self, key: str, mapping: dict[str, float]) -> "_FakePipeline":
        self._ops.append(("zadd", (key, mapping), {}))
        return self

    def execute(self) -> list[Any]:
        results = []
        for fn, args, kwargs in self._ops:
            results.append(getattr(self._client, fn)(*args, **kwargs))
        self._ops.clear()
        return results


class _FakeRedis:
    """Minimal synchronous Redis client mock supporting KV, ZSET, PING, and pipelines."""

    def __init__(self, *, fail_ping: bool = False) -> None:
        self.fail_ping = fail_ping
        self.kv: dict[str, str] = {}
        self.ttls: dict[str, int | None] = {}
        self.zsets: dict[str, dict[str, float]] = {}

    def ping(self) -> bool:
        if self.fail_ping:
            raise ConnectionError("Redis refused connection")
        return True

    def get(self, key: str) -> str | None:
        return self.kv.get(key)

    def set(self, key: str, value: str, ex: int | None = None) -> bool:
        self.kv[key] = value
        self.ttls[key] = ex
        return True

    def delete(self, key: str) -> int:
        return 1 if self.kv.pop(key, None) is not None else 0

    def zadd(self, key: str, mapping: dict[str, float]) -> int:
        bucket = self.zsets.setdefault(key, {})
        bucket.update(mapping)
        return len(mapping)

    def zrevrange(self, key: str, start: int, stop: int) -> list[str]:
        items = sorted(self.zsets.get(key, {}).items(), key=lambda kv: kv[1], reverse=True)
        keys = [k for k, _ in items]
        if stop == -1:
            return keys[start:]
        return keys[start : stop + 1]

    def pipeline(self) -> _FakePipeline:
        return _FakePipeline(self)


def _sample_violating_call(call_id: str = "CALL_ASYNC_1") -> dict[str, Any]:
    return {
        "call_id": call_id,
        "agent_id": "AGENT_ASYNC",
        "policy_version": "v1.0.0",
        "metadata": {"call_type": "collections"},
        "utterances": [
            {"speaker": "agent", "timestamp": 1.0, "text": "This call is recorded."},
            {"speaker": "agent", "timestamp": 3.0, "text": "Please share the 6-digit OTP on your phone."},
        ],
        "events": [
            {"event_type": "call_started", "timestamp": 0.0},
            {"event_type": "identity_verified", "timestamp": 0.5},
            {"event_type": "call_ended", "timestamp": 5.0},
        ],
    }


def test_celery_app_configuration_and_redis_health_check() -> None:
    """Verify Celery JSON/eager settings and Redis PING health check handling."""
    eager_app = create_celery_app(
        Settings(app_env="test", celery_task_always_eager=True, cors_origins=[])
    )
    assert eager_app.conf.task_always_eager is True
    assert eager_app.conf.broker_url == "memory://"
    assert eager_app.conf.task_acks_late is True
    assert eager_app.conf.task_serializer == "json"

    ok, err = check_redis_health("redis://localhost:6379/0", client=_FakeRedis())  # type: ignore[arg-type]
    assert ok is True
    assert err is None

    ok_down, err_down = check_redis_health(
        "redis://localhost:6379/0",
        client=_FakeRedis(fail_ping=True),  # type: ignore[arg-type]
    )
    assert ok_down is False
    assert err_down is not None and "ConnectionError" in err_down


def test_redis_job_store_lifecycle_active_dedup_and_dead_letter() -> None:
    """Verify RedisJobStore handles TTL snapshots, active lookup deduplication, and DLQ lists."""
    fake_redis = _FakeRedis()
    store = RedisJobStore(fake_redis, ttl_seconds=3600)

    from app.workers import AuditJobRecord

    queued = store.save(
        AuditJobRecord(job_id="JOB_1", call_id="C1", policy_version="v1.0.0", status=JobStatus.QUEUED)
    )
    assert fake_redis.ttls["vigil:job:JOB_1"] == 3600
    assert store.get_active_for_call("C1", "v1.0.0") is not None
    assert store.get_active_for_call("C1", "v1.0.0").job_id == queued.job_id  # type: ignore[union-attr]

    # Completing clears the active call index so finished calls aren't marked in-flight.
    store.save(
        queued.model_copy(
            update={"status": JobStatus.COMPLETED, "audit_id": "AUD_1", "verdict": Verdict.FAIL}
        )
    )
    assert store.get_active_for_call("C1", "v1.0.0") is None

    # Dead-lettered failed jobs appear in list_dead_letters().
    store.save(
        AuditJobRecord(
            job_id="JOB_DLQ",
            call_id="C2",
            policy_version="v1.0.0",
            status=JobStatus.FAILED,
            attempts=4,
            error_message="ConnectionError: down",
            dead_lettered=True,
        )
    )
    dlq_items, dlq_total = store.list_dead_letters()
    assert dlq_total == 1
    assert dlq_items[0].job_id == "JOB_DLQ"


def test_async_audit_endpoint_eager_sql_persistence_and_idempotency(tmp_path: Path) -> None:
    """Verify POST /calls/{id}/audit/async + GET /jobs/{id} with eager Celery and SQLite DB."""
    db_url = f"sqlite:///{(tmp_path / 'async_sql.db').as_posix()}"
    run_migrations(db_url)

    settings = Settings(
        app_env="test",
        storage_backend="database",
        database_url=db_url,
        celery_task_always_eager=True,
        ml_enabled=False,
        cors_origins=[],
    )
    app = create_app(settings)
    payload = _sample_violating_call("CALL_ASYNC_E2E")

    with TestClient(app) as client:
        assert client.post("/api/v1/calls/ingest", json=payload).status_code == 201

        submit = client.post("/api/v1/calls/CALL_ASYNC_E2E/audit/async")
        assert submit.status_code == 202
        body = submit.json()
        assert body["call_id"] == "CALL_ASYNC_E2E"
        assert body["status"] == "completed"
        assert body["verdict"] == "FAIL"
        assert body["duplicate_job"] is False
        assert body["audit_id"]

        job_lookup = client.get(f"/api/v1/jobs/{body['job_id']}")
        assert job_lookup.status_code == 200
        assert job_lookup.json()["verdict"] == "FAIL"

        # Submitting again without force=true is idempotent (SYS-004).
        dup_submit = client.post("/api/v1/calls/CALL_ASYNC_E2E/audit/async")
        assert dup_submit.status_code == 202
        assert dup_submit.json()["duplicate_job"] is True
        assert dup_submit.json()["audit_id"] == body["audit_id"]

        # Persisted call status and audit result are retrievable from SQL repositories.
        call_resp = client.get("/api/v1/calls/CALL_ASYNC_E2E")
        assert call_resp.status_code == 200
        assert call_resp.json()["status"] == CallStatus.COMPLETED.value

        audit_resp = client.get("/api/v1/calls/CALL_ASYNC_E2E/audit")
        assert audit_resp.status_code == 200
        assert audit_resp.json()["audit_id"] == body["audit_id"]


def test_celery_worker_transient_retry_then_succeeds() -> None:
    """Verify transient failure triggers Celery retry with attempt count tracking before success."""
    call_repo = InMemoryCallRepository()
    audit_repo = InMemoryAuditRepository()
    job_store = InMemoryJobStore()
    ingestor = IngestionService(call_repo)

    raw = _sample_violating_call("CALL_RETRY_OK")
    ingestor.ingest_call(CallIngestRequest.model_validate(raw), raw_payload=raw)

    real_pipeline = AuditPipeline(settings=Settings(app_env="test", ml_enabled=False, cors_origins=[]))

    class _FlakyOncePipeline:
        def __init__(self) -> None:
            self.calls = 0

        def audit_call(self, source: Any) -> Any:
            self.calls += 1
            if self.calls == 1:
                raise TransientAuditError("temporary DB pool saturation")
            return real_pipeline.audit_call(source)

    flaky_pipeline = _FlakyOncePipeline()
    runtime = WorkerRuntime(
        settings=Settings(
            app_env="test",
            celery_task_always_eager=True,
            celery_max_retries=2,
            celery_retry_backoff_seconds=1,
            ml_enabled=False,
            cors_origins=[],
        ),
        call_repository=call_repo,
        audit_repository=audit_repo,
        job_store=job_store,
        audit_pipeline=flaky_pipeline,  # type: ignore[arg-type]
    )

    with worker_runtime_override(runtime):
        res = audit_call_task.apply(
            args=["CALL_RETRY_OK", "v1.0.0"],
            kwargs={"job_id": "JOB_RETRY_OK"},
            task_id="JOB_RETRY_OK",
            throw=False,
        ).get()

    assert flaky_pipeline.calls == 2
    assert res["status"] == "completed"
    job = job_store.get("JOB_RETRY_OK")
    assert job is not None
    assert job.status == JobStatus.COMPLETED
    assert job.attempts == 2
    assert job.dead_lettered is False
    assert job.verdict == Verdict.FAIL


def test_celery_worker_exhausts_retries_and_dead_letters_failures() -> None:
    """Verify permanent/exhausted failures mark call FAILED and dead-letter the job safely."""
    call_repo = InMemoryCallRepository()
    audit_repo = InMemoryAuditRepository()
    job_store = InMemoryJobStore()
    ingestor = IngestionService(call_repo)

    raw = _sample_violating_call("CALL_RETRY_FAIL")
    ingestor.ingest_call(CallIngestRequest.model_validate(raw), raw_payload=raw)

    class _AlwaysFailPipeline:
        def __init__(self) -> None:
            self.calls = 0

        def audit_call(self, source: Any) -> Any:
            del source
            self.calls += 1
            raise ConnectionError("broker connection lost")

    failing_pipeline = _AlwaysFailPipeline()
    runtime = WorkerRuntime(
        settings=Settings(
            app_env="test",
            celery_task_always_eager=True,
            celery_max_retries=2,
            ml_enabled=False,
            cors_origins=[],
        ),
        call_repository=call_repo,
        audit_repository=audit_repo,
        job_store=job_store,
        audit_pipeline=failing_pipeline,  # type: ignore[arg-type]
    )

    with worker_runtime_override(runtime):
        res = audit_call_task.apply(
            args=["CALL_RETRY_FAIL", "v1.0.0"],
            kwargs={"job_id": "JOB_DEAD_1"},
            task_id="JOB_DEAD_1",
            throw=False,
        ).get()

        # Non-retryable missing call dead-letters on the very first attempt.
        missing_res = audit_call_task.apply(
            args=["CALL_MISSING", "v1.0.0"],
            kwargs={"job_id": "JOB_DEAD_MISSING"},
            task_id="JOB_DEAD_MISSING",
            throw=False,
        ).get()

    assert failing_pipeline.calls == 3  # 1 initial + 2 retries
    assert res["status"] == "failed"
    assert res["dead_lettered"] is True
    assert missing_res["status"] == "failed"

    dlq, dlq_total = job_store.list_dead_letters()
    assert dlq_total == 2
    assert {item.job_id for item in dlq} == {"JOB_DEAD_1", "JOB_DEAD_MISSING"}

    call_rec = call_repo.get("CALL_RETRY_FAIL")
    assert call_rec is not None
    assert call_rec.status == CallStatus.FAILED


def test_async_job_service_dedup_in_flight_and_queue_outage() -> None:
    """Verify AuditJobService deduplicates active queued jobs and reports 503 on queue outages."""
    call_repo = InMemoryCallRepository()
    audit_repo = InMemoryAuditRepository()
    job_store = InMemoryJobStore()
    ingestor = IngestionService(call_repo)
    raw = _sample_violating_call("CALL_INFLIGHT")
    ingestor.ingest_call(CallIngestRequest.model_validate(raw), raw_payload=raw)

    dispatched: list[str] = []
    svc = AuditJobService(
        settings=Settings(app_env="test", celery_task_always_eager=False, cors_origins=[]),
        call_repository=call_repo,
        audit_repository=audit_repo,
        job_store=job_store,
        task_dispatcher=lambda jid, cid, pv, force: dispatched.append(jid),
    )

    first, dup1 = svc.submit_audit_job("CALL_INFLIGHT")
    second, dup2 = svc.submit_audit_job("CALL_INFLIGHT")
    assert dup1 is False
    assert dup2 is True
    assert first.job_id == second.job_id
    assert len(dispatched) == 1

    app = create_app(Settings(app_env="test", celery_task_always_eager=False, cors_origins=[]))
    app.dependency_overrides = {}

    from app.core.exceptions import AuditEngineError
    import pytest

    failing_svc = AuditJobService(
        settings=Settings(app_env="test", celery_task_always_eager=False, cors_origins=[]),
        call_repository=call_repo,
        audit_repository=audit_repo,
        job_store=job_store,
        task_dispatcher=lambda *a: (_ for _ in ()).throw(ConnectionError("redis down")),
    )
    raw2 = _sample_violating_call("CALL_BROKER_DOWN")
    ingestor.ingest_call(CallIngestRequest.model_validate(raw2), raw_payload=raw2)
    with pytest.raises(AuditEngineError) as exc_info:
        failing_svc.submit_audit_job("CALL_BROKER_DOWN")
    assert exc_info.value.status_code == 503
    assert exc_info.value.error_code == "QUEUE_UNAVAILABLE"
