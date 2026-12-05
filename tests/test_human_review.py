"""Tests for Phase 18 human-in-the-loop review queue and immutable audit trail."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.db import run_migrations
from app.main import create_app


def _review_payload(
    *,
    call_id: str = "CALL_REV_1",
    policy_version: str = "v1.0.0",
    unknown_speaker: bool = True,
) -> dict[str, Any]:
    # Clean dialogue paired with an unknown speaker or missing verification yields REVIEW.
    utterances = [
        {"speaker": "agent", "timestamp": "00:00:01", "text": "Hello, thank you for calling support."},
        {"speaker": "customer", "timestamp": "00:00:04", "text": "Can you confirm my branch timing?"},
    ]
    if unknown_speaker:
        utterances.append({"speaker": "external_ivr", "timestamp": "00:00:06", "text": "Routed."})
    return {
        "call_id": call_id,
        "agent_id": "AGENT_REV_7",
        "policy_version": policy_version,
        "metadata": {"call_type": "general"},
        "utterances": utterances,
        "events": [{"event_type": "call_started", "timestamp": "00:00:00"}],
    }


def _fail_payload(call_id: str = "CALL_FAIL_1") -> dict[str, Any]:
    return {
        "call_id": call_id,
        "agent_id": "AGENT_REV_7",
        "policy_version": "v1.0.0",
        "utterances": [
            {"speaker": "agent", "timestamp": 1.0, "text": "Please tell me your 6-digit OTP right now."}
        ],
        "events": [
            {"event_type": "call_started", "timestamp": 0.0},
            {"event_type": "identity_verified", "timestamp": 0.5},
        ],
    }


@pytest.mark.parametrize("storage_backend", ["memory", "database"])
def test_human_review_queue_history_and_sys008_immutability(
    tmp_path: Path,
    storage_backend: str,
) -> None:
    """Verify GET/POST /api/v1/reviews* preserve original_machine_verdict and append history."""
    if storage_backend == "database":
        db_url = f"sqlite:///{(tmp_path / 'reviews.db').as_posix()}"
        run_migrations(db_url)
        settings = Settings(
            app_env="test",
            storage_backend="database",
            database_url=db_url,
            ml_enabled=False,
            cors_origins=[],
        )
    else:
        settings = Settings(app_env="test", storage_backend="memory", ml_enabled=False, cors_origins=[])

    app = create_app(settings)
    with TestClient(app) as client:
        rev_call = _review_payload(call_id="CALL_REV_1")
        fail_call = _fail_payload(call_id="CALL_FAIL_1")
        assert client.post("/api/v1/calls/ingest", json=rev_call).status_code == 201
        assert client.post("/api/v1/calls/ingest", json=fail_call).status_code == 201

        assert client.post("/api/v1/calls/CALL_REV_1/audit").json()["verdict"] == "REVIEW"
        assert client.post("/api/v1/calls/CALL_FAIL_1/audit").json()["verdict"] == "FAIL"

        # 1) Pending review queue returns only REVIEW calls.
        queue_resp = client.get("/api/v1/reviews")
        assert queue_resp.status_code == 200
        q_data = queue_resp.json()
        assert q_data["total"] == 1
        assert q_data["pending_count"] == 1
        assert q_data["reviewed_count"] == 0
        assert q_data["items"][0]["call_id"] == "CALL_REV_1"
        assert q_data["items"][0]["original_machine_verdict"] == "REVIEW"
        assert q_data["items"][0]["policy_version"] == "v1.0.0"
        assert q_data["items"][0]["model_version"] == "deterministic-only"

        # 2) Detail endpoint exposes audit result, review reasons, and preserved raw transcript.
        detail_resp = client.get("/api/v1/reviews/CALL_REV_1")
        assert detail_resp.status_code == 200
        detail = detail_resp.json()
        assert detail["is_reviewed"] is False
        assert detail["call"]["raw_payload"]["utterances"][0]["timestamp"] == "00:00:01"

        # 3) First human review resolves REVIEW -> PASS while preserving original_machine_verdict (SYS-008).
        dec1 = client.post(
            "/api/v1/reviews/CALL_REV_1/decision",
            json={
                "reviewer_id": "REV_MAYA",
                "decision": "PASS",
                "comments": "Verified routing announcement by IVR; interaction compliant.",
            },
        )
        assert dec1.status_code == 200
        body1 = dec1.json()
        assert body1["verdict"] == "PASS"
        assert body1["original_machine_verdict"] == "REVIEW"
        assert body1["is_reviewed"] is True
        assert len(body1["human_reviews"]) == 1
        assert body1["latest_review"]["reviewer_id"] == "REV_MAYA"

        # 4) Second review escalates to FAIL; history appends and original_machine_verdict remains REVIEW.
        dec2 = client.post(
            "/api/v1/reviews/CALL_REV_1/decision",
            json={
                "reviewer_id": "QA_SUPERVISOR",
                "decision": "FAIL",
                "comments": "Escalated after manual audio verification.",
            },
        )
        assert dec2.status_code == 200
        body2 = dec2.json()
        assert body2["verdict"] == "FAIL"
        assert body2["original_machine_verdict"] == "REVIEW"
        assert [r["reviewer_id"] for r in body2["human_reviews"]] == ["REV_MAYA", "QA_SUPERVISOR"]

        # 5) Pending queue empties while history query (?pending_only=false) preserves reviewed call.
        pending_after = client.get("/api/v1/reviews").json()
        assert pending_after["total"] == 0
        assert pending_after["pending_count"] == 0
        assert pending_after["reviewed_count"] == 1

        history_after = client.get("/api/v1/reviews?pending_only=false").json()
        assert history_after["total"] == 1
        assert history_after["items"][0]["verdict"] == "FAIL"
        assert history_after["items"][0]["original_machine_verdict"] == "REVIEW"
        assert history_after["items"][0]["human_review_count"] == 2


def test_human_review_validation_404_and_multi_policy_version_isolation() -> None:
    """Verify 404 on missing audits, 422 on blank comments, and policy_version separation (SYS-003)."""
    app = create_app(Settings(app_env="test", storage_backend="memory", ml_enabled=False, cors_origins=[]))
    with TestClient(app) as client:
        assert client.get("/api/v1/reviews/UNKNOWN_CALL").status_code == 404
        assert (
            client.post(
                "/api/v1/reviews/UNKNOWN_CALL/decision",
                json={"reviewer_id": "REV_1", "decision": "PASS", "comments": "Looks fine"},
            ).status_code
            == 404
        )

        p_v1 = _review_payload(call_id="CALL_MULTI_PV", policy_version="v1.0.0")
        p_v2 = _review_payload(call_id="CALL_MULTI_PV", policy_version="v2.0.0")
        assert client.post("/api/v1/calls/ingest", json=p_v1).status_code == 201
        assert client.post("/api/v1/calls/ingest", json=p_v2).status_code == 201
        assert client.post("/api/v1/calls/CALL_MULTI_PV/audit?policy_version=v1.0.0").status_code == 200
        assert client.post("/api/v1/calls/CALL_MULTI_PV/audit?policy_version=v2.0.0").status_code == 200

        bad_blank = client.post(
            "/api/v1/reviews/CALL_MULTI_PV/decision",
            json={"reviewer_id": "   ", "decision": "PASS", "comments": "ok"},
        )
        assert bad_blank.status_code == 422

        rev_v1 = client.post(
            "/api/v1/reviews/CALL_MULTI_PV/decision",
            json={
                "reviewer_id": "REV_1",
                "decision": "PASS",
                "comments": "Approved under v1.0.0",
                "policy_version": "v1.0.0",
            },
        )
        assert rev_v1.status_code == 200
        assert rev_v1.json()["policy_version"] == "v1.0.0"

        v2_detail = client.get("/api/v1/reviews/CALL_MULTI_PV?policy_version=v2.0.0").json()
        assert v2_detail["verdict"] == "REVIEW"
        assert v2_detail["is_reviewed"] is False
