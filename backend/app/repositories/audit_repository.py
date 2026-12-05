"""Audit result storage abstraction and thread-safe in-memory repository."""

from __future__ import annotations

from threading import RLock
from typing import Protocol

from ..schemas.audit_result import AuditResult, Verdict


class AuditRepository(Protocol):
    """Storage protocol for persisted compliance audit results."""

    def get(self, call_id: str, policy_version: str | None = None) -> AuditResult | None:
        """Retrieve an audit result by call_id and optional policy_version."""
        ...

    def get_by_audit_id(self, audit_id: str) -> AuditResult | None:
        """Retrieve an audit result by its unique audit_id."""
        ...

    def save(self, result: AuditResult) -> AuditResult:
        """Persist or idempotently update an audit result keyed by (call_id, policy_version)."""
        ...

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
        """Return filtered, paginated audit results and total match count."""
        ...


class InMemoryAuditRepository:
    """Thread-safe in-memory AuditResult store indexed by (call_id, policy_version)."""

    def __init__(self) -> None:
        self._lock = RLock()
        self._records: dict[tuple[str, str], AuditResult] = {}
        self._insertion_order: list[tuple[str, str]] = []

    def get(self, call_id: str, policy_version: str | None = None) -> AuditResult | None:
        with self._lock:
            if policy_version is not None:
                found = self._records.get((call_id, policy_version))
                return found.model_copy(deep=True) if found else None

            for key in reversed(self._insertion_order):
                if key[0] == call_id:
                    return self._records[key].model_copy(deep=True)
            return None

    def get_by_audit_id(self, audit_id: str) -> AuditResult | None:
        with self._lock:
            for key in reversed(self._insertion_order):
                rec = self._records[key]
                if rec.audit_id == audit_id:
                    return rec.model_copy(deep=True)
            return None

    def save(self, result: AuditResult) -> AuditResult:
        key = (result.call_id, result.policy_version)
        stored = result.model_copy(deep=True)
        with self._lock:
            if key not in self._records:
                self._insertion_order.append(key)
            else:
                existing = self._records[key]
                # Preserve SYS-008 immutable machine verdict once human review exists.
                if existing.human_reviews or stored.human_reviews:
                    stored = stored.model_copy(
                        update={"original_machine_verdict": existing.original_machine_verdict}
                    )
            self._records[key] = stored
        return stored.model_copy(deep=True)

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
        with self._lock:
            matched: list[AuditResult] = []
            for key in reversed(self._insertion_order):
                rec = self._records[key]
                if call_id is not None and rec.call_id != call_id:
                    continue
                if agent_id is not None and rec.agent_id != agent_id:
                    continue
                if verdict is not None and rec.verdict != verdict:
                    continue
                if policy_version is not None and rec.policy_version != policy_version:
                    continue
                matched.append(rec.model_copy(deep=True))

        total = len(matched)
        return matched[offset : offset + limit], total
