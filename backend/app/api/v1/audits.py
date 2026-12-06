"""Audit listing, violation explorer, and policy rule catalog endpoints."""

from fastapi import APIRouter, Depends, Query, Request

from ...repositories import (
    AuditRepository,
    CallRepository,
    InMemoryAuditRepository,
    InMemoryCallRepository,
)
from ...schemas.audit_query import (
    AnalyticsSummaryResponse,
    AuditSummaryListResponse,
    RuleCatalogItem,
    ViolationExplorerResponse,
)
from ...schemas.audit_result import ComplianceCategory, DetectionMethod, Severity, Verdict
from ...services.audit_query_service import AuditQueryService

router = APIRouter(prefix="/audits", tags=["audits"])


def get_audit_query_service(request: Request) -> AuditQueryService:
    """Resolve AuditQueryService bound to active call and audit repositories."""
    call_repo: CallRepository = getattr(request.app.state, "call_repository", None) or InMemoryCallRepository()
    request.app.state.call_repository = call_repo
    audit_repo: AuditRepository = getattr(request.app.state, "audit_repository", None) or InMemoryAuditRepository()
    request.app.state.audit_repository = audit_repo
    return AuditQueryService(call_repository=call_repo, audit_repository=audit_repo)


@router.get(
    "",
    response_model=AuditSummaryListResponse,
    summary="List and search audited compliance calls",
)
async def list_audits(
    verdict: Verdict | None = Query(default=None),
    agent_id: str | None = Query(default=None),
    policy_version: str | None = Query(default=None),
    search: str | None = Query(default=None, description="Substring match across call_id, agent_id, rule_id, evidence"),
    limit: int = Query(default=50, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    service: AuditQueryService = Depends(get_audit_query_service),
) -> AuditSummaryListResponse:
    """Return paginated audited call summaries with verdict counts."""
    return service.list_audits(
        verdict=verdict,
        agent_id=agent_id,
        policy_version=policy_version,
        search=search,
        limit=limit,
        offset=offset,
    )


@router.get(
    "/violations",
    response_model=ViolationExplorerResponse,
    summary="List and filter compliance violations across audited calls",
)
async def list_violations(
    severity: Severity | None = Query(default=None),
    category: ComplianceCategory | None = Query(default=None),
    rule_id: str | None = Query(default=None),
    detection_method: DetectionMethod | None = Query(default=None),
    call_id: str | None = Query(default=None),
    search: str | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    service: AuditQueryService = Depends(get_audit_query_service),
) -> ViolationExplorerResponse:
    """Return flattened violation evidence items enriched with rule catalog descriptions."""
    return service.list_violations(
        severity=severity,
        category=category,
        rule_id=rule_id,
        detection_method=detection_method,
        call_id=call_id,
        search=search,
        limit=limit,
        offset=offset,
    )


@router.get(
    "/rules",
    response_model=list[RuleCatalogItem],
    summary="List registered compliance rules and invariants",
)
async def list_rule_catalog(
    service: AuditQueryService = Depends(get_audit_query_service),
) -> list[RuleCatalogItem]:
    """Return metadata and descriptions for all active compliance rules."""
    return service.get_rule_catalog()


@router.get(
    "/analytics",
    response_model=AnalyticsSummaryResponse,
    summary="Aggregate compliance verdicts, categories, rules, agent stats, and daily trends",
)
async def get_analytics_summary(
    policy_version: str | None = Query(default=None),
    service: AuditQueryService = Depends(get_audit_query_service),
) -> AnalyticsSummaryResponse:
    """Return operational analytics data for dashboard KPIs and Recharts visualizations."""
    return service.get_analytics_summary(policy_version=policy_version)
