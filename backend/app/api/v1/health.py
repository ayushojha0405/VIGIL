"""Health-check endpoint and response schema."""

from fastapi import APIRouter, Request
from pydantic import BaseModel

from ...core.config import Settings, get_settings

router = APIRouter(tags=["health"])


class HealthResponse(BaseModel):
    """Standard service health response payload."""

    status: str
    application: str
    version: str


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
