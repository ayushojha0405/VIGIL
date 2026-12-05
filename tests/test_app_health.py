"""Tests for Phase 4 FastAPI initialization, settings, logging, and error handling."""

import json
import logging

import pytest
from fastapi.testclient import TestClient
from pydantic import BaseModel, ValidationError

from app.core.config import Settings
from app.core.exceptions import NotFoundError
from app.core.logging import JsonFormatter, request_id_ctx
from app.main import app as direct_app
from app.main import create_app


def test_health_endpoints_return_expected_payload() -> None:
    """Verify both /health and /api/v1/health return exact expected metadata."""
    with TestClient(direct_app) as client:
        for path in ("/health", "/api/v1/health"):
            response = client.get(path)
            assert response.status_code == 200
            assert response.json() == {
                "status": "healthy",
                "application": "VIGIL",
                "version": "1.0.0",
            }
            assert response.headers.get("X-Request-ID")


def test_request_id_header_is_preserved_when_supplied() -> None:
    """Verify incoming X-Request-ID header is echoed on the response."""
    with TestClient(direct_app) as client:
        response = client.get("/api/v1/health", headers={"X-Request-ID": "trace-req-123"})
        assert response.status_code == 200
        assert response.headers["X-Request-ID"] == "trace-req-123"


def test_import_via_backend_namespace_matches() -> None:
    """Verify backend.app.main resolves cleanly alongside app.main."""
    from backend.app.main import app as namespaced_app

    with TestClient(namespaced_app) as client:
        response = client.get("/health")
        assert response.status_code == 200


def test_settings_validation_and_cors_parsing() -> None:
    """Verify Settings parses comma-separated CORS origins and validates thresholds."""
    settings = Settings(
        api_v1_prefix="api/v1/",
        log_level="debug",
        cors_origins="http://localhost:5173, https://vigil.example.com",
        ml_review_threshold=0.4,
        ml_confidence_threshold=0.8,
    )
    assert settings.api_v1_prefix == "/api/v1"
    assert settings.log_level == "DEBUG"
    assert settings.cors_origins == ["http://localhost:5173", "https://vigil.example.com"]

    with pytest.raises(ValidationError):
        Settings(ml_review_threshold=0.9, ml_confidence_threshold=0.5)

    with pytest.raises(ValidationError):
        Settings(log_level="INVALID_LEVEL")


def test_structured_exception_handlers() -> None:
    """Verify HTTP 404, domain errors, 422 validation errors, and 500s return uniform JSON."""
    test_app = create_app(Settings(app_env="test", cors_origins=[]))

    class _SampleBody(BaseModel):
        count: int

    @test_app.get("/_test/domain-error")
    async def _domain_error() -> None:
        raise NotFoundError("Call not found", details={"call_id": "CALL_404"})

    @test_app.post("/_test/validate")
    async def _validate(body: _SampleBody) -> dict[str, int]:
        return {"count": body.count}

    @test_app.get("/_test/crash")
    async def _crash() -> None:
        raise RuntimeError("sensitive internal detail")

    with TestClient(test_app, raise_server_exceptions=False) as client:
        not_found_resp = client.get("/nonexistent-endpoint")
        assert not_found_resp.status_code == 404
        assert not_found_resp.json()["error"]["code"] == "HTTP_404"

        domain_resp = client.get("/_test/domain-error")
        assert domain_resp.status_code == 404
        assert domain_resp.json()["error"]["code"] == "RESOURCE_NOT_FOUND"
        assert domain_resp.json()["error"]["details"] == {"call_id": "CALL_404"}

        validation_resp = client.post("/_test/validate", json={"count": "not-an-int"})
        assert validation_resp.status_code == 422
        assert validation_resp.json()["error"]["code"] == "REQUEST_VALIDATION_ERROR"
        assert isinstance(validation_resp.json()["error"]["details"], list)

        crash_resp = client.get("/_test/crash")
        assert crash_resp.status_code == 500
        assert crash_resp.json()["error"]["code"] == "INTERNAL_SERVER_ERROR"
        assert crash_resp.json()["error"]["request_id"] == crash_resp.headers["X-Request-ID"]
        assert "sensitive internal detail" not in crash_resp.text


def test_json_log_formatter_includes_request_context() -> None:
    """Verify JsonFormatter outputs valid JSON with level, logger, message, and request_id."""
    formatter = JsonFormatter()
    record = logging.LogRecord(
        name="vigil.test",
        level=logging.INFO,
        pathname=__file__,
        lineno=1,
        msg="Audit probe",
        args=(),
        exc_info=None,
    )
    record.call_id = "CALL_001"
    token = request_id_ctx.set("req-abc")
    try:
        formatted = formatter.format(record)
    finally:
        request_id_ctx.reset(token)

    parsed = json.loads(formatted)
    assert parsed["level"] == "INFO"
    assert parsed["logger"] == "vigil.test"
    assert parsed["message"] == "Audit probe"
    assert parsed["request_id"] == "req-abc"
    assert parsed["call_id"] == "CALL_001"
    assert "timestamp" in parsed
