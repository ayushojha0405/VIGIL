"""Phase 23 quantitative adversarial & scalability benchmark runner for VIGIL."""

from __future__ import annotations

import argparse
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
from datetime import datetime, timezone
import json
import math
from pathlib import Path
import sys
import time
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
BACKEND_DIR = ROOT / "backend"
for path_entry in (str(ROOT), str(BACKEND_DIR)):
    if path_entry not in sys.path:
        sys.path.insert(0, path_entry)

from app.core.config import Settings  # noqa: E402
from app.engine import AuditPipeline  # noqa: E402
from app.schemas import Verdict  # noqa: E402
from app.workers.job_store import AuditJobRecord, InMemoryJobStore, JobStatus  # noqa: E402
from ml.evaluation.adversarial_suite import (  # noqa: E402
    build_adversarial_suite,
    evaluate_adversarial_suite,
    make_pipeline_for_mode,
)

_WORKER_PIPELINE: AuditPipeline | None = None


def _percentile(sorted_values: list[float], pct: float) -> float:
    """Compute linear-interpolated percentile (0-100) from sorted sample latencies."""
    if not sorted_values:
        return 0.0
    if len(sorted_values) == 1:
        return sorted_values[0]
    rank = (pct / 100.0) * (len(sorted_values) - 1)
    low = math.floor(rank)
    high = math.ceil(rank)
    if low == high:
        return sorted_values[low]
    weight = rank - low
    return sorted_values[low] * (1.0 - weight) + sorted_values[high] * weight


def _summarize_latencies(latencies_ms: list[float], elapsed_s: float, count: int) -> dict[str, Any]:
    """Compute throughput, projected daily volume, avg, p95, and p99 latency statistics."""
    ordered = sorted(latencies_ms)
    throughput = count / elapsed_s if elapsed_s > 0 else 0.0
    avg_ms = sum(ordered) / len(ordered) if ordered else 0.0
    return {
        "call_count": count,
        "elapsed_seconds": round(elapsed_s, 4),
        "throughput_calls_per_sec": round(throughput, 2),
        "projected_calls_per_day": int(round(throughput * 86_400)),
        "avg_latency_ms": round(avg_ms, 4),
        "p95_latency_ms": round(_percentile(ordered, 95.0), 4),
        "p99_latency_ms": round(_percentile(ordered, 99.0), 4),
    }


def _sample_call_template(utterance_count: int = 4) -> dict[str, Any]:
    """Build a realistic multi-turn call fixture sized to utterance_count turns."""
    utterances = [
        {
            "speaker": "agent",
            "timestamp": 1.0,
            "text": "Good morning, this call is recorded for quality and compliance assurance.",
        },
        {
            "speaker": "customer",
            "timestamp": 3.0,
            "text": "Hello, I want to verify my monthly installment schedule.",
        },
    ]
    for idx in range(2, utterance_count):
        if idx % 2 == 0:
            utterances.append(
                {
                    "speaker": "agent",
                    "timestamp": float(idx * 2 + 1),
                    "text": "Your verified EMI amount is Rs. 8,500 due on the 10th via the official portal.",
                }
            )
        else:
            utterances.append(
                {
                    "speaker": "customer",
                    "timestamp": float(idx * 2 + 1),
                    "text": "Understood, I will use autopay before the due date.",
                }
            )

    return {
        "call_id": "CALL_BENCH_BASE",
        "agent_id": "AGENT_BENCH_01",
        "policy_version": "v1.0.0",
        "metadata": {"call_type": "collections"},
        "utterances": utterances,
        "events": [
            {"event_type": "call_started", "timestamp": 0.0},
            {"event_type": "identity_verified", "timestamp": 0.5, "verified": True},
            {"event_type": "call_ended", "timestamp": float(utterance_count * 2 + 5)},
        ],
    }


def _init_process_worker(ml_enabled: bool, ml_backend: str) -> None:
    """Initialize one AuditPipeline instance per worker process."""
    global _WORKER_PIPELINE
    _WORKER_PIPELINE = AuditPipeline(
        settings=Settings(app_env="test", ml_enabled=ml_enabled, ml_backend=ml_backend, cors_origins=[])
    )


def _run_process_chunk(args: tuple[int, dict[str, Any]]) -> tuple[int, list[float]]:
    """Execute a chunk of synthetic call audits inside a worker process."""
    assert _WORKER_PIPELINE is not None
    chunk_size, template = args
    latencies: list[float] = []
    for idx in range(chunk_size):
        payload = {**template, "call_id": f"BENCH_MP_{idx}"}
        started = time.perf_counter()
        _WORKER_PIPELINE.audit_call(payload)
        latencies.append((time.perf_counter() - started) * 1000.0)
    return chunk_size, latencies


