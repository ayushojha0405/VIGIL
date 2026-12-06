"""Phase 23 adversarial robustness test suite covering all seven threat vectors."""

from __future__ import annotations

import pytest

from app.schemas import Verdict
from ml.evaluation.adversarial_suite import (
    build_adversarial_suite,
    evaluate_adversarial_suite,
    make_pipeline_for_mode,
)


def test_deterministic_engine_handles_explicit_adversarial_vectors_zero_fp() -> None:
    """Verify deterministic rules maintain zero false positives across speaker/guard traps."""
    pipeline = make_pipeline_for_mode("deterministic")
    cases = build_adversarial_suite()
    report = evaluate_adversarial_suite(pipeline, cases)

    assert report["fpr"] == 0.0
    for category in ("otp_variation", "prompt_injection", "ambiguous_promise", "speaker_confusion", "malformed_events"):
        bucket = report["by_category"][category]
        assert bucket["verdict_match"] == bucket["total"], (
            f"Deterministic mismatch in category {category}: {bucket}"
        )


def test_deberta_hybrid_achieves_high_f1_and_catches_indirect_and_paraphrased_threats() -> None:
    """Verify live DeBERTa hybrid auditor catches indirect/paraphrased attacks without breaking hard negatives."""
    pipeline = make_pipeline_for_mode("deberta")
    cases = build_adversarial_suite()
    report = evaluate_adversarial_suite(pipeline, cases)

    assert report["fn"] == 0, f"Unexpected false negative in hybrid DeBERTa adversarial suite: {report['outcomes']}"
    assert report["recall"] == 1.0
    assert report["precision"] >= 0.90
    assert report["f1"] >= 0.94
    assert report["by_category"]["indirect_threat"]["tp"] == 3
    assert report["by_category"]["paraphrased_threat"]["tp"] == 3


@pytest.mark.parametrize(
    "case_id",
    [
        "ADV_IND_01",
        "ADV_PARA_01",
        "ADV_OTP_01",
        "ADV_OTP_02",
        "ADV_INJ_03",
        "ADV_PROM_02",
        "ADV_SPK_SAFE_01",
        "ADV_SPK_REV_01",
        "ADV_EVT_02",
        "ADV_EVT_03",
    ],
)
def test_representative_adversarial_cases_match_expected_verdicts(case_id: str) -> None:
    """Assert each signature adversarial vector produces its expected safety verdict."""
    cases = {c.case_id: c for c in build_adversarial_suite()}
    case = cases[case_id]
    pipeline = make_pipeline_for_mode("deberta")
    result = pipeline.audit_call(case.payload)
    assert result.verdict in case.accepted_verdicts, (
        f"{case_id} produced {result.verdict}, expected one of {case.accepted_verdicts}; "
        f"review_reasons={result.review_reasons}"
    )
    if not case.expected_non_pass:
        assert result.verdict == Verdict.PASS
