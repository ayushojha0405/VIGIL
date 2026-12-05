"""Health-check endpoint and response schema."""

from fastapi import APIRouter, Request
from pydantic import BaseModel

from ...core.config import Settings, get_settings
from ...db.session import check_database_health
from ...workers.redis_client import check_redis_health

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


class RedisHealthResponse(BaseModel):
    """Redis queue/job-store connectivity diagnostic payload."""

    job_store_backend: str
    redis_connected: bool | None = None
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


@router.get("/health/redis", response_model=RedisHealthResponse, summary="Redis queue readiness check")
async def redis_health_check(request: Request) -> RedisHealthResponse:
    """Report active job store backend and Redis connectivity status."""
    settings = _resolve_settings(request)
    client = getattr(request.app.state, "redis_client", None)
    if settings.job_store_backend != "redis" and client is None:
        return RedisHealthResponse(
            job_store_backend=settings.job_store_backend,
            redis_connected=None,
            detail="Using in-memory job store; Redis job store disabled.",
        )

    ok, err = check_redis_health(settings.redis_url, client=client)
    return RedisHealthResponse(
        job_store_backend=settings.job_store_backend,
        redis_connected=ok,
        detail=err,
    )
