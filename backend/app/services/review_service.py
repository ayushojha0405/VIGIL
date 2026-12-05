"""Human review workflow service enforcing immutable original verdict & audit history."""

from __future__ import annotations

from datetime import datetime, timezone

from ..core.exceptions import NotFoundError
from ..core.logging import get_logger
from ..repositories import AuditRepository, CallRepository
from ..schemas.audit_result import AuditResult, HumanReviewRecord, Verdict
from ..schemas.review import (
    HumanReviewDecisionRequest,
    ReviewDetailResponse,
    ReviewQueueItem,
    ReviewQueueResponse,
)

logger = get_logger("services.review")


def _to_queue_item(audit: AuditResult) -> ReviewQueueItem:
    latest = audit.human_reviews[-1] if audit.human_reviews else None
    return ReviewQueueItem(
        call_id=audit.call_id,
        audit_id=audit.audit_id,
        agent_id=audit.agent_id,
        verdict=audit.verdict,
        original_machine_verdict=audit.original_machine_verdict,
        policy_version=audit.policy_version,
        model_version=audit.model_version,
        violation_count=len(audit.violations),
        review_reasons=list(audit.review_reasons),
        human_review_count=len(audit.human_reviews),
        is_reviewed=bool(audit.human_reviews),
        latest_review=latest,
        audit_timestamp=audit.audit_timestamp,
    )


class ReviewService:
    """Manages the REVIEW queue, audit trail retrieval, and immutable human adjudications."""

    def __init__(
        self,
        *,
        call_repository: CallRepository,
        audit_repository: AuditRepository,
    ) -> None:
        self._call_repository = call_repository
        self._audit_repository = audit_repository

    def list_reviews(
        self,
        *,
        pending_only: bool = True,
        verdict: Verdict | None = None,
        agent_id: str | None = None,
        policy_version: str | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> ReviewQueueResponse:
        """List pending REVIEW queue items or reviewed audit trails with filter counts."""
        all_audits, _ = self._audit_repository.list_audits(
            agent_id=agent_id,
            policy_version=policy_version,
            limit=10_000,
            offset=0,
        )

        # Include items flagged for review originally, currently REVIEW, or already adjudicated.
        review_scope = [
            audit
            for audit in all_audits
            if audit.verdict == Verdict.REVIEW
            or audit.original_machine_verdict == Verdict.REVIEW
            or bool(audit.human_reviews)
        ]

        pending_count = sum(1 for a in review_scope if a.verdict == Verdict.REVIEW)
        reviewed_count = sum(1 for a in review_scope if bool(a.human_reviews))

        if pending_only:
            filtered = [a for a in review_scope if a.verdict == Verdict.REVIEW]
        elif verdict is not None:
            filtered = [a for a in review_scope if a.verdict == verdict]
        else:
            filtered = review_scope

        page = [_to_queue_item(a) for a in filtered[offset : offset + limit]]
        return ReviewQueueResponse(
            items=page,
            total=len(filtered),
            limit=limit,
            offset=offset,
            pending_count=pending_count,
            reviewed_count=reviewed_count,
        )

    def get_review_detail(
        self,
        call_id: str,
        *,
        policy_version: str | None = None,
    ) -> ReviewDetailResponse:
        """Fetch audit result, review history, and linked call evidence for review UI/audit."""
        audit = self._audit_repository.get(call_id, policy_version=policy_version)
        if audit is None:
            raise NotFoundError(
                f"Audit record for call '{call_id}' not found.",
                details={"call_id": call_id, "policy_version": policy_version},
            )
        call_record = self._call_repository.get(audit.call_id, policy_version=audit.policy_version)
        return self._build_detail_response(audit, call_record)

    def submit_decision(
        self,
        call_id: str,
        request: HumanReviewDecisionRequest,
    ) -> ReviewDetailResponse:
        """Append a human adjudication while permanently preserving original_machine_verdict."""
        existing = self._audit_repository.get(call_id, policy_version=request.policy_version)
        if existing is None:
            raise NotFoundError(
                f"Audit record for call '{call_id}' not found.",
                details={"call_id": call_id, "policy_version": request.policy_version},
            )

        entry = HumanReviewRecord(
            reviewer_id=request.reviewer_id,
            decision=request.decision,
            comments=request.comments,
            reviewed_at=datetime.now(timezone.utc),
        )
        updated_history = [*existing.human_reviews, entry]
        updated_audit = existing.model_copy(
            update={
                "verdict": request.decision,
                # SYS-008: original_machine_verdict is never modified by human review.
                "original_machine_verdict": existing.original_machine_verdict,
                "human_reviews": updated_history,
            }
        )
        saved_audit = self._audit_repository.save(updated_audit)
        call_record = self._call_repository.get(
            saved_audit.call_id,
            policy_version=saved_audit.policy_version,
        )

        logger.info(
            "Human review decision recorded",
            extra={
                "call_id": saved_audit.call_id,
                "audit_id": saved_audit.audit_id,
                "reviewer_id": entry.reviewer_id,
                "human_decision": entry.decision.value,
                "original_machine_verdict": saved_audit.original_machine_verdict.value,
                "policy_version": saved_audit.policy_version,
                "model_version": saved_audit.model_version,
            },
        )
        return self._build_detail_response(saved_audit, call_record)

    @staticmethod
    def _build_detail_response(
        audit: AuditResult,
        call_record: object | None,
    ) -> ReviewDetailResponse:
        latest = audit.human_reviews[-1] if audit.human_reviews else None
        return ReviewDetailResponse(
            call_id=audit.call_id,
            audit_id=audit.audit_id,
            verdict=audit.verdict,
            original_machine_verdict=audit.original_machine_verdict,
            policy_version=audit.policy_version,
            model_version=audit.model_version,
            is_reviewed=bool(audit.human_reviews),
            latest_review=latest,
            human_reviews=list(audit.human_reviews),
            audit_result=audit,
            call=call_record,  # type: ignore[arg-type]
        )
