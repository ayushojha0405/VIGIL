"""Health-check endpoint and response schema."""

from fastapi import APIRouter, Request
from pydantic import BaseModel

from ...core.config import Settings, get_settings
from ...db.session import check_database_health

router = APIRouter(tags=["health"])


class HealthResponse(BaseModel):
    """Standard service health response payload."""

    status: str
    application: str
    version: str


class DatabaseHealthResponse(BaseModel):
    """Database storage connectivity diagnostic payload."""

    storage_backend: str
    database_connected: bool | None = None
    detail: str | None = None


def _resolve_settings(request: Request) -> Settings:
    app_settings = getattr(request.app.state, "settings", None)
    if isinstance(app_settings, Settings):
        return app_settings
    return get_settings()


@router.get("/health", response_model=HealthResponse, summary="Service health check")
async def health_check(request: Request) -> HealthResponse:
    """Return service liveness metadata."""
    settings = _resolve_settings(request)
    return HealthResponse(
        status="healthy",
        application=settings.app_name,
        version=settings.app_version,
    )


@router.get("/health/db", response_model=DatabaseHealthResponse, summary="Database readiness check")
async def database_health_check(request: Request) -> DatabaseHealthResponse:
    """Report active storage backend and SQL connectivity status."""
    settings = _resolve_settings(request)
    engine = getattr(request.app.state, "db_engine", None)
    if engine is None:
        return DatabaseHealthResponse(
            storage_backend=settings.storage_backend,
            database_connected=None,
            detail="Using in-memory repositories; no database engine configured.",
        )

    ok, err = check_database_health(engine)
    return DatabaseHealthResponse(
        storage_backend=settings.storage_backend,
        database_connected=ok,
        detail=err,
    )
