"""SQLAlchemy/PostgreSQL persistent repositories for calls, events, violations, and audits."""

from __future__ import annotations

import copy
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload, sessionmaker

from ..db.models import (
    AuditResultModel,
    CallEventModel,
    CallModel,
    CallUtteranceModel,
    EventIssueModel,
    HumanReviewModel,
    SemanticPredictionModel,
    ViolationModel,
)
from ..schemas.audit_result import (
    AuditResult,
    ComplianceCategory,
    DetectionMethod,
    HumanReviewRecord,
    SemanticLabel,
    SemanticPrediction,
    Severity,
    Verdict,
    Violation,
)
from ..schemas.call import CallMetadata, CallRecord, CallStatus
from ..schemas.events import CallEvent, EventValidationIssue
from ..schemas.transcript import SpeakerInfo, Utterance


def _ensure_utc(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _call_model_to_record(model: CallModel) -> CallRecord:
    return CallRecord(
        call_id=model.call_id,
        agent_id=model.agent_id,
        customer_id=model.customer_id,
        call_timestamp=_ensure_utc(model.call_timestamp),
        policy_version=model.policy_version,
        metadata=CallMetadata.model_validate(model.metadata_json or {}),
        speakers=[SpeakerInfo.model_validate(item) for item in (model.speakers_json or [])],
        utterances=[
            Utterance(
                speaker=u.speaker,
                text=u.text,
                timestamp=u.timestamp,
                end_timestamp=u.end_timestamp,
                utterance_id=u.utterance_id,
                speaker_id=u.speaker_id,
                asr_confidence=u.asr_confidence,
                metadata=dict(u.metadata_json or {}),
            )
            for u in model.utterances
        ],
        events=[
            CallEvent(
                event_type=ev.event_type,
                timestamp=ev.timestamp,
                event_id=ev.event_id,
                source=ev.source,
                verified=ev.verified,
                metadata=dict(ev.metadata_json or {}),
            )
            for ev in model.events
        ],
        status=CallStatus(model.status),
        ingested_at=_ensure_utc(model.ingested_at) or datetime.now(timezone.utc),
        payload_hash=model.payload_hash,
        raw_payload=copy.deepcopy(model.raw_payload or {}),
    )


def _audit_model_to_schema(model: AuditResultModel) -> AuditResult:
    return AuditResult(
        audit_id=model.audit_id,
        call_id=model.call_id,
        agent_id=model.agent_id,
        verdict=Verdict(model.verdict),
        original_machine_verdict=Verdict(model.original_machine_verdict),
        violations=[
            Violation(
                rule_id=v.rule_id,
                invariant_id=v.invariant_id,
                category=ComplianceCategory(v.category),
                severity=Severity(v.severity),
                detection_method=DetectionMethod(v.detection_method),
                utterance_index=v.utterance_index,
                speaker=v.speaker,
                timestamp=v.timestamp,
                evidence_text=v.evidence_text,
                confidence=v.confidence,
                explanation=v.explanation,
                metadata=dict(v.metadata_json or {}),
            )
            for v in model.violations
        ],
        event_issues=[
            EventValidationIssue(
                invariant_id=ei.invariant_id,
                issue_type=ei.issue_type,
                severity=ei.severity,
                message=ei.message,
                event_types=list(ei.event_types_json or []),
                timestamps=list(ei.timestamps_json or []),
            )
            for ei in model.event_issues
        ],
        semantic_predictions=[
            SemanticPrediction(
                utterance_index=sp.utterance_index,
                speaker=sp.speaker,
                timestamp=sp.timestamp,
                text=sp.text,
                predicted_label=SemanticLabel(sp.predicted_label),
                confidence=sp.confidence,
                probabilities=dict(sp.probabilities_json or {}),
                requires_review=sp.requires_review,
            )
            for sp in model.semantic_predictions
        ],
        review_reasons=list(model.review_reasons_json or []),
        human_reviews=[
            HumanReviewRecord(
                reviewer_id=hr.reviewer_id,
                decision=Verdict(hr.decision),
                comments=hr.comments,
                reviewed_at=_ensure_utc(hr.reviewed_at) or datetime.now(timezone.utc),
            )
            for hr in model.human_reviews
        ],
        policy_version=model.policy_version,
        model_version=model.model_version,
        audit_timestamp=_ensure_utc(model.audit_timestamp) or datetime.now(timezone.utc),
        processing_time_ms=model.processing_time_ms,
    )


class SqlCallRepository:
    """SQLAlchemy/PostgreSQL implementation of CallRepository."""

    def __init__(self, session_factory: sessionmaker[Session]) -> None:
        self._session_factory = session_factory

    def get(self, call_id: str, policy_version: str | None = None) -> CallRecord | None:
        with self._session_factory() as session:
            stmt = (
                select(CallModel)
                .options(selectinload(CallModel.utterances), selectinload(CallModel.events))
                .where(CallModel.call_id == call_id)
            )
            if policy_version is not None:
                stmt = stmt.where(CallModel.policy_version == policy_version)
            else:
                stmt = stmt.order_by(CallModel.ingested_at.desc(), CallModel.id.desc())

            model = session.scalars(stmt).first()
            return _call_model_to_record(model) if model is not None else None

    def save(self, record: CallRecord) -> CallRecord:
        with self._session_factory() as session:
            with session.begin():
                stmt = (
                    select(CallModel)
                    .options(selectinload(CallModel.utterances), selectinload(CallModel.events))
                    .where(
                        CallModel.call_id == record.call_id,
                        CallModel.policy_version == record.policy_version,
                    )
                )
                existing = session.scalars(stmt).first()

                if existing is not None:
                    existing.status = record.status.value
                    existing.payload_hash = record.payload_hash
                    if record.raw_payload:
                        existing.raw_payload = copy.deepcopy(record.raw_payload)
                    existing.metadata_json = record.metadata.model_dump(mode="json")
                    existing.speakers_json = [s.model_dump(mode="json") for s in record.speakers]
                    if len(existing.utterances) != len(record.utterances):
                        existing.utterances = _build_utterance_models(record.utterances)
                    if len(existing.events) != len(record.events):
                        existing.events = _build_event_models(record.events)
                    session.flush()
                    saved_id = existing.id
                else:
                    new_model = CallModel(
                        call_id=record.call_id,
                        agent_id=record.agent_id,
                        customer_id=record.customer_id,
                        call_timestamp=_ensure_utc(record.call_timestamp),
                        policy_version=record.policy_version,
                        status=record.status.value,
                        payload_hash=record.payload_hash,
                        metadata_json=record.metadata.model_dump(mode="json"),
                        speakers_json=[s.model_dump(mode="json") for s in record.speakers],
                        raw_payload=copy.deepcopy(record.raw_payload),
                        ingested_at=_ensure_utc(record.ingested_at) or datetime.now(timezone.utc),
                        utterances=_build_utterance_models(record.utterances),
                        events=_build_event_models(record.events),
                    )
                    session.add(new_model)
                    session.flush()
                    saved_id = new_model.id

            loaded = session.scalars(
                select(CallModel)
                .options(selectinload(CallModel.utterances), selectinload(CallModel.events))
                .where(CallModel.id == saved_id)
            ).one()
            return _call_model_to_record(loaded)

    def list_calls(
        self,
        *,
        agent_id: str | None = None,
        status: CallStatus | None = None,
        policy_version: str | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> tuple[list[CallRecord], int]:
        filters: list[Any] = []
        if agent_id is not None:
            filters.append(CallModel.agent_id == agent_id)
        if status is not None:
            filters.append(CallModel.status == status.value)
        if policy_version is not None:
            filters.append(CallModel.policy_version == policy_version)

        with self._session_factory() as session:
            count_stmt = select(func.count(CallModel.id))
            if filters:
                count_stmt = count_stmt.where(*filters)
            total = int(session.scalar(count_stmt) or 0)

            rows_stmt = (
                select(CallModel)
                .options(selectinload(CallModel.utterances), selectinload(CallModel.events))
                .order_by(CallModel.ingested_at.desc(), CallModel.id.desc())
                .limit(limit)
                .offset(offset)
            )
            if filters:
                rows_stmt = rows_stmt.where(*filters)

            models = list(session.scalars(rows_stmt).all())
            return [_call_model_to_record(m) for m in models], total


class SqlAuditRepository:
    """SQLAlchemy/PostgreSQL implementation of AuditRepository."""

    def __init__(self, session_factory: sessionmaker[Session]) -> None:
        self._session_factory = session_factory

    @staticmethod
    def _base_query() -> Any:
        return select(AuditResultModel).options(
            selectinload(AuditResultModel.violations),
            selectinload(AuditResultModel.event_issues),
            selectinload(AuditResultModel.semantic_predictions),
            selectinload(AuditResultModel.human_reviews),
        )

    def get(self, call_id: str, policy_version: str | None = None) -> AuditResult | None:
        with self._session_factory() as session:
            stmt = self._base_query().where(AuditResultModel.call_id == call_id)
            if policy_version is not None:
                stmt = stmt.where(AuditResultModel.policy_version == policy_version)
            else:
                stmt = stmt.order_by(AuditResultModel.audit_timestamp.desc(), AuditResultModel.id.desc())

            model = session.scalars(stmt).first()
            return _audit_model_to_schema(model) if model is not None else None

    def get_by_audit_id(self, audit_id: str) -> AuditResult | None:
        with self._session_factory() as session:
            stmt = self._base_query().where(AuditResultModel.audit_id == audit_id)
            model = session.scalars(stmt).first()
            return _audit_model_to_schema(model) if model is not None else None

    def save(self, result: AuditResult) -> AuditResult:
        with self._session_factory() as session:
            with session.begin():
                call_pk_id = session.scalar(
                    select(CallModel.id).where(
                        CallModel.call_id == result.call_id,
                        CallModel.policy_version == result.policy_version,
                    )
                )
                existing = session.scalars(
                    self._base_query().where(
                        AuditResultModel.call_id == result.call_id,
                        AuditResultModel.policy_version == result.policy_version,
                    )
                ).first()

                if existing is not None:
                    # SYS-008: preserve original_machine_verdict when human review history is present.
                    preserve_machine = bool(existing.human_reviews or result.human_reviews)
                    existing.call_pk_id = call_pk_id if call_pk_id is not None else existing.call_pk_id
                    existing.audit_id = result.audit_id
                    existing.agent_id = result.agent_id
                    existing.verdict = result.verdict.value
                    if not preserve_machine:
                        existing.original_machine_verdict = result.original_machine_verdict.value
                    existing.model_version = result.model_version
                    existing.review_reasons_json = list(result.review_reasons)
                    existing.audit_timestamp = _ensure_utc(result.audit_timestamp) or datetime.now(timezone.utc)
                    existing.processing_time_ms = result.processing_time_ms

                    existing.violations.clear()
                    existing.event_issues.clear()
                    existing.semantic_predictions.clear()
                    existing.human_reviews.clear()
                    session.flush()

                    existing.violations.extend(_build_violation_models(result.violations))
                    existing.event_issues.extend(_build_event_issue_models(result.event_issues))
                    existing.semantic_predictions.extend(
                        _build_semantic_models(result.semantic_predictions)
                    )
                    existing.human_reviews.extend(_build_review_models(result.human_reviews))
                    session.flush()
                    saved_id = existing.id
                else:
                    new_audit = AuditResultModel(
                        call_pk_id=call_pk_id,
                        audit_id=result.audit_id,
                        call_id=result.call_id,
                        agent_id=result.agent_id,
                        verdict=result.verdict.value,
                        original_machine_verdict=result.original_machine_verdict.value,
                        policy_version=result.policy_version,
                        model_version=result.model_version,
                        review_reasons_json=list(result.review_reasons),
                        audit_timestamp=_ensure_utc(result.audit_timestamp) or datetime.now(timezone.utc),
                        processing_time_ms=result.processing_time_ms,
                        violations=_build_violation_models(result.violations),
                        event_issues=_build_event_issue_models(result.event_issues),
                        semantic_predictions=_build_semantic_models(result.semantic_predictions),
                        human_reviews=_build_review_models(result.human_reviews),
                    )
                    session.add(new_audit)
                    session.flush()
                    saved_id = new_audit.id

            loaded = session.scalars(self._base_query().where(AuditResultModel.id == saved_id)).one()
            return _audit_model_to_schema(loaded)

    def list_audits(
        self,
        *,
        call_id: str | None = None,
        agent_id: str | None = None,
        verdict: Verdict | None = None,
        policy_version: str | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> tuple[list[AuditResult], int]:
        filters: list[Any] = []
        if call_id is not None:
            filters.append(AuditResultModel.call_id == call_id)
        if agent_id is not None:
            filters.append(AuditResultModel.agent_id == agent_id)
        if verdict is not None:
            filters.append(AuditResultModel.verdict == verdict.value)
        if policy_version is not None:
            filters.append(AuditResultModel.policy_version == policy_version)

        with self._session_factory() as session:
            count_stmt = select(func.count(AuditResultModel.id))
            if filters:
                count_stmt = count_stmt.where(*filters)
            total = int(session.scalar(count_stmt) or 0)

            rows_stmt = (
                self._base_query()
                .order_by(AuditResultModel.audit_timestamp.desc(), AuditResultModel.id.desc())
                .limit(limit)
                .offset(offset)
            )
            if filters:
                rows_stmt = rows_stmt.where(*filters)

            models = list(session.scalars(rows_stmt).all())
            return [_audit_model_to_schema(m) for m in models], total


def _build_utterance_models(utterances: list[Utterance]) -> list[CallUtteranceModel]:
    return [
        CallUtteranceModel(
            sequence_index=idx,
            speaker=u.speaker,
            text=u.text,
            timestamp=u.timestamp,
            end_timestamp=u.end_timestamp,
            utterance_id=u.utterance_id,
            speaker_id=u.speaker_id,
            asr_confidence=u.asr_confidence,
            metadata_json=dict(u.metadata),
        )
        for idx, u in enumerate(utterances)
    ]


def _build_event_models(events: list[CallEvent]) -> list[CallEventModel]:
    return [
        CallEventModel(
            sequence_index=idx,
            event_type=ev.event_type,
            timestamp=ev.timestamp,
            event_id=ev.event_id,
            source=ev.source,
            verified=ev.verified,
            metadata_json=dict(ev.metadata),
        )
        for idx, ev in enumerate(events)
    ]


def _build_violation_models(violations: list[Violation]) -> list[ViolationModel]:
    return [
        ViolationModel(
            sequence_index=idx,
            rule_id=v.rule_id,
            invariant_id=v.invariant_id,
            category=v.category.value,
            severity=v.severity.value,
            detection_method=v.detection_method.value,
            utterance_index=v.utterance_index,
            speaker=v.speaker,
            timestamp=v.timestamp,
            evidence_text=v.evidence_text,
            confidence=v.confidence,
            explanation=v.explanation,
            metadata_json=dict(v.metadata),
        )
        for idx, v in enumerate(violations)
    ]


def _build_event_issue_models(issues: list[EventValidationIssue]) -> list[EventIssueModel]:
    return [
        EventIssueModel(
            sequence_index=idx,
            invariant_id=iss.invariant_id,
            issue_type=iss.issue_type,
            severity=iss.severity,
            message=iss.message,
            event_types_json=list(iss.event_types),
            timestamps_json=list(iss.timestamps),
        )
        for idx, iss in enumerate(issues)
    ]


def _build_semantic_models(preds: list[SemanticPrediction]) -> list[SemanticPredictionModel]:
    return [
        SemanticPredictionModel(
            sequence_index=idx,
            utterance_index=p.utterance_index,
            speaker=p.speaker,
            timestamp=p.timestamp,
            text=p.text,
            predicted_label=p.predicted_label.value,
            confidence=p.confidence,
            probabilities_json=dict(p.probabilities),
            requires_review=p.requires_review,
        )
        for idx, p in enumerate(preds)
    ]


def _build_review_models(reviews: list[HumanReviewRecord]) -> list[HumanReviewModel]:
    return [
        HumanReviewModel(
            sequence_index=idx,
            reviewer_id=r.reviewer_id,
            decision=r.decision.value,
            comments=r.comments,
            reviewed_at=_ensure_utc(r.reviewed_at) or datetime.now(timezone.utc),
        )
        for idx, r in enumerate(reviews)
    ]
