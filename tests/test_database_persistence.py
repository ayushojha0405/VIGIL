"""PostgreSQL/SQLAlchemy models, Alembic migrations, and SQL repository tests for Phase 16."""

from __future__ import annotations

import io
from pathlib import Path

from alembic import command
from fastapi.testclient import TestClient
from sqlalchemy import func, inspect, select
from sqlalchemy.dialects import postgresql
from sqlalchemy.schema import CreateTable

from app.core.config import Settings
from app.db import (
    AuditResultModel,
    Base,
    CallEventModel,
    CallModel,
    CallUtteranceModel,
    HumanReviewModel,
    SemanticPredictionModel,
    ViolationModel,
    create_db_engine,
    create_session_factory,
    downgrade_migrations,
    run_migrations,
)
from app.db.migrations_runner import _build_alembic_config
from app.engine import AuditPipeline
from app.main import create_app
from app.ml import SemanticAuditOutput
from app.repositories import SqlAuditRepository, SqlCallRepository
from app.schemas import (
    CallIngestRequest,
    CallStatus,
    HumanReviewRecord,
    SemanticLabel,
    SemanticPrediction,
    Verdict,
)
from app.services.ingestion_service import IngestionService


def _sample_call_dict(
    *,
    call_id: str = "CALL_DB_001",
    policy_version: str = "v1.0.0",
) -> dict:
    return {
        "call_id": call_id,
        "agent_id": "AGENT_DB_1",
        "customer_id": "CUST_99",
        "policy_version": policy_version,
        "metadata": {"call_type": "collections", "region": "IN-WEST"},
        "utterances": [
            {
                "speaker": "agent",
                "timestamp": "00:00:05",
                "text": "This call is recorded. Your loan amount is Rs. 4,00,000.",
            },
            {
                "speaker": "customer",
                "timestamp": "00:00:09",
                "text": "You have not verified my DOB yet.",
            },
        ],
        "events": [
            {"event_type": "call_started", "timestamp": "00:00:00"},
            {"event_type": "identity_verified", "timestamp": "00:00:15", "verified": True},
            {"event_type": "call_ended", "timestamp": "00:00:25"},
        ],
    }


class _StubSemanticService:
    def analyze_call(self, source):  # type: ignore[no-untyped-def]
        return SemanticAuditOutput(
            call_id=source.call_id,
            model_version="deberta-v3-base@epoch4",
            backend_used="deberta",
            inference_succeeded=True,
            requires_review=False,
            predictions=[
                SemanticPrediction(
                    utterance_index=0,
                    speaker="agent",
                    timestamp=5.0,
                    text="This call is recorded. Your loan amount is Rs. 4,00,000.",
                    predicted_label=SemanticLabel.PRIVACY_RISK,
                    confidence=0.93,
                    probabilities={"PRIVACY_RISK": 0.93, "SAFE": 0.07},
                    requires_review=False,
                )
            ],
            violations=[],
        )


def test_postgresql_ddl_compilation_and_alembic_offline_sql() -> None:
    """Verify PostgreSQL DDL uses JSONB, TIMESTAMPTZ, constraints, and Alembic offline SQL compiles."""
    pg_dialect = postgresql.dialect()
    compiled_ddl = "\n".join(
        str(CreateTable(table).compile(dialect=pg_dialect))
        for table in Base.metadata.sorted_tables
    )
    assert "JSONB" in compiled_ddl
    assert "TIMESTAMP WITH TIME ZONE" in compiled_ddl
    assert "uq_calls_call_policy" in compiled_ddl
    assert "uq_audit_results_call_policy" in compiled_ddl

    buf = io.StringIO()
    cfg = _build_alembic_config("postgresql+psycopg://vigil:vigil_dev_password@localhost:5432/vigil")
    cfg.output_buffer = buf  # type: ignore[attr-defined]
    command.upgrade(cfg, "head", sql=True)
    offline_sql = buf.getvalue()
    assert "CREATE TABLE calls" in offline_sql
    assert "CREATE TABLE audit_results" in offline_sql
    assert "CREATE TABLE violations" in offline_sql


