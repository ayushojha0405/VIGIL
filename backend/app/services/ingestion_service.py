"""Transcript ingestion service enforcing idempotency and raw payload preservation."""

import copy
import hashlib
import json
from typing import Any

from ..core.exceptions import DuplicateRecordError, NotFoundError
from ..core.logging import get_logger
from ..repositories.call_repository import CallRepository
from ..schemas.call import (
    CallIngestRequest,
    CallIngestResponse,
    CallListResponse,
    CallRecord,
    CallStatus,
)

logger = get_logger("ingestion")


def compute_payload_hash(payload: dict[str, Any]) -> str:
    """Compute a deterministic SHA-256 digest over canonicalized JSON payload."""
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False, default=str)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


class IngestionService:
    """Coordinates call validation, deduplication, and repository persistence."""

    def __init__(self, repository: CallRepository, *, default_policy_version: str = "v1.0.0") -> None:
        self._repository = repository
        self._default_policy_version = default_policy_version

    def ingest_call(
        self,
        payload: CallIngestRequest,
        *,
        raw_payload: dict[str, Any] | None = None,
    ) -> tuple[CallRecord, CallIngestResponse]:
        """Validate, deduplicate, and store an incoming call transcript."""
        raw_copy = copy.deepcopy(raw_payload) if raw_payload is not None else payload.model_dump(mode="json")
        policy_version = (
            payload.policy_version
            if "policy_version" in raw_copy and raw_copy["policy_version"] is not None
            else self._default_policy_version
        )

        # Include resolved policy_version in hash basis so omitted vs explicit matches cleanly.
        hash_basis = dict(raw_copy)
        hash_basis["policy_version"] = policy_version
        payload_hash = compute_payload_hash(hash_basis)

        existing = self._repository.get(payload.call_id, policy_version=policy_version)
        if existing is not None:
            if existing.payload_hash == payload_hash:
                logger.info(
                    "Idempotent duplicate call submission ignored",
                    extra={"call_id": existing.call_id, "policy_version": existing.policy_version},
                )
                return existing, CallIngestResponse(
                    call_id=existing.call_id,
                    policy_version=existing.policy_version,
                    status=existing.status,
                    duplicate=True,
                    utterance_count=len(existing.utterances),
                    event_count=len(existing.events),
                    ingested_at=existing.ingested_at,
                    message="Duplicate submission ignored; existing call record returned.",
                )

            logger.warning(
                "Conflicting duplicate call submission rejected",
                extra={"call_id": payload.call_id, "policy_version": policy_version},
            )
            raise DuplicateRecordError(
                f"Call '{payload.call_id}' under policy '{policy_version}' already exists with different content.",
                details={"call_id": payload.call_id, "policy_version": policy_version},
            )

        record = CallRecord(
            call_id=payload.call_id,
            agent_id=payload.agent_id,
            customer_id=payload.customer_id,
            call_timestamp=payload.call_timestamp,
            policy_version=policy_version,
            metadata=payload.metadata,
            speakers=payload.speakers,
            utterances=payload.utterances,
            events=payload.events,
            status=CallStatus.INGESTED,
            payload_hash=payload_hash,
            raw_payload=raw_copy,
        )
        saved = self._repository.save(record)
        logger.info(
            "Call transcript ingested",
            extra={
                "call_id": saved.call_id,
                "agent_id": saved.agent_id,
                "policy_version": saved.policy_version,
                "utterance_count": len(saved.utterances),
                "event_count": len(saved.events),
            },
        )
        return saved, CallIngestResponse(
            call_id=saved.call_id,
            policy_version=saved.policy_version,
            status=saved.status,
            duplicate=False,
            utterance_count=len(saved.utterances),
            event_count=len(saved.events),
            ingested_at=saved.ingested_at,
            message="Call ingested successfully.",
        )

    def get_call(self, call_id: str, *, policy_version: str | None = None) -> CallRecord:
        """Fetch an ingested call or raise NotFoundError."""
        record = self._repository.get(call_id, policy_version=policy_version)
        if record is None:
            raise NotFoundError(
                f"Call '{call_id}' not found.",
                details={"call_id": call_id, "policy_version": policy_version},
            )
        return record

    def list_calls(
        self,
        *,
        agent_id: str | None = None,
        status: CallStatus | None = None,
        policy_version: str | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> CallListResponse:
        """List stored calls with filtering and pagination."""
        items, total = self._repository.list_calls(
            agent_id=agent_id,
            status=status,
            policy_version=policy_version,
            limit=limit,
            offset=offset,
        )
        return CallListResponse(items=items, total=total, limit=limit, offset=offset)
