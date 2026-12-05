"""Integration tests for Phase 6 transcript ingestion API endpoints."""

from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app


def _make_client() -> TestClient:
    app = create_app(Settings(app_env="test", cors_origins=[]))
    return TestClient(app)


def _sample_payload(call_id: str = "CALL_001", agent_id: str = "AGENT_01") -> dict:
    return {
        "call_id": call_id,
        "agent_id": agent_id,
        "utterances": [
            {
                "speaker": "agent",
                "timestamp": "00:00:05",
                "text": "Your loan amount is Rs. 5 lakh.",
            },
            {
                "speaker": "customer",
                "timestamp": "00:00:09",
                "text": "I have not verified my identity yet.",
            },
        ],
        "events": [
            {
                "event_type": "identity_verified",
                "timestamp": "00:00:15",
            }
        ],
    }


def test_ingest_and_retrieve_call_preserves_raw_payload() -> None:
    """Verify POST /api/v1/calls/ingest stores call and GET retrieves raw evidence."""
    payload = _sample_payload()
    with _make_client() as client:
        ingest_resp = client.post("/api/v1/calls/ingest", json=payload)
        assert ingest_resp.status_code == 201
        body = ingest_resp.json()
        assert body["call_id"] == "CALL_001"
        assert body["policy_version"] == "v1.0.0"
        assert body["status"] == "ingested"
        assert body["duplicate"] is False
        assert body["utterance_count"] == 2
        assert body["event_count"] == 1

        get_resp = client.get("/api/v1/calls/CALL_001")
        assert get_resp.status_code == 200
        record = get_resp.json()
        assert record["call_id"] == "CALL_001"
        assert record["utterances"][0]["timestamp"] == 5.0
        # Raw payload retains exact original timestamp formatting (SYS-005).
        assert record["raw_payload"]["utterances"][0]["timestamp"] == "00:00:05"
        assert record["payload_hash"]


def test_get_missing_call_returns_404() -> None:
    """Verify requesting an unknown call_id returns structured 404 JSON."""
    with _make_client() as client:
        resp = client.get("/api/v1/calls/DOES_NOT_EXIST")
        assert resp.status_code == 404
        assert resp.json()["error"]["code"] == "RESOURCE_NOT_FOUND"


def test_duplicate_call_submissions_idempotency_and_conflict() -> None:
    """Verify identical duplicates are idempotent (200) and conflicting edits return 409."""
    payload = _sample_payload()
    reordered_identical = {
        "events": payload["events"],
        "utterances": payload["utterances"],
        "agent_id": payload["agent_id"],
        "call_id": payload["call_id"],
    }

    with _make_client() as client:
        first = client.post("/api/v1/calls/ingest", json=payload)
        assert first.status_code == 201

        dup = client.post("/api/v1/calls/ingest", json=reordered_identical)
        assert dup.status_code == 200
        assert dup.json()["duplicate"] is True

        list_resp = client.get("/api/v1/calls")
        assert list_resp.status_code == 200
        assert list_resp.json()["total"] == 1

        # Conflicting content under same call_id + policy_version must be rejected.
        mutated = _sample_payload()
        mutated["utterances"][0]["text"] = "Altered transcript text."
        conflict = client.post("/api/v1/calls/ingest", json=mutated)
        assert conflict.status_code == 409
        assert conflict.json()["error"]["code"] == "DUPLICATE_RECORD"

        # Submitting under a new policy_version succeeds cleanly (SYS-003).
        mutated["policy_version"] = "v2.0.0"
        new_policy = client.post("/api/v1/calls/ingest", json=mutated)
        assert new_policy.status_code == 201
        assert new_policy.json()["policy_version"] == "v2.0.0"

        v2_record = client.get("/api/v1/calls/CALL_001", params={"policy_version": "v2.0.0"})
        assert v2_record.status_code == 200
        assert v2_record.json()["utterances"][0]["text"] == "Altered transcript text."


def test_ingest_rejects_malformed_requests_speakers_and_timestamps() -> None:
    """Verify invalid JSON, blank speakers, empty utterances, and bad timestamps return 422."""
    with _make_client() as client:
        # Malformed JSON syntax
        bad_json = client.post(
            "/api/v1/calls/ingest",
            content="{invalid json",
            headers={"Content-Type": "application/json"},
        )
        assert bad_json.status_code == 422
        assert bad_json.json()["error"]["code"] == "REQUEST_VALIDATION_ERROR"

        # Empty utterances
        empty_utts = _sample_payload()
        empty_utts["utterances"] = []
        assert client.post("/api/v1/calls/ingest", json=empty_utts).status_code == 422

        # Blank speaker
        blank_speaker = _sample_payload()
        blank_speaker["utterances"][0]["speaker"] = "   "
        assert client.post("/api/v1/calls/ingest", json=blank_speaker).status_code == 422

        # Invalid timestamp
        bad_ts = _sample_payload()
        bad_ts["utterances"][0]["timestamp"] = "00:75:00"
        assert client.post("/api/v1/calls/ingest", json=bad_ts).status_code == 422

        # Negative event timestamp
        neg_event_ts = _sample_payload()
        neg_event_ts["events"][0]["timestamp"] = -2.0
        assert client.post("/api/v1/calls/ingest", json=neg_event_ts).status_code == 422


def test_list_calls_filtering_and_pagination() -> None:
    """Verify GET /api/v1/calls supports agent_id, status, policy_version, limit, and offset."""
    with _make_client() as client:
        for idx, agent in enumerate(["AGENT_A", "AGENT_B", "AGENT_A"], start=1):
            payload = _sample_payload(call_id=f"CALL_{idx:03d}", agent_id=agent)
            if idx == 3:
                payload["policy_version"] = "v2.0.0"
            assert client.post("/api/v1/calls/ingest", json=payload).status_code == 201

        all_resp = client.get("/api/v1/calls")
        assert all_resp.status_code == 200
        assert all_resp.json()["total"] == 3
        # Most recently ingested first
        assert [c["call_id"] for c in all_resp.json()["items"]] == ["CALL_003", "CALL_002", "CALL_001"]

        agent_a = client.get("/api/v1/calls", params={"agent_id": "AGENT_A"})
        assert agent_a.status_code == 200
        assert agent_a.json()["total"] == 2

        policy_v2 = client.get("/api/v1/calls", params={"policy_version": "v2.0.0"})
        assert policy_v2.status_code == 200
        assert [c["call_id"] for c in policy_v2.json()["items"]] == ["CALL_003"]

        paged = client.get("/api/v1/calls", params={"limit": 1, "offset": 1})
        assert paged.status_code == 200
        assert paged.json()["total"] == 3
        assert len(paged.json()["items"]) == 1
        assert paged.json()["items"][0]["call_id"] == "CALL_002"
