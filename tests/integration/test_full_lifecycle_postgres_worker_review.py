"""Phase 22 end-to-end integration test across DB, async worker, Explorer APIs, and Review."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from app.core.config import Settings
from app.db import run_migrations
from app.main import create_app


def test_full_end_to_end_lifecycle_persistence_and_explorer_apis(tmp_path: Path) -> None:
    """Verify ingest -> async worker -> explorer/analytics -> review -> DB restart persistence."""
    db_url = f"sqlite:///{(tmp_path / 'lifecycle.db').as_posix()}"
    run_migrations(db_url)

    settings = Settings(
        app_env="test",
        storage_backend="database",
        database_url=db_url,
        celery_task_always_eager=True,
        ml_enabled=False,
        cors_origins=[],
    )

    fail_call = {
        "call_id": "CALL_LIFE_FAIL",
        "agent_id": "AGENT_LIFE_1",
        "call_timestamp": "2026-12-04T09:00:00Z",
        "metadata": {"call_type": "collections"},
        "utterances": [
            {"speaker": "agent", "timestamp": 1.0, "text": "This call is recorded. Share your OTP code."}
        ],
        "events": [
            {"event_type": "call_started", "timestamp": 0.0},
            {"event_type": "identity_verified", "timestamp": 0.5, "verified": True},
        ],
    }
    review_call = {
        "call_id": "CALL_LIFE_REV",
        "agent_id": "AGENT_LIFE_2",
        "call_timestamp": "2026-12-05T14:30:00Z",
        "metadata": {"call_type": "general"},
        "utterances": [
            {"speaker": "agent", "timestamp": 1.0, "text": "Good morning, how may I assist?"},
            {"speaker": "unknown_node", "timestamp": 2.0, "text": "Transfer handoff."},
        ],
        "events": [{"event_type": "call_started", "timestamp": 0.0}],
    }

    app1 = create_app(settings)
    with TestClient(app1) as client1:
        assert client1.post("/api/v1/calls/ingest", json=fail_call).status_code == 201
        assert client1.post("/api/v1/calls/ingest", json=review_call).status_code == 201

        job_fail = client1.post("/api/v1/calls/CALL_LIFE_FAIL/audit/async")
        assert job_fail.status_code == 202
        assert job_fail.json()["verdict"] == "FAIL"

        job_rev = client1.post("/api/v1/calls/CALL_LIFE_REV/audit/async")
        assert job_rev.status_code == 202
        assert job_rev.json()["verdict"] == "REVIEW"

        # Verify Call Explorer, Violations Explorer, Analytics, and Review Queue
        audits = client1.get("/api/v1/audits").json()
        assert audits["total"] == 2
        assert audits["verdict_counts"]["FAIL"] == 1
        assert audits["verdict_counts"]["REVIEW"] == 1

        analytics = client1.get("/api/v1/audits/analytics").json()
        assert analytics["total_calls_audited"] == 2
        assert analytics["pending_review_count"] == 1
        assert len(analytics["daily_trends"]) == 2

        rev_submit = client1.post(
            "/api/v1/reviews/CALL_LIFE_REV/decision",
            json={"reviewer_id": "REV_QA", "decision": "PASS", "comments": "Verified clean FAQ."},
        )
        assert rev_submit.status_code == 200
        assert rev_submit.json()["verdict"] == "PASS"
        assert rev_submit.json()["original_machine_verdict"] == "REVIEW"

    # Restart app pointing at the same SQL database and verify full persistence.
    app2 = create_app(settings)
    with TestClient(app2) as client2:
        detail = client2.get("/api/v1/calls/CALL_LIFE_FAIL/detail").json()
        assert detail["audit_result"]["verdict"] == "FAIL"
        assert detail["audit_result"]["violations"][0]["rule_id"] == "POL-002"

        rev_detail = client2.get("/api/v1/reviews/CALL_LIFE_REV").json()
        assert rev_detail["verdict"] == "PASS"
        assert rev_detail["original_machine_verdict"] == "REVIEW"
        assert len(rev_detail["human_reviews"]) == 1
