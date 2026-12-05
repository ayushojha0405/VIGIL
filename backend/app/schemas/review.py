"""Pydantic schemas for human-in-the-loop review queue and audit trail endpoints."""

from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field, field_validator

from ._validators import validate_non_blank_str
from .audit_result import AuditResult, HumanReviewRecord, Verdict
from .call import CallRecord


class HumanReviewDecisionRequest(BaseModel):
    """Payload submitted when a compliance reviewer adjudicates a call."""

    reviewer_id: str = Field(max_length=128)
    decision: Verdict
    comments: str
    policy_version: str | None = Field(default=None, max_length=64)

    @field_validator("reviewer_id", "comments", mode="before")
    @classmethod
    def _validate_required_text(cls, value: Any, info: Any) -> str:
        return validate_non_blank_str(value, field_name=info.field_name)

    @field_validator("policy_version", mode="before")
    @classmethod
    def _validate_optional_policy(cls, value: Any) -> str | None:
        if value is None:
            return None
        return validate_non_blank_str(value, field_name="policy_version")


class ReviewQueueItem(BaseModel):
    """Summary entry returned in the compliance review queue listing."""

    call_id: str
    audit_id: str
    agent_id: str | None = None
    verdict: Verdict
    original_machine_verdict: Verdict
    policy_version: str
    model_version: str
    violation_count: int = Field(ge=0)
    review_reasons: list[str] = Field(default_factory=list)
    human_review_count: int = Field(ge=0)
    is_reviewed: bool = False
    latest_review: HumanReviewRecord | None = None
    audit_timestamp: datetime


class ReviewQueueResponse(BaseModel):
    """Paginated response for GET /api/v1/reviews."""

    items: list[ReviewQueueItem]
    total: int = Field(ge=0)
    limit: int = Field(ge=1)
    offset: int = Field(ge=0)
    pending_count: int = Field(ge=0)
    reviewed_count: int = Field(ge=0)


class ReviewDetailResponse(BaseModel):
    """Detailed audit trail and human review inspection payload."""

    call_id: str
    audit_id: str
    verdict: Verdict
    original_machine_verdict: Verdict
    policy_version: str
    model_version: str
    is_reviewed: bool = False
    latest_review: HumanReviewRecord | None = None
    human_reviews: list[HumanReviewRecord] = Field(default_factory=list)
    audit_result: AuditResult
    call: CallRecord | None = None
