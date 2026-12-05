"""API v1 router aggregation."""

from fastapi import APIRouter

from .calls import router as calls_router
from .health import router as health_router

api_v1_router = APIRouter()
api_v1_router.include_router(health_router)
api_v1_router.include_router(calls_router)
