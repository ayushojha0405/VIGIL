"""Root router wiring unversioned probes and versioned API routers."""

from fastapi import APIRouter

from ..core.config import Settings
from .v1.health import router as root_health_router
from .v1.router import api_v1_router


def build_root_router(settings: Settings) -> APIRouter:
    """Construct the root API router with health probe and versioned prefix."""
    root_router = APIRouter()
    root_router.include_router(root_health_router)
    root_router.include_router(api_v1_router, prefix=settings.api_v1_prefix)
    return root_router