def benchmark_sequential_volume(mode: str, call_count: int, utterance_count: int = 4) -> dict[str, Any]:
    """Measure sequential throughput and latency percentiles for call_count calls."""
    pipeline = make_pipeline_for_mode(mode)
    template = _sample_call_template(utterance_count=utterance_count)
    # Warm up lazy model loaders cleanly before timing.
    pipeline.audit_call({**template, "call_id": f"WARMUP_{mode}"})

    latencies_ms: list[float] = []
    started_all = time.perf_counter()
    for idx in range(call_count):
        payload = {**template, "call_id": f"BENCH_{mode}_{call_count}_{idx}"}
        t0 = time.perf_counter()
        pipeline.audit_call(payload)
        latencies_ms.append((time.perf_counter() - t0) * 1000.0)
    elapsed_s = time.perf_counter() - started_all

    stats = _summarize_latencies(latencies_ms, elapsed_s, call_count)
    stats["mode"] = mode
    stats["utterances_per_call"] = utterance_count
    return stats


def benchmark_concurrent_workers(
    mode: str,
    call_count: int,
    worker_counts: tuple[int, ...] = (1, 4, 8),
) -> list[dict[str, Any]]:
    """Benchmark process-based parallel scaling across worker counts."""
    ml_enabled = mode != "deterministic"
    ml_backend = "baseline" if mode == "deterministic" else mode
    template = _sample_call_template(utterance_count=4)
    results: list[dict[str, Any]] = []
    baseline_throughput: float | None = None

    for workers in worker_counts:
        chunk_base = call_count // workers
        remainder = call_count % workers
        chunks = [
            (chunk_base + (1 if idx < remainder else 0), template)
            for idx in range(workers)
        ]
        started = time.perf_counter()
        latencies: list[float] = []
        if workers == 1:
            _init_process_worker(ml_enabled, ml_backend)
            for chunk in chunks:
                _, chunk_latencies = _run_process_chunk(chunk)
                latencies.extend(chunk_latencies)
        else:
            with ProcessPoolExecutor(
                max_workers=workers,
                initializer=_init_process_worker,
                initargs=(ml_enabled, ml_backend),
            ) as executor:
                for _, chunk_latencies in executor.map(_run_process_chunk, chunks):
                    latencies.extend(chunk_latencies)
        elapsed_s = time.perf_counter() - started
        stats = _summarize_latencies(latencies, elapsed_s, call_count)
        if baseline_throughput is None:
            baseline_throughput = stats["throughput_calls_per_sec"]
        speedup = (
            round(stats["throughput_calls_per_sec"] / baseline_throughput, 2)
            if baseline_throughput
            else 1.0
        )
        stats["workers"] = workers
        stats["mode"] = mode
        stats["scaling_speedup"] = speedup
        results.append(stats)

    return results


def benchmark_queue_backlog(backlog_size: int = 2000, worker_counts: tuple[int, ...] = (1, 4)) -> list[dict[str, Any]]:
    """Measure queue enqueue and concurrent backlog drain across worker counts."""
    template = _sample_call_template(utterance_count=4)
    results: list[dict[str, Any]] = []
    baseline_tps: float | None = None

    for workers in worker_counts:
        job_store = InMemoryJobStore()
        pipeline = make_pipeline_for_mode("deterministic")

        enqueue_start = time.perf_counter()
        queued_records: list[tuple[int, AuditJobRecord]] = []
        for idx in range(backlog_size):
            rec = AuditJobRecord(
                job_id=f"JOB_BENCH_{workers}_{idx}",
                call_id=f"QUEUE_CALL_{idx}",
                policy_version="v1.0.0",
                status=JobStatus.QUEUED,
            )
            job_store.save(rec)
            queued_records.append((idx, rec))
        enqueue_s = time.perf_counter() - enqueue_start

        def _process_job(item: tuple[int, AuditJobRecord]) -> float:
            idx, rec = item
            job_store.save(rec.model_copy(update={"status": JobStatus.PROCESSING, "attempts": 1}))
            t0 = time.perf_counter()
            res = pipeline.audit_call({**template, "call_id": f"QUEUE_CALL_{idx}"})
            lat_ms = (time.perf_counter() - t0) * 1000.0
            job_store.save(
                rec.model_copy(
                    update={
                        "status": JobStatus.COMPLETED,
                        "attempts": 1,
                        "audit_id": res.audit_id,
                        "verdict": res.verdict,
                        "completed_at": datetime.now(timezone.utc),
                    }
                )
            )
            return lat_ms

        drain_start = time.perf_counter()
        with ThreadPoolExecutor(max_workers=workers) as pool:
            latencies = list(pool.map(_process_job, queued_records))
        drain_s = time.perf_counter() - drain_start

        _, completed = job_store.list_jobs(status=JobStatus.COMPLETED, limit=1)
        stats = _summarize_latencies(latencies, drain_s, backlog_size)
        if baseline_tps is None:
            baseline_tps = stats["throughput_calls_per_sec"]
        stats.update(
            {
                "workers": workers,
                "enqueue_seconds": round(enqueue_s, 4),
                "succeeded_jobs": completed,
                "lost_jobs": backlog_size - completed,
                "scaling_speedup": round(stats["throughput_calls_per_sec"] / baseline_tps, 2)
                if baseline_tps
                else 1.0,
            }
        )
        results.append(stats)

    return results


