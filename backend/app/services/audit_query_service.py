"""Query & aggregation service powering Call Explorer, Violations Explorer, and Rule Catalog."""

from __future__ import annotations

from collections import Counter, defaultdict

from ..core.exceptions import NotFoundError
from ..ingestion.preprocessing import preprocess_call
from ..repositories import AuditRepository, CallRepository
from ..rules.rule_registry import RuleRegistry, build_default_rule_registry
from ..schemas.audit_query import (
    AgentStatItem,
    AnalyticsSummaryResponse,
    AuditSummaryItem,
    AuditSummaryListResponse,
    CallAuditDetailResponse,
    CategoryDistributionItem,
    DailyTrendItem,
    RuleCatalogItem,
    RuleStatItem,
    ViolationExplorerItem,
    ViolationExplorerResponse,
)
from ..schemas.audit_result import (
    AuditResult,
    ComplianceCategory,
    DetectionMethod,
    Severity,
    Verdict,
)

_SEVERITY_RANK: dict[Severity, int] = {
    Severity.CRITICAL: 4,
    Severity.HIGH: 3,
    Severity.MEDIUM: 2,
    Severity.LOW: 1,
}


class AuditQueryService:
    """Provides read/search/filter views over calls, audits, violations, and policy rules."""

    def __init__(
        self,
        *,
        call_repository: CallRepository,
        audit_repository: AuditRepository,
        rule_registry: RuleRegistry | None = None,
    ) -> None:
        self._call_repository = call_repository
        self._audit_repository = audit_repository
        self._rule_registry = rule_registry or build_default_rule_registry()
        self._catalog_map: dict[str, RuleCatalogItem] = {
            rule.rule_id: RuleCatalogItem(
                rule_id=rule.rule_id,
                invariant_id=rule.invariant_id,
                name=rule.name,
                description=rule.description,
                category=rule.category,
                severity=rule.severity,
            )
            for rule in self._rule_registry.list_rules()
        }

    def get_rule_catalog(self) -> list[RuleCatalogItem]:
        """Return ordered catalog of deterministic & hybrid policy rules."""
        return list(self._catalog_map.values())

    def list_audits(
        self,
        *,
        verdict: Verdict | None = None,
        agent_id: str | None = None,
        policy_version: str | None = None,
        search: str | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> AuditSummaryListResponse:
        """Search and filter audited calls with aggregate verdict counts."""
        all_audits, _ = self._audit_repository.list_audits(limit=10_000, offset=0)

        # Scope non-verdict filters first so verdict badge pills show accurate totals.
        scoped: list[AuditResult] = []
        needle = search.strip().lower() if search and search.strip() else None

        for audit in all_audits:
            if agent_id and (audit.agent_id or "").lower() != agent_id.strip().lower():
                continue
            if policy_version and audit.policy_version != policy_version.strip():
                continue
            if needle:
                haystack = " ".join(
                    [
                        audit.call_id,
                        audit.audit_id,
                        audit.agent_id or "",
                        audit.policy_version,
                        audit.model_version,
                        *(v.rule_id for v in audit.violations),
                        *(v.invariant_id or "" for v in audit.violations),
                        *(v.evidence_text for v in audit.violations),
                    ]
                ).lower()
                if needle not in haystack:
                    continue
            scoped.append(audit)

        verdict_counts = {v.value: 0 for v in Verdict}
        for audit in scoped:
            verdict_counts[audit.verdict.value] = verdict_counts.get(audit.verdict.value, 0) + 1

        filtered = [a for a in scoped if verdict is None or a.verdict == verdict]
        page = filtered[offset : offset + limit]

        items: list[AuditSummaryItem] = []
        for audit in page:
            call_rec = self._call_repository.get(audit.call_id, policy_version=audit.policy_version)
            utterance_count = len(call_rec.utterances) if call_rec is not None else 0
            duration_sec = (
                max((u.end_timestamp if u.end_timestamp is not None else u.timestamp for u in call_rec.utterances), default=0.0)
                if call_rec is not None
                else 0.0
            )
            highest_sev = max(
                (v.severity for v in audit.violations),
                key=lambda s: _SEVERITY_RANK.get(s, 0),
                default=None,
            )
            items.append(
                AuditSummaryItem(
                    audit_id=audit.audit_id,
                    call_id=audit.call_id,
                    agent_id=audit.agent_id,
                    verdict=audit.verdict,
                    original_machine_verdict=audit.original_machine_verdict,
                    policy_version=audit.policy_version,
                    model_version=audit.model_version,
                    violation_count=len(audit.violations),
                    event_issue_count=len(audit.event_issues),
                    review_reasons=list(audit.review_reasons),
                    human_review_count=len(audit.human_reviews),
                    utterance_count=utterance_count,
                    duration_seconds=round(duration_sec, 2),
                    processing_time_ms=audit.processing_time_ms,
                    audit_timestamp=audit.audit_timestamp,
                    rule_ids=list(dict.fromkeys(v.rule_id for v in audit.violations)),
                    categories=list(dict.fromkeys(v.category for v in audit.violations)),
                    highest_severity=highest_sev,
                    detection_methods=list(dict.fromkeys(v.detection_method for v in audit.violations)),
                )
            )

        return AuditSummaryListResponse(
            items=items,
            total=len(filtered),
            limit=limit,
            offset=offset,
            verdict_counts=verdict_counts,
        )

    def list_violations(
        self,
        *,
        severity: Severity | None = None,
        category: ComplianceCategory | None = None,
        rule_id: str | None = None,
        detection_method: DetectionMethod | None = None,
        call_id: str | None = None,
        search: str | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> ViolationExplorerResponse:
        """Flatten violations across all audited calls with rich search and rule metadata."""
        all_audits, _ = self._audit_repository.list_audits(limit=10_000, offset=0)
        needle = search.strip().lower() if search and search.strip() else None

        flattened: list[ViolationExplorerItem] = []
        severity_counter: Counter[str] = Counter({s.value: 0 for s in Severity})

        for audit in all_audits:
            if call_id and audit.call_id != call_id.strip():
                continue
            for v in audit.violations:
                rule_meta = self._catalog_map.get(v.rule_id)
                if category and v.category != category:
                    continue
                if rule_id and v.rule_id.upper() != rule_id.strip().upper():
                    continue
                if detection_method and v.detection_method != detection_method:
                    continue
                if needle:
                    blob = " ".join(
                        [
                            audit.call_id,
                            audit.agent_id or "",
                            v.rule_id,
                            v.invariant_id or "",
                            rule_meta.name if rule_meta else "",
                            v.evidence_text,
                            v.explanation,
                        ]
                    ).lower()
                    if needle not in blob:
                        continue

                severity_counter[v.severity.value] += 1
                if severity and v.severity != severity:
                    continue

                flattened.append(
                    ViolationExplorerItem(
                        call_id=audit.call_id,
                        audit_id=audit.audit_id,
                        agent_id=audit.agent_id,
                        verdict=audit.verdict,
                        policy_version=audit.policy_version,
                        model_version=audit.model_version,
                        audit_timestamp=audit.audit_timestamp,
                        rule_id=v.rule_id,
                        rule_name=rule_meta.name if rule_meta else None,
                        rule_description=rule_meta.description if rule_meta else None,
                        invariant_id=v.invariant_id,
                        category=v.category,
                        severity=v.severity,
                        detection_method=v.detection_method,
                        utterance_index=v.utterance_index,
                        speaker=v.speaker,
                        timestamp=v.timestamp,
                        evidence_text=v.evidence_text,
                        confidence=v.confidence,
                        explanation=v.explanation,
                        ml_corroborated=bool(v.metadata.get("ml_corroboration")),
                    )
                )

        page = flattened[offset : offset + limit]
        return ViolationExplorerResponse(
            items=page,
            total=len(flattened),
            limit=limit,
            offset=offset,
            severity_counts=dict(severity_counter),
        )

    def get_call_audit_detail(
        self,
        call_id: str,
        *,
        policy_version: str | None = None,
    ) -> CallAuditDetailResponse:
        """Return aligned normalized transcript, call metadata, audit result, and rule descriptions."""
        call_record = self._call_repository.get(call_id, policy_version=policy_version)
        if call_record is None:
            raise NotFoundError(
                f"Call '{call_id}' not found.",
                details={"call_id": call_id, "policy_version": policy_version},
            )
        preprocessed = preprocess_call(call_record)
        audit_result = self._audit_repository.get(
            call_record.call_id,
            policy_version=call_record.policy_version,
        )
        return CallAuditDetailResponse(
            call=call_record,
            normalized_utterances=preprocessed.utterances,
            audit_result=audit_result,
            rule_catalog=dict(self._catalog_map),
        )

    def get_analytics_summary(
        self,
        *,
        policy_version: str | None = None,
    ) -> AnalyticsSummaryResponse:
        """Aggregate audited call verdicts, category shares, top rules, agent stats, and daily trends."""
        all_calls, total_calls_ingested = self._call_repository.list_calls(
            policy_version=policy_version,
            limit=10_000,
            offset=0,
        )
        call_date_map = {
            (c.call_id, c.policy_version): (c.call_timestamp or c.ingested_at).date().isoformat()
            for c in all_calls
        }

        all_audits, _ = self._audit_repository.list_audits(
            policy_version=policy_version,
            limit=10_000,
            offset=0,
        )

        verdict_counts: dict[str, int] = {v.value: 0 for v in Verdict}
        method_counts: dict[str, int] = {m.value: 0 for m in DetectionMethod}
        category_counts: Counter[ComplianceCategory] = Counter()
        rule_counts: Counter[str] = Counter()
        rule_severity: dict[str, Severity] = {}

        agent_buckets: dict[str, dict[str, int]] = defaultdict(
            lambda: {"total": 0, "PASS": 0, "FAIL": 0, "REVIEW": 0, "violations": 0}
        )
        daily_buckets: dict[str, dict[str, int]] = defaultdict(
            lambda: {"total": 0, "PASS": 0, "FAIL": 0, "REVIEW": 0, "violations": 0}
        )

        total_violations = 0
        latencies: list[float] = []
        pending_review_count = 0
        human_reviewed_count = 0

        for audit in all_audits:
            verdict_counts[audit.verdict.value] = verdict_counts.get(audit.verdict.value, 0) + 1
            if audit.verdict == Verdict.REVIEW:
                pending_review_count += 1
            if audit.human_reviews:
                human_reviewed_count += 1
            if audit.processing_time_ms is not None:
                latencies.append(audit.processing_time_ms)

            v_count = len(audit.violations)
            total_violations += v_count

            agent_key = audit.agent_id or "UNKNOWN_AGENT"
            ag = agent_buckets[agent_key]
            ag["total"] += 1
            ag[audit.verdict.value] += 1
            ag["violations"] += v_count

            date_key = call_date_map.get(
                (audit.call_id, audit.policy_version),
                audit.audit_timestamp.date().isoformat(),
            )
            day = daily_buckets[date_key]
            day["total"] += 1
            day[audit.verdict.value] += 1
            day["violations"] += v_count

            for viol in audit.violations:
                category_counts[viol.category] += 1
                rule_counts[viol.rule_id] += 1
                rule_severity[viol.rule_id] = viol.severity
                method_counts[viol.detection_method.value] = (
                    method_counts.get(viol.detection_method.value, 0) + 1
                )

        total_audited = len(all_audits)
        pass_rate = round((verdict_counts["PASS"] / total_audited) * 100.0, 2) if total_audited else 0.0
        avg_latency = round(sum(latencies) / len(latencies), 2) if latencies else 0.0

        category_dist = [
            CategoryDistributionItem(
                category=cat,
                count=cnt,
                percentage=round((cnt / total_violations) * 100.0, 1) if total_violations else 0.0,
            )
            for cat, cnt in category_counts.most_common()
        ]

        top_rules = [
            RuleStatItem(
                rule_id=rid,
                rule_name=self._catalog_map[rid].name if rid in self._catalog_map else None,
                severity=rule_severity.get(rid, Severity.MEDIUM),
                count=cnt,
            )
            for rid, cnt in rule_counts.most_common()
        ]

        agent_stats = [
            AgentStatItem(
                agent_id=aid,
                total_calls=stats["total"],
                pass_count=stats["PASS"],
                fail_count=stats["FAIL"],
                review_count=stats["REVIEW"],
                violation_count=stats["violations"],
                fail_rate=round((stats["FAIL"] / stats["total"]) * 100.0, 1)
                if stats["total"]
                else 0.0,
            )
            for aid, stats in sorted(
                agent_buckets.items(),
                key=lambda kv: (-kv[1]["violations"], -kv[1]["FAIL"], kv[0]),
            )
        ]

        daily_trends = [
            DailyTrendItem(
                date=day_str,
                total_calls=stats["total"],
                pass_count=stats["PASS"],
                fail_count=stats["FAIL"],
                review_count=stats["REVIEW"],
                violation_count=stats["violations"],
            )
            for day_str, stats in sorted(daily_buckets.items())
        ]

        return AnalyticsSummaryResponse(
            total_calls_ingested=total_calls_ingested,
            total_calls_audited=total_audited,
            total_violations=total_violations,
            pass_rate=pass_rate,
            avg_processing_time_ms=avg_latency,
            pending_review_count=pending_review_count,
            human_reviewed_count=human_reviewed_count,
            verdict_distribution=verdict_counts,
            detection_method_counts=method_counts,
            category_distribution=category_dist,
            top_violated_rules=top_rules,
            agent_stats=agent_stats,
            daily_trends=daily_trends,
        )
