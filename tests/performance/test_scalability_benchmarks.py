"""Phase 23 scalability, concurrency, large-transcript, and queue backlog tests."""

from __future__ import annotations

import time
from concurrent.futures import ThreadPoolExecutor

from app.schemas import Verdict
from scripts.benchmark import (
    _sample_call_template,
    benchmark_queue_backlog,
    benchmark_sequential_volume,
)


def test_1000_call_deterministic_burst_exceeds_100k_daily_rate() -> None:
    """Verify 1,000-call burst sustains >100k calls/day equivalent throughput with low tail latency."""
    stats = benchmark_sequential_volume("deterministic", 1_000, utterance_count=4)
    assert stats["call_count"] == 1_000
    assert stats["projected_calls_per_day"] >= 500_000
    assert stats["avg_latency_ms"] < 10.0
    assert stats["p99_latency_ms"] < 25.0


def test_baseline_hybrid_1000_call_throughput_and_tail_latency() -> None:
    """Verify baseline TF-IDF hybrid pipeline exceeds 100k calls/day rate on 1,000 calls."""
    stats = benchmark_sequential_volume("baseline", 1_000, utterance_count=4)
    assert stats["call_count"] == 1_000
    assert stats["projected_calls_per_day"] >= 100_000
    assert stats["p95_latency_ms"] < 25.0


def test_large_transcript_200_utterances_stays_fast() -> None:
    """Verify a 200-utterance conversation audits accurately without memory or timeout issues."""
    from ml.evaluation.adversarial_suite import make_pipeline_for_mode

    pipeline = make_pipeline_for_mode("deterministic")
    large_call = _sample_call_template(utterance_count=200)
    started = time.perf_counter()
    res = pipeline.audit_call(large_call)
    elapsed_ms = (time.perf_counter() - started) * 1000.0

    assert res.verdict == Verdict.PASS
    assert elapsed_ms < 250.0


def test_concurrent_workers_and_queue_backlog_drain_without_losses() -> None:
    """Verify concurrent threads and queue backlog drain cleanly with zero dropped jobs."""
    backlog_stats = benchmark_queue_backlog(backlog_size=500, worker_counts=(1, 4))
    assert len(backlog_stats) == 2
    for row in backlog_stats:
        assert row["succeeded_jobs"] == 500
        assert row["lost_jobs"] == 0
        assert row["projected_calls_per_day"] >= 100_000

    # Also verify direct ThreadPool concurrency on shared pipeline yields consistent verdicts.
    from ml.evaluation.adversarial_suite import make_pipeline_for_mode

    shared_pipeline = make_pipeline_for_mode("deterministic")
    template = _sample_call_template(utterance_count=6)
    with ThreadPoolExecutor(max_workers=4) as pool:
        verdicts = list(
            pool.map(
                lambda i: shared_pipeline.audit_call({**template, "call_id": f"CONC_{i}"}).verdict,
                range(100),
            )
        )
    assert verdicts == [Verdict.PASS] * 100
