"""Transcript ingestion and call lookup API endpoints."""

import json
from typing import Any

from fastapi import APIRouter, Depends, Query, Request, Response, status

from ...core.config import Settings, get_settings
from ...core.exceptions import NotFoundError
from ...engine.audit_pipeline import AuditPipeline
from ...repositories.audit_repository import AuditRepository, InMemoryAuditRepository
from ...repositories.call_repository import CallRepository, InMemoryCallRepository
from ...schemas.audit_query import CallAuditDetailResponse
from ...schemas.audit_result import AuditResult
from ...schemas.call import (
    CallIngestRequest,
    CallIngestResponse,
    CallListResponse,
    CallRecord,
    CallStatus,
)
from ...services.audit_query_service import AuditQueryService
from ...services.ingestion_service import IngestionService
from ...services.job_service import AuditJobService, AuditJobSubmissionResponse
from .audits import get_audit_query_service
from .jobs import get_job_service

router = APIRouter(prefix="/calls", tags=["calls"])


def _resolve_settings(request: Request) -> Settings:
    app_settings = getattr(request.app.state, "settings", None)
    return app_settings if isinstance(app_settings, Settings) else get_settings()


def get_call_repository(request: Request) -> CallRepository:
    """Resolve the active CallRepository from app state."""
    repository = getattr(request.app.state, "call_repository", None)
    if repository is None:
        repository = InMemoryCallRepository()
        request.app.state.call_repository = repository
    return repository


def get_audit_repository(request: Request) -> AuditRepository:
    """Resolve the active AuditRepository from app state."""
    repository = getattr(request.app.state, "audit_repository", None)
    if repository is None:
        repository = InMemoryAuditRepository()
        request.app.state.audit_repository = repository
    return repository


def get_audit_pipeline(request: Request) -> AuditPipeline:
    """Resolve or lazily initialize the cached hybrid AuditPipeline on app state."""
    pipeline = getattr(request.app.state, "audit_pipeline", None)
    if pipeline is None:
        pipeline = AuditPipeline(settings=_resolve_settings(request))
        request.app.state.audit_pipeline = pipeline
    return pipeline


def get_ingestion_service(
    request: Request,
    repository: CallRepository = Depends(get_call_repository),
) -> IngestionService:
    """Construct an IngestionService bound to the app's repository and settings."""
    settings = _resolve_settings(request)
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


@router.post(
    "/{call_id}/audit",
    response_model=AuditResult,
    summary="Run the hybrid compliance audit pipeline on an ingested call",
)
async def audit_call_endpoint(
    call_id: str,
    policy_version: str | None = Query(default=None, description="Optional policy version filter"),
    force: bool = Query(default=False, description="Recompute audit even if cached for this policy version"),
    service: IngestionService = Depends(get_ingestion_service),
    repository: CallRepository = Depends(get_call_repository),
    pipeline: AuditPipeline = Depends(get_audit_pipeline),
    audit_repository: AuditRepository = Depends(get_audit_repository),
) -> AuditResult:
    """Execute validation, invariants, deterministic rules, and ML scoring for a stored call."""
    record = service.get_call(call_id, policy_version=policy_version)
    if not force:
        existing = audit_repository.get(record.call_id, policy_version=record.policy_version)
        if existing is not None:
            return existing

    result = pipeline.audit_call(record)
    saved_result = audit_repository.save(result)
    repository.save(record.model_copy(update={"status": CallStatus.COMPLETED}))
    return saved_result


@router.get(
    "/{call_id}/audit",
    response_model=AuditResult,
    summary="Retrieve the latest compliance audit result for an ingested call",
)
async def get_call_audit(
    call_id: str,
    policy_version: str | None = Query(default=None, description="Optional policy version filter"),
    service: IngestionService = Depends(get_ingestion_service),
    audit_repository: AuditRepository = Depends(get_audit_repository),
) -> AuditResult:
    """Fetch a previously computed AuditResult for the requested call and policy version."""
    record = service.get_call(call_id, policy_version=policy_version)
    result = audit_repository.get(record.call_id, policy_version=record.policy_version)
    if result is None:
        raise NotFoundError(
            f"Audit result for call '{call_id}' under policy '{record.policy_version}' not found.",
            details={"call_id": call_id, "policy_version": record.policy_version},
        )
    return result


@router.post(
    "/{call_id}/audit/async",
    response_model=AuditJobSubmissionResponse,
    status_code=status.HTTP_202_ACCEPTED,
    summary="Submit a background compliance audit job for an ingested call",
)
async def audit_call_async_endpoint(
    call_id: str,
    policy_version: str | None = Query(default=None, description="Optional policy version filter"),
    force: bool = Query(default=False, description="Force fresh job even if call was already audited"),
    job_service: AuditJobService = Depends(get_job_service),
) -> AuditJobSubmissionResponse:
    """Queue an asynchronous Celery audit job with idempotency and status tracking."""
    job_record, duplicate = job_service.submit_audit_job(
        call_id,
        policy_version=policy_version,
        force=force,
    )
    msg = (
        "Existing audit or active background job returned idempotently."
        if duplicate
        else "Audit job queued for asynchronous processing."
    )
    return AuditJobSubmissionResponse(
        **job_record.model_dump(),
        duplicate_job=duplicate,
        message=msg,
    )


@router.get(
    "/{call_id}/detail",
    response_model=CallAuditDetailResponse,
    summary="Retrieve full Call Explorer detail bundle with aligned transcript turns",
)
async def get_call_detail(
    call_id: str,
    policy_version: str | None = Query(default=None, description="Optional policy version filter"),
    query_service: AuditQueryService = Depends(get_audit_query_service),
) -> CallAuditDetailResponse:
    """Return CallRecord, chronologically indexed normalized utterances, AuditResult, and rule catalog."""
    return query_service.get_call_audit_detail(call_id, policy_version=policy_version)
