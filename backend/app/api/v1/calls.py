"""Transcript ingestion and call lookup API endpoints."""

import json
from typing import Any

from fastapi import APIRouter, Depends, Query, Request, Response, status

from ...core.config import Settings, get_settings
from ...repositories.call_repository import CallRepository, InMemoryCallRepository
from ...schemas.call import (
    CallIngestRequest,
    CallIngestResponse,
    CallListResponse,
    CallRecord,
    CallStatus,
)
from ...services.ingestion_service import IngestionService

router = APIRouter(prefix="/calls", tags=["calls"])


def get_call_repository(request: Request) -> CallRepository:
    """Resolve the active CallRepository from app state."""
    repository = getattr(request.app.state, "call_repository", None)
    if repository is None:
        repository = InMemoryCallRepository()
        request.app.state.call_repository = repository
    return repository


def get_ingestion_service(
    request: Request,
    repository: CallRepository = Depends(get_call_repository),
) -> IngestionService:
    """Construct an IngestionService bound to the app's repository and settings."""
    app_settings = getattr(request.app.state, "settings", None)
    settings = app_settings if isinstance(app_settings, Settings) else get_settings()
    return IngestionService(repository, default_policy_version=settings.default_policy_version)


@router.post(
    "/ingest",
    response_model=CallIngestResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Ingest a structured call transcript",
)
async def ingest_call(
    payload: CallIngestRequest,
    request: Request,
    response: Response,
    service: IngestionService = Depends(get_ingestion_service),
) -> CallIngestResponse:
    """Validate and persist an incoming call transcript and its operational events."""
    raw_body = await request.body()
    raw_payload: dict[str, Any] | None = None
    if raw_body:
        parsed = json.loads(raw_body)
        if isinstance(parsed, dict):
            raw_payload = parsed

    _, ingest_response = service.ingest_call(payload, raw_payload=raw_payload)
    if ingest_response.duplicate:
        response.status_code = status.HTTP_200_OK
    return ingest_response


@router.get(
    "/{call_id}",
    response_model=CallRecord,
    summary="Retrieve an ingested call record",
)
async def get_call(
    call_id: str,
    policy_version: str | None = Query(default=None, description="Optional policy version filter"),
    service: IngestionService = Depends(get_ingestion_service),
) -> CallRecord:
    """Fetch a stored call transcript and raw evidence payload by call_id."""
    return service.get_call(call_id, policy_version=policy_version)


@router.get(
    "",
    response_model=CallListResponse,
    summary="List ingested calls",
)
async def list_calls(
    agent_id: str | None = Query(default=None),
    status_filter: CallStatus | None = Query(default=None, alias="status"),
    policy_version: str | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    service: IngestionService = Depends(get_ingestion_service),
) -> CallListResponse:
    """Return a filtered, paginated collection of ingested calls."""
    return service.list_calls(
        agent_id=agent_id,
        status=status_filter,
        policy_version=policy_version,
        limit=limit,
        offset=offset,
    )
