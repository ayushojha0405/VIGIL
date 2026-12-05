"""Registry and base interface for VIGIL operational invariants."""

from abc import ABC, abstractmethod

from pydantic import BaseModel, Field

from ..ingestion.preprocessing import PreprocessedCall
from ..schemas.audit_result import Severity, Violation
from ..schemas.events import EventValidationIssue
from .event_validator import EventValidationReport


class InvariantCheckResult(BaseModel):
    """Outcome produced by evaluating a single registered invariant."""

    invariant_id: str
    name: str
    passed: bool
    requires_review: bool = False
    violations: list[Violation] = Field(default_factory=list)
    issues: list[EventValidationIssue] = Field(default_factory=list)
    notes: list[str] = Field(default_factory=list)


class BaseInvariant(ABC):
    """Abstract contract for all verifiable system and operational invariants."""

    invariant_id: str
    name: str
    description: str
    default_severity: Severity

    @abstractmethod
    def evaluate(
        self,
        call: PreprocessedCall,
        event_report: EventValidationReport,
    ) -> InvariantCheckResult:
        """Evaluate this invariant against a preprocessed call and event report."""


class InvariantRegistry:
    """Ordered registry holding active invariant verifiers."""

    def __init__(self) -> None:
        self._invariants: dict[str, BaseInvariant] = {}

    def register(self, invariant: BaseInvariant) -> None:
        """Register or replace an invariant verifier keyed by invariant_id."""
        self._invariants[invariant.invariant_id] = invariant

    def get(self, invariant_id: str) -> BaseInvariant | None:
        """Retrieve a registered invariant by ID."""
        return self._invariants.get(invariant_id)

    def list_invariants(self) -> list[BaseInvariant]:
        """Return all registered invariants in registration order."""
        return list(self._invariants.values())
