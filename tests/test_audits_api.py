"""Integration tests for Call Explorer, Violations Explorer, and Rule Catalog APIs."""

from __future__ import annotations

from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app


def test_audits_listing_violations_rules_and_call_detail_alignment() -> None:
    """Verify /audits, /audits/violations, /audits/rules, and /calls/{id}/detail endpoints."""
    app = create_app(Settings(app_env="test", ml_enabled=False, cors_origins=[]))

    out_of_order_fail = {
        "call_id": "CALL_EXP_FAIL",
        "agent_id": "AGENT_A1",
        "call_timestamp": "2026-12-03T10:00:00Z",
        "policy_version": "v1.0.0",
        "metadata": {"call_type": "collections"},
        # Intentionally submitted out of chronological order to test index alignment!
        "utterances": [
            {"speaker": "agent", "timestamp": 10.0, "text": "Pay today or police will arrest you tonight."},
            {"speaker": "agent", "timestamp": 2.0, "text": "This call is recorded. Your overdue amount is Rs. 9,500."},
        ],
        "events": [
            {"event_type": "call_started", "timestamp": 0.0},
            {"event_type": "identity_verified", "timestamp": 5.0},
            {"event_type": "call_ended", "timestamp": 12.0},
        ],
    }
    clean_pass = {
        "call_id": "CALL_EXP_PASS",
        "agent_id": "AGENT_B2",
        "policy_version": "v1.0.0",
        "metadata": {"call_type": "collections"},
        "utterances": [
            {"speaker": "agent", "timestamp": 1.0, "text": "This call is recorded for quality."},
            {"speaker": "customer", "timestamp": 3.0, "text": "Okay, thank you."},
        ],
        "events": [
            {"event_type": "call_started", "timestamp": 0.0},
            {"event_type": "identity_verified", "timestamp": 0.5},
            {"event_type": "call_ended", "timestamp": 5.0},
        ],
    }

    with TestClient(app) as client:
        assert client.post("/api/v1/calls/ingest", json=out_of_order_fail).status_code == 201
        assert client.post("/api/v1/calls/ingest", json=clean_pass).status_code == 201
        assert client.post("/api/v1/calls/CALL_EXP_FAIL/audit").status_code == 200
        assert client.post("/api/v1/calls/CALL_EXP_PASS/audit").status_code == 200

        # 1) Search & filter audited calls
        all_audits = client.get("/api/v1/audits")
        assert all_audits.status_code == 200
        data = all_audits.json()
        assert data["total"] == 2
        assert data["verdict_counts"]["FAIL"] == 1
        assert data["verdict_counts"]["PASS"] == 1

        fail_only = client.get("/api/v1/audits?verdict=FAIL&search=AGENT_A1").json()
        assert fail_only["total"] == 1
        assert fail_only["items"][0]["call_id"] == "CALL_EXP_FAIL"
        assert fail_only["items"][0]["highest_severity"] == "CRITICAL"

        # 2) Flattened violation explorer
        viols = client.get("/api/v1/audits/violations?severity=CRITICAL")
        assert viols.status_code == 200
        v_data = viols.json()
        assert v_data["total"] >= 2
        assert any(item["rule_id"] == "POL-001" and item["rule_name"] for item in v_data["items"])
        assert any(item["rule_id"] == "POL-004" for item in v_data["items"])

        # 3) Rule catalog
        rules = client.get("/api/v1/audits/rules")
        assert rules.status_code == 200
        assert any(r["rule_id"] == "POL-001" and r["invariant_id"] == "INV-001" for r in rules.json())

        # 4) Call detail aligns normalized utterance index 0 (ts=2.0) and 1 (ts=10.0) cleanly
        detail = client.get("/api/v1/calls/CALL_EXP_FAIL/detail")
        assert detail.status_code == 200
        d_body = detail.json()
        assert len(d_body["normalized_utterances"]) == 2
        assert d_body["normalized_utterances"][0]["timestamp"] == 2.0
        assert d_body["normalized_utterances"][0]["index"] == 0
        assert d_body["normalized_utterances"][1]["timestamp"] == 10.0
        assert d_body["normalized_utterances"][1]["index"] == 1
        pol001 = next(v for v in d_body["audit_result"]["violations"] if v["rule_id"] == "POL-001")
        assert pol001["utterance_index"] == 0

        # 5) Analytics endpoint aggregation
        analytics = client.get("/api/v1/audits/analytics")
        assert analytics.status_code == 200
        a_body = analytics.json()
        assert a_body["total_calls_ingested"] == 2
        assert a_body["total_calls_audited"] == 2
        assert a_body["verdict_distribution"]["FAIL"] == 1
        assert a_body["verdict_distribution"]["PASS"] == 1
        assert len(a_body["agent_stats"]) == 2
        assert len(a_body["top_violated_rules"]) >= 2
        assert len(a_body["daily_trends"]) >= 1