def test_alembic_upgrade_downgrade_and_zero_schema_drift(tmp_path: Path) -> None:
    """Verify Alembic upgrade/downgrade cycle and zero metadata drift against ORM models."""
    db_url = f"sqlite:///{(tmp_path / 'migrated.db').as_posix()}"
    run_migrations(db_url)

    engine = create_db_engine(db_url)
    try:
        tables = set(inspect(engine).get_table_names())
        assert {
            "alembic_version",
            "calls",
            "call_utterances",
            "call_events",
            "audit_results",
            "violations",
            "event_issues",
            "semantic_predictions",
            "human_reviews",
        }.issubset(tables)
        command.check(_build_alembic_config(db_url))
    finally:
        engine.dispose()

    downgrade_migrations(db_url)
    engine_after = create_db_engine(db_url)
    try:
        remaining = set(inspect(engine_after).get_table_names())
        assert "calls" not in remaining
        assert "audit_results" not in remaining
    finally:
        engine_after.dispose()


def test_sql_call_repository_persists_transcripts_events_and_raw_payload(tmp_path: Path) -> None:
    """Verify SqlCallRepository stores utterances, events, raw_payload, and multi-policy uniqueness."""
    db_url = f"sqlite:///{(tmp_path / 'calls.db').as_posix()}"
    run_migrations(db_url)
    engine = create_db_engine(db_url)
    session_factory = create_session_factory(engine)

    try:
        repo = SqlCallRepository(session_factory)
        service = IngestionService(repo, default_policy_version="v1.0.0")

        raw_v1 = _sample_call_dict(call_id="CALL_SQL_1", policy_version="v1.0.0")
        saved_v1, resp_v1 = service.ingest_call(CallIngestRequest.model_validate(raw_v1), raw_payload=raw_v1)
        assert resp_v1.duplicate is False
        assert saved_v1.raw_payload["utterances"][0]["timestamp"] == "00:00:05"

        # Duplicate identical payload -> idempotent without extra rows.
        _, dup_resp = service.ingest_call(CallIngestRequest.model_validate(raw_v1), raw_payload=raw_v1)
        assert dup_resp.duplicate is True

        # Same call_id under policy v2.0.0 persists separately (SYS-003).
        raw_v2 = _sample_call_dict(call_id="CALL_SQL_1", policy_version="v2.0.0")
        service.ingest_call(CallIngestRequest.model_validate(raw_v2), raw_payload=raw_v2)

        fetched_v1 = repo.get("CALL_SQL_1", policy_version="v1.0.0")
        assert fetched_v1 is not None
        assert fetched_v1.raw_payload["utterances"][0]["timestamp"] == "00:00:05"
        assert len(fetched_v1.utterances) == 2
        assert len(fetched_v1.events) == 3

        items, total = repo.list_calls(agent_id="AGENT_DB_1", policy_version="v2.0.0")
        assert total == 1
        assert items[0].policy_version == "v2.0.0"

        with session_factory() as session:
            assert session.scalar(select(func.count(CallModel.id))) == 2
            assert session.scalar(select(func.count(CallUtteranceModel.id))) == 4
            assert session.scalar(select(func.count(CallEventModel.id))) == 6
    finally:
        engine.dispose()