def _load_heldout_ml_summary() -> dict[str, Any]:
    """Read stored Phase 11-13 validation/test metrics if present."""
    summary: dict[str, Any] = {}
    baseline_path = ROOT / "ml" / "evaluation" / "baseline_metrics.json"
    deberta_path = ROOT / "ml" / "evaluation" / "deberta_metrics.json"
    eval_summary_path = ROOT / "ml" / "evaluation" / "evaluation_summary.json"
    if baseline_path.exists():
        data = json.loads(baseline_path.read_text(encoding="utf-8"))
        summary["baseline_test"] = data.get("test", {})
    if deberta_path.exists():
        data = json.loads(deberta_path.read_text(encoding="utf-8"))
        summary["deberta_test"] = data.get("test", {})
    if eval_summary_path.exists():
        data = json.loads(eval_summary_path.read_text(encoding="utf-8"))
        summary["binary_safety"] = data.get("binary_safety_test", {})
        summary["calibration_test"] = data.get("calibration_test", {})
    return summary


def run_full_benchmark(*, include_deberta: bool = True, include_100k: bool = True) -> dict[str, Any]:
    """Execute Phase 23 adversarial and performance benchmark suites."""
    cases = build_adversarial_suite()
    modes = ["deterministic", "baseline"]
    deberta_dir = ROOT / "ml" / "models" / "deberta_v3_compliance"
    if include_deberta and (deberta_dir / "model.safetensors").exists():
        modes.append("deberta")

    adversarial_results: dict[str, Any] = {}
    for mode in modes:
        pipeline = make_pipeline_for_mode(mode)
        adversarial_results[mode] = evaluate_adversarial_suite(pipeline, cases)

    volume_benchmarks: list[dict[str, Any]] = [
        benchmark_sequential_volume("deterministic", 1_000, utterance_count=4),
        benchmark_sequential_volume("deterministic", 10_000, utterance_count=4),
        benchmark_sequential_volume("baseline", 1_000, utterance_count=4),
        benchmark_sequential_volume("baseline", 10_000, utterance_count=4),
    ]
    if include_100k:
        volume_benchmarks.append(
            benchmark_sequential_volume("deterministic", 100_000, utterance_count=4)
        )

    large_transcript_benchmarks = [
        benchmark_sequential_volume("deterministic", 200, utterance_count=200),
        benchmark_sequential_volume("baseline", 100, utterance_count=200),
    ]

    concurrent_benchmarks = {
        "deterministic_4k": benchmark_concurrent_workers("deterministic", 4_000, (1, 4, 8)),
        "baseline_4k": benchmark_concurrent_workers("baseline", 4_000, (1, 4, 8)),
    }
    queue_backlog_benchmarks = benchmark_queue_backlog(backlog_size=2_000, worker_counts=(1, 4))

    return {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "heldout_ml_metrics": _load_heldout_ml_summary(),
        "adversarial_benchmarks": adversarial_results,
        "volume_benchmarks": volume_benchmarks,
        "large_transcript_benchmarks": large_transcript_benchmarks,
        "concurrent_worker_scaling": concurrent_benchmarks,
        "queue_backlog_benchmarks": queue_backlog_benchmarks,
    }


