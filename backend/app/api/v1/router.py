"""API v1 router aggregation."""

from fastapi import APIRouter

from .audits import router as audits_router
from .calls import router as calls_router
from .health import router as health_router
from .jobs import router as jobs_router
from .reviews import router as reviews_router

api_v1_router = APIRouter()
api_v1_router.include_router(health_router)
api_v1_router.include_router(calls_router)
api_v1_router.include_router(audits_router)
api_v1_router.include_router(jobs_router)
api_v1_router.include_router(reviews_router)
