"""Human-in-the-loop compliance review queue and audit trail API endpoints."""

from fastapi import APIRouter, Depends, Query, Request

from ...repositories import (
    AuditRepository,
    CallRepository,
    InMemoryAuditRepository,
    InMemoryCallRepository,
)
from ...schemas.audit_result import Verdict
from ...schemas.review import (
    HumanReviewDecisionRequest,
    ReviewDetailResponse,
    ReviewQueueResponse,
)
from ...services.review_service import ReviewService

router = APIRouter(prefix="/reviews", tags=["reviews"])


def get_review_service(request: Request) -> ReviewService:
    """Resolve ReviewService backed by active call and audit repositories."""
    call_repo: CallRepository = getattr(request.app.state, "call_repository", None) or InMemoryCallRepository()
    request.app.state.call_repository = call_repo
    audit_repo: AuditRepository = getattr(request.app.state, "audit_repository", None) or InMemoryAuditRepository()
    request.app.state.audit_repository = audit_repo
    return ReviewService(call_repository=call_repo, audit_repository=audit_repo)


@router.get(
    "",
    response_model=ReviewQueueResponse,
    summary="List compliance calls queued for or completed in human review",
)
async def list_reviews(
    pending_only: bool = Query(default=True, description="Return only unresolved REVIEW calls when true"),
    verdict: Verdict | None = Query(default=None),
    agent_id: str | None = Query(default=None),
    policy_version: str | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    service: ReviewService = Depends(get_review_service),
) -> ReviewQueueResponse:
    """Return pending review queue items or full historical review trail."""
    return service.list_reviews(
        pending_only=pending_only,
        verdict=verdict,
        agent_id=agent_id,
        policy_version=policy_version,
        limit=limit,
        offset=offset,
    )


@router.get(
    "/{call_id}",
    response_model=ReviewDetailResponse,
    summary="Retrieve full review context and audit trail for a call",
)
async def get_review_detail(
    call_id: str,
    policy_version: str | None = Query(default=None, description="Optional policy version filter"),
    service: ReviewService = Depends(get_review_service),
) -> ReviewDetailResponse:
    """Fetch machine verdict, policy/model versions, violations, review history, and transcript."""
    return service.get_review_detail(call_id, policy_version=policy_version)


@router.post(
    "/{call_id}/decision",
    response_model=ReviewDetailResponse,
    summary="Submit human compliance decision while preserving machine verdict",
)
async def submit_review_decision(
    call_id: str,
    payload: HumanReviewDecisionRequest,
    service: ReviewService = Depends(get_review_service),
) -> ReviewDetailResponse:
    """Record human reviewer verdict and comments while keeping original_machine_verdict intact."""
    return service.submit_decision(call_id, payload)