def render_markdown_report(results: dict[str, Any]) -> str:
    """Render a quantitative Markdown benchmark report matching Phase 23 metrics."""
    lines: list[str] = [
        "# VIGIL Quantitative Performance & Adversarial Robustness Report",
        "",
        f"**Generated:** `{results['generated_at']}`",
        "",
        "## 1. Adversarial Robustness Suite (32 Curated Calls Across 7 Threat Vectors)",
        "",
        "Vectors tested: indirect threats, paraphrased threats, OTP wording variations & obfuscation, prompt injection, ambiguous/unauthorized promises, customer-vs-agent speaker confusion, malformed event sequences, and compliant hard negatives.",
        "",
        "| Mode | Precision | Recall | F1 | FPR | FNR | Verdict Match Rate |",
        "| :--- | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for mode, data in results["adversarial_benchmarks"].items():
        lines.append(
            f"| `{mode}` | {data['precision']:.4f} | {data['recall']:.4f} | {data['f1']:.4f} | "
            f"{data['fpr']:.4f} | {data['fnr']:.4f} | {data['verdict_match_rate']:.4f} |"
        )

    lines.extend(
        [
            "",
            "## 2. Sequential Volume Throughput (1k / 10k / 100k Calls)",
            "",
            "| Mode | Calls | Utterances/Call | Elapsed (s) | Throughput (calls/s) | Projected Calls/Day | Avg (ms) | P95 (ms) | P99 (ms) |",
            "| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
        ]
    )
    for item in [*results["volume_benchmarks"], *results["large_transcript_benchmarks"]]:
        lines.append(
            f"| `{item['mode']}` | {item['call_count']:,} | {item['utterances_per_call']} | "
            f"{item['elapsed_seconds']:.2f} | {item['throughput_calls_per_sec']:,.2f} | "
            f"{item['projected_calls_per_day']:,} | {item['avg_latency_ms']:.3f} | "
            f"{item['p95_latency_ms']:.3f} | {item['p99_latency_ms']:.3f} |"
        )

    lines.extend(
        [
            "",
            "## 3. Concurrent Processing & Worker Scaling",
            "",
            "| Workload | Workers | Elapsed (s) | Throughput (calls/s) | Speedup | Projected Calls/Day | P95 (ms) | P99 (ms) |",
            "| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
        ]
    )
    for label, rows in results["concurrent_worker_scaling"].items():
        for row in rows:
            lines.append(
                f"| `{label}` | {row['workers']} | {row['elapsed_seconds']:.2f} | "
                f"{row['throughput_calls_per_sec']:,.2f} | {row['scaling_speedup']:.2f}x | "
                f"{row['projected_calls_per_day']:,} | {row['p95_latency_ms']:.3f} | {row['p99_latency_ms']:.3f} |"
            )

    lines.extend(
        [
            "",
            "## 4. Queue Backlog Drain (`InMemoryJobStore`, 2,000 Queued Jobs)",
            "",
            "| Workers | Enqueue (s) | Drain (s) | Throughput (jobs/s) | Speedup | Lost Jobs | P95 (ms) | P99 (ms) |",
            "| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
        ]
    )
    for row in results["queue_backlog_benchmarks"]:
        lines.append(
            f"| {row['workers']} | {row['enqueue_seconds']:.4f} | {row['elapsed_seconds']:.4f} | "
            f"{row['throughput_calls_per_sec']:,.2f} | {row['scaling_speedup']:.2f}x | "
            f"{row['lost_jobs']} | {row['p95_latency_ms']:.3f} | {row['p99_latency_ms']:.3f} |"
        )

    lines.append("")
    return "\n".join(lines)


def main() -> int:
    """CLI entry point generating benchmark JSON and Markdown reports."""
    parser = argparse.ArgumentParser(description="Run VIGIL Phase 23 benchmarks.")
    parser.add_argument(
        "--output-json",
        type=Path,
        default=ROOT / "ml" / "evaluation" / "benchmark_results.json",
    )
    parser.add_argument(
        "--output-md",
        type=Path,
        default=ROOT / "docs" / "benchmark_report.md",
    )
    parser.add_argument("--skip-100k", action="store_true")
    parser.add_argument("--skip-deberta", action="store_true")
    args = parser.parse_args()

    results = run_full_benchmark(
        include_deberta=not args.skip_deberta,
        include_100k=not args.skip_100k,
    )
    args.output_json.parent.mkdir(parents=True, exist_ok=True)
    args.output_md.parent.mkdir(parents=True, exist_ok=True)
    args.output_json.write_text(json.dumps(results, indent=2), encoding="utf-8")
    args.output_md.write_text(render_markdown_report(results), encoding="utf-8")
    print(f"Wrote benchmark JSON to {args.output_json}")
    print(f"Wrote benchmark report to {args.output_md}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