def test_sql_audit_repository_persists_violations_versions_and_sys008_immutability(tmp_path: Path) -> None:
    """Verify SqlAuditRepository persists audit graphs, enforces SYS-004/008, and cascades cleanly."""
    db_url = f"sqlite:///{(tmp_path / 'audits.db').as_posix()}"
    run_migrations(db_url)
    engine = create_db_engine(db_url)
    session_factory = create_session_factory(engine)

    try:
        call_repo = SqlCallRepository(session_factory)
        audit_repo = SqlAuditRepository(session_factory)
        ingestor = IngestionService(call_repo)

        raw = _sample_call_dict(call_id="CALL_AUDIT_SQL")
        call_rec, _ = ingestor.ingest_call(CallIngestRequest.model_validate(raw), raw_payload=raw)

        pipeline = AuditPipeline(
            settings=Settings(app_env="test", ml_enabled=True, cors_origins=[]),
            semantic_service=_StubSemanticService(),  # type: ignore[arg-type]
        )
        computed = pipeline.audit_call(call_rec)
        persisted = audit_repo.save(computed)

        assert persisted.verdict == Verdict.FAIL
        assert persisted.original_machine_verdict == Verdict.FAIL
        assert persisted.policy_version == "v1.0.0"
        assert persisted.model_version == "deberta-v3-base@epoch4"
        assert len(persisted.violations) >= 1
        assert len(persisted.semantic_predictions) == 1

        # Upserting same (call_id, policy_version) updates cleanly with a single audit row (SYS-004).
        reviewed = persisted.model_copy(
            update={
                "verdict": Verdict.PASS,
                "human_reviews": [
                    HumanReviewRecord(
                        reviewer_id="REV_ALICE",
                        decision=Verdict.PASS,
                        comments="Verified offline KYC exception.",
                    )
                ],
            }
        )
        updated = audit_repo.save(reviewed)
        assert updated.verdict == Verdict.PASS
        # SYS-008: original_machine_verdict remains FAIL even after human override.
        assert updated.original_machine_verdict == Verdict.FAIL
        assert len(updated.human_reviews) == 1

        audits, total = audit_repo.list_audits(call_id="CALL_AUDIT_SQL")
        assert total == 1
        assert audits[0].audit_id == computed.audit_id

        with session_factory() as session:
            assert session.scalar(select(func.count(AuditResultModel.id))) == 1
            assert session.scalar(select(func.count(ViolationModel.id))) == len(persisted.violations)
            assert session.scalar(select(func.count(SemanticPredictionModel.id))) == 1
            assert session.scalar(select(func.count(HumanReviewModel.id))) == 1

            # Deleting parent CallModel cascades cleanly to audit_results and child tables.
            parent_call = session.scalar(select(CallModel).where(CallModel.call_id == "CALL_AUDIT_SQL"))
            assert parent_call is not None
            session.delete(parent_call)
            session.commit()

            assert session.scalar(select(func.count(AuditResultModel.id))) == 0
            assert session.scalar(select(func.count(ViolationModel.id))) == 0
    finally:
        engine.dispose()


def test_fastapi_database_storage_backend_persists_across_app_restarts(tmp_path: Path) -> None:
    """Verify FastAPI app configured with storage_backend='database' persists calls and audits."""
    db_url = f"sqlite:///{(tmp_path / 'fastapi_persist.db').as_posix()}"
    run_migrations(db_url)

    settings = Settings(
        app_env="test",
        storage_backend="database",
        database_url=db_url,
        database_auto_create=False,
        ml_enabled=False,
        cors_origins=[],
    )
    payload = _sample_call_dict(call_id="CALL_RESTART_1")

    app1 = create_app(settings)
    with TestClient(app1) as client1:
        db_health = client1.get("/api/v1/health/db")
        assert db_health.status_code == 200
        assert db_health.json()["storage_backend"] == "database"
        assert db_health.json()["database_connected"] is True

        assert client1.post("/api/v1/calls/ingest", json=payload).status_code == 201
        audit_resp = client1.post("/api/v1/calls/CALL_RESTART_1/audit")
        assert audit_resp.status_code == 200
        first_audit_id = audit_resp.json()["audit_id"]
        assert audit_resp.json()["verdict"] == "FAIL"

    # Spin up a fresh FastAPI app against the exact same database URL.
    app2 = create_app(settings)
    with TestClient(app2) as client2:
        call_resp = client2.get("/api/v1/calls/CALL_RESTART_1")
        assert call_resp.status_code == 200
        assert call_resp.json()["status"] == CallStatus.COMPLETED.value
        assert call_resp.json()["raw_payload"]["utterances"][0]["timestamp"] == "00:00:05"

        fetched_audit = client2.get("/api/v1/calls/CALL_RESTART_1/audit")
        assert fetched_audit.status_code == 200
        assert fetched_audit.json()["audit_id"] == first_audit_id
        assert fetched_audit.json()["policy_version"] == "v1.0.0"
        assert fetched_audit.json()["model_version"] == "deterministic-only"
