"""Pydantic response schemas for Call Explorer, Violation Explorer, and Rule Catalog."""

from datetime import datetime

from pydantic import BaseModel, Field

from .audit_result import (
    AuditResult,
    ComplianceCategory,
    DetectionMethod,
    Severity,
    Verdict,
)
from .call import CallRecord
from .transcript import NormalizedUtterance


class RuleCatalogItem(BaseModel):
    """Metadata describing a registered compliance rule or system invariant."""

    rule_id: str
    invariant_id: str | None = None
    name: str
    description: str
    category: ComplianceCategory
    severity: Severity


class AuditSummaryItem(BaseModel):
    """Compact summary row rendered in Call Explorer and Overview tables."""

    audit_id: str
    call_id: str
    agent_id: str | None = None
    verdict: Verdict
    original_machine_verdict: Verdict
    policy_version: str
    model_version: str
    violation_count: int = Field(ge=0)
    event_issue_count: int = Field(ge=0)
    review_reasons: list[str] = Field(default_factory=list)
    human_review_count: int = Field(ge=0)
    utterance_count: int = Field(default=0, ge=0)
    duration_seconds: float = Field(default=0.0, ge=0.0)
    processing_time_ms: float | None = None
    audit_timestamp: datetime
    rule_ids: list[str] = Field(default_factory=list)
    categories: list[ComplianceCategory] = Field(default_factory=list)
    highest_severity: Severity | None = None
    detection_methods: list[DetectionMethod] = Field(default_factory=list)


class AuditSummaryListResponse(BaseModel):
    """Paginated response for GET /api/v1/audits with verdict counters."""

    items: list[AuditSummaryItem]
    total: int = Field(ge=0)
    limit: int = Field(ge=1)
    offset: int = Field(ge=0)
    verdict_counts: dict[str, int] = Field(default_factory=dict)


class ViolationExplorerItem(BaseModel):
    """Flattened violation evidence row paired with parent audit metadata."""

    call_id: str
    audit_id: str
    agent_id: str | None = None
    verdict: Verdict
    policy_version: str
    model_version: str
    audit_timestamp: datetime
    rule_id: str
    rule_name: str | None = None
    rule_description: str | None = None
    invariant_id: str | None = None
    category: ComplianceCategory
    severity: Severity
    detection_method: DetectionMethod
    utterance_index: int | None = None
    speaker: str | None = None
    timestamp: float | None = None
    evidence_text: str
    confidence: float = Field(ge=0.0, le=1.0)
    explanation: str
    ml_corroborated: bool = False


class ViolationExplorerResponse(BaseModel):
    """Paginated list of violations across audited calls for GET /api/v1/audits/violations."""

    items: list[ViolationExplorerItem]
    total: int = Field(ge=0)
    limit: int = Field(ge=1)
    offset: int = Field(ge=0)
    severity_counts: dict[str, int] = Field(default_factory=dict)


class CallAuditDetailResponse(BaseModel):
    """Complete Call Explorer detail bundle aligning normalized utterances, events, and audit data."""

    call: CallRecord
    normalized_utterances: list[NormalizedUtterance] = Field(default_factory=list)
    audit_result: AuditResult | None = None
    rule_catalog: dict[str, RuleCatalogItem] = Field(default_factory=dict)


class CategoryDistributionItem(BaseModel):
    """Violation count and percentage share for a compliance category."""

    category: ComplianceCategory
    count: int = Field(ge=0)
    percentage: float = Field(ge=0.0, le=100.0)


class RuleStatItem(BaseModel):
    """Aggregated violation count per policy rule."""

    rule_id: str
    rule_name: str | None = None
    severity: Severity
    count: int = Field(ge=0)


class AgentStatItem(BaseModel):
    """Per-agent compliance summary across audited calls."""

    agent_id: str
    total_calls: int = Field(ge=0)
    pass_count: int = Field(ge=0)
    fail_count: int = Field(ge=0)
    review_count: int = Field(ge=0)
    violation_count: int = Field(ge=0)
    fail_rate: float = Field(ge=0.0, le=100.0)


class DailyTrendItem(BaseModel):
    """Daily aggregated verdict and violation trend point."""

    date: str
    total_calls: int = Field(ge=0)
    pass_count: int = Field(ge=0)
    fail_count: int = Field(ge=0)
    review_count: int = Field(ge=0)
    violation_count: int = Field(ge=0)


class AnalyticsSummaryResponse(BaseModel):
    """Dashboard analytics bundle returned by GET /api/v1/audits/analytics."""

    total_calls_ingested: int = Field(ge=0)
    total_calls_audited: int = Field(ge=0)
    total_violations: int = Field(ge=0)
    pass_rate: float = Field(ge=0.0, le=100.0)
    avg_processing_time_ms: float = Field(ge=0.0)
    pending_review_count: int = Field(ge=0)
    human_reviewed_count: int = Field(ge=0)
    verdict_distribution: dict[str, int] = Field(default_factory=dict)
    detection_method_counts: dict[str, int] = Field(default_factory=dict)
    category_distribution: list[CategoryDistributionItem] = Field(default_factory=list)
    top_violated_rules: list[RuleStatItem] = Field(default_factory=list)
    agent_stats: list[AgentStatItem] = Field(default_factory=list)
    daily_trends: list[DailyTrendItem] = Field(default_factory=list)
