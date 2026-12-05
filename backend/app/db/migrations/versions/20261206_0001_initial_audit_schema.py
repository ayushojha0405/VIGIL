"""Initial VIGIL relational audit schema (calls, utterances, events, audits, violations, reviews).

Revision ID: 0001_initial_audit_schema
Revises: None
Create Date: 2026-12-06 00:15:00
"""

from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0001_initial_audit_schema"
down_revision: Union[str, Sequence[str], None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

JSONType = sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql")


def upgrade() -> None:
    """Create initial PostgreSQL / SQLAlchemy tables, constraints, and indexes."""
    op.create_table(
        "calls",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("call_id", sa.String(length=128), nullable=False),
        sa.Column("agent_id", sa.String(length=128), nullable=False),
        sa.Column("customer_id", sa.String(length=128), nullable=True),
        sa.Column("call_timestamp", sa.DateTime(timezone=True), nullable=True),
        sa.Column("policy_version", sa.String(length=64), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("payload_hash", sa.String(length=128), nullable=True),
        sa.Column("metadata_json", JSONType, nullable=False),
        sa.Column("speakers_json", JSONType, nullable=False),
        sa.Column("raw_payload", JSONType, nullable=False),
        sa.Column("ingested_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_calls")),
        sa.UniqueConstraint("call_id", "policy_version", name="uq_calls_call_policy"),
    )
    op.create_index(op.f("ix_calls_agent_id"), "calls", ["agent_id"], unique=False)
    op.create_index(op.f("ix_calls_call_id"), "calls", ["call_id"], unique=False)
    op.create_index(op.f("ix_calls_ingested_at"), "calls", ["ingested_at"], unique=False)
    op.create_index(op.f("ix_calls_policy_version"), "calls", ["policy_version"], unique=False)
    op.create_index(op.f("ix_calls_status"), "calls", ["status"], unique=False)

    op.create_table(
        "call_utterances",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("call_pk_id", sa.Integer(), nullable=False),
        sa.Column("sequence_index", sa.Integer(), nullable=False),
        sa.Column("speaker", sa.String(length=64), nullable=False),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("timestamp", sa.Float(), nullable=False),
        sa.Column("end_timestamp", sa.Float(), nullable=True),
        sa.Column("utterance_id", sa.String(length=128), nullable=True),
        sa.Column("speaker_id", sa.String(length=128), nullable=True),
        sa.Column("asr_confidence", sa.Float(), nullable=True),
        sa.Column("metadata_json", JSONType, nullable=False),
        sa.ForeignKeyConstraint(
            ["call_pk_id"],
            ["calls.id"],
            name=op.f("fk_call_utterances_call_pk_id_calls"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_call_utterances")),
        sa.UniqueConstraint("call_pk_id", "sequence_index", name="uq_call_utterances_seq"),
    )
    op.create_index(
        op.f("ix_call_utterances_call_pk_id"), "call_utterances", ["call_pk_id"], unique=False
    )

    op.create_table(
        "call_events",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("call_pk_id", sa.Integer(), nullable=False),
        sa.Column("sequence_index", sa.Integer(), nullable=False),
        sa.Column("event_type", sa.String(length=128), nullable=False),
        sa.Column("timestamp", sa.Float(), nullable=False),
        sa.Column("event_id", sa.String(length=128), nullable=True),
        sa.Column("source", sa.String(length=64), nullable=False),
        sa.Column("verified", sa.Boolean(), nullable=True),
        sa.Column("metadata_json", JSONType, nullable=False),
        sa.ForeignKeyConstraint(
            ["call_pk_id"],
            ["calls.id"],
            name=op.f("fk_call_events_call_pk_id_calls"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_call_events")),
        sa.UniqueConstraint("call_pk_id", "sequence_index", name="uq_call_events_seq"),
    )
    op.create_index(op.f("ix_call_events_call_pk_id"), "call_events", ["call_pk_id"], unique=False)
    op.create_index(op.f("ix_call_events_event_type"), "call_events", ["event_type"], unique=False)

    op.create_table(
        "audit_results",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("call_pk_id", sa.Integer(), nullable=True),
        sa.Column("audit_id", sa.String(length=128), nullable=False),
        sa.Column("call_id", sa.String(length=128), nullable=False),
        sa.Column("agent_id", sa.String(length=128), nullable=True),
        sa.Column("verdict", sa.String(length=16), nullable=False),
        sa.Column("original_machine_verdict", sa.String(length=16), nullable=False),
        sa.Column("policy_version", sa.String(length=64), nullable=False),
        sa.Column("model_version", sa.String(length=128), nullable=False),
        sa.Column("review_reasons_json", JSONType, nullable=False),
        sa.Column("audit_timestamp", sa.DateTime(timezone=True), nullable=False),
        sa.Column("processing_time_ms", sa.Float(), nullable=True),
        sa.ForeignKeyConstraint(
            ["call_pk_id"],
            ["calls.id"],
            name=op.f("fk_audit_results_call_pk_id_calls"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_audit_results")),
        sa.UniqueConstraint("audit_id", name=op.f("uq_audit_results_audit_id")),
        sa.UniqueConstraint("call_id", "policy_version", name="uq_audit_results_call_policy"),
    )
    op.create_index(op.f("ix_audit_results_agent_id"), "audit_results", ["agent_id"], unique=False)
    op.create_index(
        op.f("ix_audit_results_audit_timestamp"), "audit_results", ["audit_timestamp"], unique=False
    )
    op.create_index(op.f("ix_audit_results_call_id"), "audit_results", ["call_id"], unique=False)
    op.create_index(op.f("ix_audit_results_call_pk_id"), "audit_results", ["call_pk_id"], unique=False)
    op.create_index(
        op.f("ix_audit_results_policy_version"), "audit_results", ["policy_version"], unique=False
    )
    op.create_index(op.f("ix_audit_results_verdict"), "audit_results", ["verdict"], unique=False)

    op.create_table(
        "violations",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("audit_pk_id", sa.Integer(), nullable=False),
        sa.Column("sequence_index", sa.Integer(), nullable=False),
        sa.Column("rule_id", sa.String(length=64), nullable=False),
        sa.Column("invariant_id", sa.String(length=64), nullable=True),
        sa.Column("category", sa.String(length=64), nullable=False),
        sa.Column("severity", sa.String(length=32), nullable=False),
        sa.Column("detection_method", sa.String(length=32), nullable=False),
        sa.Column("utterance_index", sa.Integer(), nullable=True),
        sa.Column("speaker", sa.String(length=64), nullable=True),
        sa.Column("timestamp", sa.Float(), nullable=True),
        sa.Column("evidence_text", sa.Text(), nullable=False),
        sa.Column("confidence", sa.Float(), nullable=False),
        sa.Column("explanation", sa.Text(), nullable=False),
        sa.Column("metadata_json", JSONType, nullable=False),
        sa.ForeignKeyConstraint(
            ["audit_pk_id"],
            ["audit_results.id"],
            name=op.f("fk_violations_audit_pk_id_audit_results"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_violations")),
    )
    op.create_index(op.f("ix_violations_audit_pk_id"), "violations", ["audit_pk_id"], unique=False)
    op.create_index(op.f("ix_violations_category"), "violations", ["category"], unique=False)
    op.create_index(op.f("ix_violations_invariant_id"), "violations", ["invariant_id"], unique=False)
    op.create_index(op.f("ix_violations_rule_id"), "violations", ["rule_id"], unique=False)
    op.create_index(op.f("ix_violations_severity"), "violations", ["severity"], unique=False)

    op.create_table(
        "event_issues",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("audit_pk_id", sa.Integer(), nullable=False),
        sa.Column("sequence_index", sa.Integer(), nullable=False),
        sa.Column("invariant_id", sa.String(length=64), nullable=False),
        sa.Column("issue_type", sa.String(length=64), nullable=False),
        sa.Column("severity", sa.String(length=32), nullable=False),
        sa.Column("message", sa.Text(), nullable=False),
        sa.Column("event_types_json", JSONType, nullable=False),
        sa.Column("timestamps_json", JSONType, nullable=False),
        sa.ForeignKeyConstraint(
            ["audit_pk_id"],
            ["audit_results.id"],
            name=op.f("fk_event_issues_audit_pk_id_audit_results"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_event_issues")),
    )
    op.create_index(op.f("ix_event_issues_audit_pk_id"), "event_issues", ["audit_pk_id"], unique=False)
    op.create_index(
        op.f("ix_event_issues_invariant_id"), "event_issues", ["invariant_id"], unique=False
    )

    op.create_table(
        "semantic_predictions",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("audit_pk_id", sa.Integer(), nullable=False),
        sa.Column("sequence_index", sa.Integer(), nullable=False),
        sa.Column("utterance_index", sa.Integer(), nullable=False),
        sa.Column("speaker", sa.String(length=64), nullable=False),
        sa.Column("timestamp", sa.Float(), nullable=False),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("predicted_label", sa.String(length=64), nullable=False),
        sa.Column("confidence", sa.Float(), nullable=False),
        sa.Column("probabilities_json", JSONType, nullable=False),
        sa.Column("requires_review", sa.Boolean(), nullable=False),
        sa.ForeignKeyConstraint(
            ["audit_pk_id"],
            ["audit_results.id"],
            name=op.f("fk_semantic_predictions_audit_pk_id_audit_results"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_semantic_predictions")),
    )
    op.create_index(
        op.f("ix_semantic_predictions_audit_pk_id"),
        "semantic_predictions",
        ["audit_pk_id"],
        unique=False,
    )

    op.create_table(
        "human_reviews",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("audit_pk_id", sa.Integer(), nullable=False),
        sa.Column("sequence_index", sa.Integer(), nullable=False),
        sa.Column("reviewer_id", sa.String(length=128), nullable=False),
        sa.Column("decision", sa.String(length=16), nullable=False),
        sa.Column("comments", sa.Text(), nullable=False),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["audit_pk_id"],
            ["audit_results.id"],
            name=op.f("fk_human_reviews_audit_pk_id_audit_results"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_human_reviews")),
    )
    op.create_index(
        op.f("ix_human_reviews_audit_pk_id"), "human_reviews", ["audit_pk_id"], unique=False
    )
    op.create_index(
        op.f("ix_human_reviews_reviewer_id"), "human_reviews", ["reviewer_id"], unique=False
    )


def downgrade() -> None:
    """Drop all tables created by initial VIGIL migration in reverse dependency order."""
    op.drop_table("human_reviews")
    op.drop_table("semantic_predictions")
    op.drop_table("event_issues")
    op.drop_table("violations")
    op.drop_table("audit_results")
    op.drop_table("call_events")
    op.drop_table("call_utterances")
    op.drop_table("calls")
