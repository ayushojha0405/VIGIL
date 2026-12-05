"""Background audit job status tracking and dead-letter inspection API endpoints."""

from fastapi import APIRouter, Depends, Query, Request

from ...core.config import Settings, get_settings
from ...engine.audit_pipeline import AuditPipeline
from ...repositories import AuditRepository, CallRepository, InMemoryAuditRepository, InMemoryCallRepository
from ...services.job_service import AuditJobListResponse, AuditJobService
from ...workers.job_store import AuditJobRecord, InMemoryJobStore, JobStatus, JobStore

router = APIRouter(prefix="/jobs", tags=["jobs"])


def _resolve_settings(request: Request) -> Settings:
    app_settings = getattr(request.app.state, "settings", None)
    return app_settings if isinstance(app_settings, Settings) else get_settings()


def get_job_store(request: Request) -> JobStore:
    """Resolve the active JobStore from FastAPI app state."""
    store = getattr(request.app.state, "job_store", None)
    if store is None:
        store = InMemoryJobStore()
        request.app.state.job_store = store
    return store


def get_job_service(
    request: Request,
    job_store: JobStore = Depends(get_job_store),
) -> AuditJobService:
    """Construct AuditJobService bound to active repositories, job store, and pipeline."""
    call_repo: CallRepository = getattr(request.app.state, "call_repository", None) or InMemoryCallRepository()
    request.app.state.call_repository = call_repo
    audit_repo: AuditRepository = getattr(request.app.state, "audit_repository", None) or InMemoryAuditRepository()
    request.app.state.audit_repository = audit_repo
    settings = _resolve_settings(request)
    pipeline = getattr(request.app.state, "audit_pipeline", None)
    if pipeline is None:
        pipeline = AuditPipeline(settings=settings)
        request.app.state.audit_pipeline = pipeline
    return AuditJobService(
        settings=settings,
        call_repository=call_repo,
        audit_repository=audit_repo,
        job_store=job_store,
        audit_pipeline=pipeline,
    )


@router.get(
    "/{job_id}",
    response_model=AuditJobRecord,
    summary="Retrieve asynchronous audit job status",
)
async def get_job_status(
    job_id: str,
    service: AuditJobService = Depends(get_job_service),
) -> AuditJobRecord:
    """Fetch current lifecycle status, retry attempts, and verdict linkage for a job."""
    return service.get_job(job_id)


@router.get(
    "",
    response_model=AuditJobListResponse,
    summary="List asynchronous audit jobs or dead-letter failures",
)
async def list_jobs(
    status_filter: JobStatus | None = Query(default=None, alias="status"),
    call_id: str | None = Query(default=None),
    dead_letter_only: bool = Query(default=False),
    limit: int = Query(default=50, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    service: AuditJobService = Depends(get_job_service),
) -> AuditJobListResponse:
    """Return tracked background audit jobs filtered by status, call_id, or dead-letter flag."""
    return service.list_jobs(
        status=status_filter,
        call_id=call_id,
        dead_letter_only=dead_letter_only,
        limit=limit,
        offset=offset,
    )
