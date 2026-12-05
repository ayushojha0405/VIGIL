"""Domain exception hierarchy and centralized FastAPI error handlers."""

from typing import Any

from fastapi import FastAPI, Request, status
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from .logging import get_logger, request_id_ctx

logger = get_logger("exceptions")


class VigilError(Exception):
    """Base application error producing structured JSON API responses."""

    status_code: int = status.HTTP_500_INTERNAL_SERVER_ERROR
    error_code: str = "INTERNAL_ERROR"

    def __init__(
        self,
        message: str,
        *,
        status_code: int | None = None,
        error_code: str | None = None,
        details: Any = None,
    ) -> None:
        super().__init__(message)
        self.message = message
        if status_code is not None:
            self.status_code = status_code
        if error_code is not None:
            self.error_code = error_code
        self.details = details


class NotFoundError(VigilError):
    """Raised when a requested call or audit resource does not exist."""

    status_code = status.HTTP_404_NOT_FOUND
    error_code = "RESOURCE_NOT_FOUND"


class DuplicateRecordError(VigilError):
    """Raised when a duplicate conflicting submission is rejected."""

    status_code = status.HTTP_409_CONFLICT
    error_code = "DUPLICATE_RECORD"


class ValidationDomainError(VigilError):
    """Raised when domain validation fails outside Pydantic schema checks."""

    status_code = status.HTTP_422_UNPROCESSABLE_CONTENT
    error_code = "DOMAIN_VALIDATION_ERROR"


class AuditEngineError(VigilError):
    """Raised when the audit pipeline encounters an unrecoverable runtime failure."""

    status_code = status.HTTP_500_INTERNAL_SERVER_ERROR
    error_code = "AUDIT_ENGINE_ERROR"


def build_error_payload(
    *,
    code: str,
    message: str,
    details: Any = None,
) -> dict[str, Any]:
    """Build a uniform JSON error envelope."""
    error_body: dict[str, Any] = {
        "code": code,
        "message": message,
        "request_id": request_id_ctx.get(),
    }
    if details is not None:
        error_body["details"] = jsonable_encoder(details)
    return {"error": error_body}


def register_exception_handlers(app: FastAPI) -> None:
    """Attach structured exception handlers to the FastAPI application."""

    @app.exception_handler(VigilError)
    async def handle_vigil_error(request: Request, exc: VigilError) -> JSONResponse:
        logger.warning(
            "Domain error handled",
            extra={
                "error_code": exc.error_code,
                "status_code": exc.status_code,
                "path": request.url.path,
            },
        )
        return JSONResponse(
            status_code=exc.status_code,
            content=build_error_payload(
                code=exc.error_code,
                message=exc.message,
                details=exc.details,
            ),
        )

    @app.exception_handler(StarletteHTTPException)
    async def handle_http_exception(
        request: Request, exc: StarletteHTTPException
    ) -> JSONResponse:
        logger.warning(
            "HTTP exception handled",
            extra={"status_code": exc.status_code, "path": request.url.path},
        )
        return JSONResponse(
            status_code=exc.status_code,
            content=build_error_payload(
                code=f"HTTP_{exc.status_code}",
                message=str(exc.detail),
            ),
            headers=exc.headers,
        )

    @app.exception_handler(RequestValidationError)
    async def handle_validation_error(
        request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        logger.warning(
            "Request validation failed",
            extra={
                "status_code": status.HTTP_422_UNPROCESSABLE_CONTENT,
                "path": request.url.path,
                "error_count": len(exc.errors()),
            },
        )
        return JSONResponse(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            content=build_error_payload(
                code="REQUEST_VALIDATION_ERROR",
                message="Input payload validation failed",
                details=exc.errors(),
            ),
        )

    @app.exception_handler(Exception)
    async def handle_unexpected_error(request: Request, exc: Exception) -> JSONResponse:
        logger.exception(
            "Unhandled server exception",
            extra={"path": request.url.path, "exception_type": type(exc).__name__},
        )
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content=build_error_payload(
                code="INTERNAL_SERVER_ERROR",
                message="An unexpected internal error occurred",
            ),
        )
