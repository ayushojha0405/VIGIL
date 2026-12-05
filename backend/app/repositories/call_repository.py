"""Call storage abstraction and Phase 6 thread-safe in-memory repository."""

from threading import RLock
from typing import Protocol

from ..schemas.call import CallRecord, CallStatus


class CallRepository(Protocol):
    """Storage protocol for ingested calls, decoupled from concrete persistence."""

    def get(self, call_id: str, policy_version: str | None = None) -> CallRecord | None:
        """Retrieve a call by call_id and optional policy_version."""
        ...

    def save(self, record: CallRecord) -> CallRecord:
        """Persist a new call record keyed by (call_id, policy_version)."""
        ...

    def list_calls(
        self,
        *,
        agent_id: str | None = None,
        status: CallStatus | None = None,
        policy_version: str | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> tuple[list[CallRecord], int]:
        """Return filtered, paginated call records and total match count."""
        ...


class InMemoryCallRepository:
    """Thread-safe in-memory call store for pre-PostgreSQL ingestion phases."""

    def __init__(self) -> None:
        self._lock = RLock()
        self._records: dict[tuple[str, str], CallRecord] = {}
        self._insertion_order: list[tuple[str, str]] = []

    def get(self, call_id: str, policy_version: str | None = None) -> CallRecord | None:
        with self._lock:
            if policy_version is not None:
                record = self._records.get((call_id, policy_version))
                return record.model_copy(deep=True) if record else None

            # When policy_version is omitted, return the most recently ingested version.
            for key in reversed(self._insertion_order):
                if key[0] == call_id:
                    return self._records[key].model_copy(deep=True)
            return None

    def save(self, record: CallRecord) -> CallRecord:
        key = (record.call_id, record.policy_version)
        stored = record.model_copy(deep=True)
        with self._lock:
            if key not in self._records:
                self._insertion_order.append(key)
            self._records[key] = stored
        return stored.model_copy(deep=True)

    def list_calls(
        self,
        *,
        agent_id: str | None = None,
        status: CallStatus | None = None,
        policy_version: str | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> tuple[list[CallRecord], int]:
        with self._lock:
            matched: list[CallRecord] = []
            for key in reversed(self._insertion_order):
                record = self._records[key]
                if agent_id is not None and record.agent_id != agent_id:
                    continue
                if status is not None and record.status != status:
                    continue
                if policy_version is not None and record.policy_version != policy_version:
                    continue
                matched.append(record.model_copy(deep=True))

        total = len(matched)
        page = matched[offset : offset + limit]
        return page, total
