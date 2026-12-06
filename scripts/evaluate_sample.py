"""One-command end-to-end VIGIL evaluation script (< 3 minute challenge target)."""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import sys
import tempfile
import time
from typing import Any

import httpx

ROOT = Path(__file__).resolve().parents[1]
BACKEND_DIR = ROOT / "backend"
for path_entry in (str(ROOT), str(BACKEND_DIR)):
    if path_entry not in sys.path:
        sys.path.insert(0, path_entry)

from fastapi.testclient import TestClient  # noqa: E402
from app.core.config import Settings  # noqa: E402
from app.db.migrations_runner import run_migrations  # noqa: E402
from app.main import create_app  # noqa: E402


def _resolve_ml_settings(backend_choice: str, disable_ml: bool) -> tuple[bool, str]:
    """Select local offline ML backend without network downloads."""
    if disable_ml:
        return False, "auto"
    deberta_weights = ROOT / "ml" / "models" / "deberta_v3_compliance" / "model.safetensors"
    baseline_weights = ROOT / "ml" / "models" / "baseline_tfidf_logreg.joblib"
    if backend_choice == "deberta" or (backend_choice == "auto" and deberta_weights.exists()):
        return True, "deberta"
    if backend_choice == "baseline" or (backend_choice == "auto" and baseline_weights.exists()):
        return True, "baseline"
    return False, "auto"


def _evaluate_via_client(client: Any, calls: list[dict[str, Any]], *, api_prefix: str = "/api/v1") -> dict[str, Any]:
    """Ingest, audit, verify review queue, and fetch analytics using an HTTP client."""
    health = client.get("/health")
    health.raise_for_status()

    call_summaries: list[dict[str, Any]] = []
    for payload in calls:
        ingest_resp = client.post(f"{api_prefix}/calls/ingest", json=payload)
        if ingest_resp.status_code not in (200, 201):
            raise RuntimeError(f"Ingest failed for {payload['call_id']}: {ingest_resp.text}")
        audit_resp = client.post(f"{api_prefix}/calls/{payload['call_id']}/audit", params={"force": "true"})
        if audit_resp.status_code != 200:
            raise RuntimeError(f"Audit failed for {payload['call_id']}: {audit_resp.text}")
        audit_data = audit_resp.json()
        call_summaries.append(
            {
                "call_id": audit_data["call_id"],
                "agent_id": audit_data["agent_id"],
                "verdict": audit_data["verdict"],
                "model_version": audit_data["model_version"],
                "rules_triggered": [v["rule_id"] for v in audit_data["violations"]],
                "processing_time_ms": audit_data["processing_time_ms"],
            }
        )

    analytics_resp = client.get(f"{api_prefix}/audits/analytics")
    analytics_resp.raise_for_status()
    analytics = analytics_resp.json()

    queue_resp = client.get(f"{api_prefix}/reviews", params={"pending_only": "true"})
    queue_resp.raise_for_status()
    review_queue = queue_resp.json()

    return {
        "health": health.json(),
        "calls": call_summaries,
        "analytics": analytics,
        "pending_review_total": review_queue["total"],
    }


def run_sample_evaluation(
    *,
    dataset_path: Path,
    api_url: str | None = None,
    backend_choice: str = "auto",
    disable_ml: bool = False,
) -> dict[str, Any]:
    """Execute full end-to-end sample evaluation within a clean environment or live server."""
    started = time.perf_counter()
    os.environ.setdefault("HF_HUB_OFFLINE", "1")
    calls = json.loads(dataset_path.read_text(encoding="utf-8"))

    if api_url:
        base_url = api_url.rstrip("/")
        with httpx.Client(base_url=base_url, timeout=60.0) as client:
            outcome = _evaluate_via_client(client, calls)
        mode_desc = f"remote:{base_url}"
    else:
        ml_enabled, ml_backend = _resolve_ml_settings(backend_choice, disable_ml)
        with tempfile.TemporaryDirectory(prefix="vigil_sample_eval_") as tmp_dir:
            db_path = (Path(tmp_dir) / "vigil_sample_eval.sqlite3").as_posix()
            database_url = f"sqlite+pysqlite:///{db_path}"
            run_migrations(database_url)
            settings = Settings(
                app_env="test",
                storage_backend="database",
                database_url=database_url,
                ml_enabled=ml_enabled,
                ml_backend=ml_backend,
                celery_task_always_eager=True,
                cors_origins=[],
            )
            app = create_app(settings=settings)
            with TestClient(app) as client:
                outcome = _evaluate_via_client(client, calls)
        mode_desc = f"local-sqlite(ml_enabled={ml_enabled},ml_backend={ml_backend})"

    elapsed_s = round(time.perf_counter() - started, 3)
    return {
        "execution_mode": mode_desc,
        "dataset": str(dataset_path),
        "elapsed_seconds": elapsed_s,
        "within_three_minute_limit": elapsed_s < 180.0,
        **outcome,
    }


def main() -> int:
    """CLI entry point for one-command sample evaluation."""
    parser = argparse.ArgumentParser(description="Run end-to-end VIGIL sample evaluation.")
    parser.add_argument(
        "--dataset",
        type=Path,
        default=ROOT / "sample_data" / "sample_calls.json",
    )
    parser.add_argument("--api-url", type=str, default=None)
    parser.add_argument(
        "--backend",
        choices=("auto", "deberta", "baseline"),
        default="auto",
    )
    parser.add_argument("--no-ml", action="store_true")
    parser.add_argument("--output-json", type=Path, default=None)
    args = parser.parse_args()

    summary = run_sample_evaluation(
        dataset_path=args.dataset,
        api_url=args.api_url,
        backend_choice=args.backend,
        disable_ml=args.no_ml,
    )

    print(f"VIGIL End-to-End Sample Evaluation ({summary['execution_mode']})")
    print("-" * 76)
    for row in summary["calls"]:
        rules = ",".join(row["rules_triggered"]) if row["rules_triggered"] else "-"
        print(
            f"  {row['call_id']:<16} {row['agent_id']:<16} "
            f"{row['verdict']:<6} rules=[{rules}]  ({row['processing_time_ms']:.2f} ms)"
        )
    print("-" * 76)
    analytics = summary["analytics"]
    print(
        f"Audited: {analytics['total_calls_audited']} calls | "
        f"Verdicts: {analytics['verdict_distribution']} | "
        f"Violations: {analytics['total_violations']} | "
        f"Pending Review: {summary['pending_review_total']}"
    )
    print(
        f"Completed in {summary['elapsed_seconds']:.3f}s "
        f"(within 180s limit: {summary['within_three_minute_limit']})"
    )

    if args.output_json:
        args.output_json.parent.mkdir(parents=True, exist_ok=True)
        args.output_json.write_text(json.dumps(summary, indent=2), encoding="utf-8")

    return 0 if summary["within_three_minute_limit"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
