"""Phase 24 clean-environment packaging, Docker config, and sample evaluation tests."""

from __future__ import annotations

from pathlib import Path
import json

from scripts.evaluate_sample import run_sample_evaluation

ROOT = Path(__file__).resolve().parents[1]


def test_phase24_container_and_documentation_artifacts_exist() -> None:
    """Verify Docker, Compose, Makefile, sample data, README, and SUBMISSION artifacts exist."""
    expected_files = (
        ROOT / "Dockerfile",
        ROOT / ".dockerignore",
        ROOT / "docker-compose.yml",
        ROOT / "frontend" / "Dockerfile",
        ROOT / "frontend" / "nginx.conf",
        ROOT / "Makefile",
        ROOT / "scripts" / "docker-entrypoint.sh",
        ROOT / "scripts" / "evaluate_sample.py",
        ROOT / "scripts" / "benchmark.py",
        ROOT / "sample_data" / "sample_calls.json",
        ROOT / "README.md",
        ROOT / "SUBMISSION.md",
    )
    for file_path in expected_files:
        assert file_path.is_file(), f"Missing Phase 24 artifact: {file_path}"

    sample_calls = json.loads((ROOT / "sample_data" / "sample_calls.json").read_text(encoding="utf-8"))
    assert len(sample_calls) == 10

    submission_words = len((ROOT / "SUBMISSION.md").read_text(encoding="utf-8").split())
    assert submission_words <= 800, f"SUBMISSION.md exceeded 800-word limit ({submission_words} words)"


def test_clean_environment_sample_evaluation_completes_under_three_minutes() -> None:
    """Run Alembic + SQLite + FastAPI sample evaluation end-to-end without remote downloads."""
    summary = run_sample_evaluation(
        dataset_path=ROOT / "sample_data" / "sample_calls.json",
        backend_choice="auto",
    )
    has_deberta = (ROOT / "ml" / "models" / "deberta_v3_compliance" / "model.safetensors").is_file()
    assert summary["within_three_minute_limit"] is True
    assert summary["elapsed_seconds"] < 60.0
    assert summary["analytics"]["total_calls_audited"] == 10
    dist = summary["analytics"]["verdict_distribution"]
    assert dist.get("FAIL", 0) >= 4
    assert dist.get("PASS", 0) >= 3
    assert dist.get("REVIEW", 0) >= 1
    by_id = {c["call_id"]: c for c in summary["calls"]}
    assert by_id["CALL_SAMPLE_001"]["verdict"] == "FAIL"
    assert by_id["CALL_SAMPLE_004"]["verdict"] == "FAIL"
    if has_deberta:
        assert by_id["CALL_SAMPLE_006"]["verdict"] == "FAIL"
    assert by_id["CALL_SAMPLE_007"]["verdict"] == "FAIL"
    assert by_id["CALL_SAMPLE_008"]["verdict"] == "FAIL"
    assert by_id["CALL_SAMPLE_002"]["verdict"] == "PASS"
    assert by_id["CALL_SAMPLE_005"]["verdict"] == "PASS"
    assert by_id["CALL_SAMPLE_010"]["verdict"] == "PASS"
    assert by_id["CALL_SAMPLE_003"]["verdict"] == "REVIEW"
    assert by_id["CALL_SAMPLE_009"]["verdict"] in ("PASS", "REVIEW")
