import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { CheckCircle2, Loader2 } from "lucide-react";
import { vigilApi } from "../api/client";
import { VerdictBadge } from "../components/Badges";
import type { ReviewDetailResponse, ReviewQueueItem, Verdict } from "../types/vigil";

export function ReviewQueuePage() {
  const [items, setItems] = useState<ReviewQueueItem[]>([]);
  const [pendingOnly, setPendingOnly] = useState(true);
  const [pendingCount, setPendingCount] = useState(0);
  const [reviewedCount, setReviewedCount] = useState(0);
  const [selectedCallId, setSelectedCallId] = useState<string | null>(null);
  const [detail, setDetail] = useState<ReviewDetailResponse | null>(null);
  const [reviewerId, setReviewerId] = useState("REV_COMPLIANCE_01");
  const [decision, setDecision] = useState<Verdict>("PASS");
  const [comments, setComments] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadQueue = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await vigilApi.listReviews({ pending_only: pendingOnly, limit: 50 });
      setItems(res.items);
      setPendingCount(res.pending_count);
      setReviewedCount(res.reviewed_count);
      if (res.items.length > 0 && !res.items.some((i) => i.call_id === selectedCallId)) {
        setSelectedCallId(res.items[0].call_id);
      } else if (res.items.length === 0) {
        setSelectedCallId(null);
        setDetail(null);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load review queue.");
    } finally {
      setLoading(false);
    }
  }, [pendingOnly, selectedCallId]);

  useEffect(() => {
    void loadQueue();
  }, [loadQueue]);

  useEffect(() => {
    if (!selectedCallId) return;
    let active = true;
    vigilApi
      .getReviewDetail(selectedCallId)
      .then((res) => {
        if (active) setDetail(res);
      })
      .catch(() => {
        if (active) setDetail(null);
      });
    return () => {
      active = false;
    };
  }, [selectedCallId]);

  const handleSubmitDecision = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!detail || !reviewerId.trim() || !comments.trim()) return;
    setSubmitting(true);
    setError(null);
    try {
      const updated = await vigilApi.submitReviewDecision(detail.call_id, {
        reviewer_id: reviewerId.trim(),
        decision,
        comments: comments.trim(),
        policy_version: detail.policy_version,
      });
      setDetail(updated);
      setComments("");
      await loadQueue();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to submit decision.");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="space-y-5">
      <div className="flex flex-col justify-between gap-3 sm:flex-row sm:items-center">
        <div>
          <h1 className="text-xl font-bold text-slate-900">Human Review Queue</h1>
          <p className="text-sm text-slate-500">
            Adjudicate borderline or incomplete calls while permanently preserving the machine verdict (SYS-008).
          </p>
        </div>

        <div className="inline-flex rounded-lg bg-slate-200/70 p-1">
          <button
            type="button"
            onClick={() => setPendingOnly(true)}
            className={`rounded-md px-3 py-1.5 text-xs font-semibold ${
              pendingOnly ? "bg-white text-slate-900 shadow-xs" : "text-slate-600"
            }`}
          >
            Pending ({pendingCount})
          </button>
          <button
            type="button"
            onClick={() => setPendingOnly(false)}
            className={`rounded-md px-3 py-1.5 text-xs font-semibold ${
              !pendingOnly ? "bg-white text-slate-900 shadow-xs" : "text-slate-600"
            }`}
          >
            All / History ({reviewedCount})
          </button>
        </div>
      </div>

      {error && (
        <div className="rounded-lg border border-rose-200 bg-rose-50 p-3 text-xs text-rose-700">
          {error}
        </div>
      )}

      <div className="grid gap-6 lg:grid-cols-12">
        <div className="space-y-2.5 lg:col-span-5">
          {loading ? (
            <div className="rounded-xl border border-slate-200 bg-white p-8 text-center text-sm text-slate-500">
              Loading queue...
            </div>
          ) : items.length === 0 ? (
            <div className="rounded-xl border border-slate-200 bg-white p-8 text-center">
              <CheckCircle2 className="mx-auto h-7 w-7 text-emerald-500" />
              <p className="mt-2 text-sm font-medium text-slate-700">Review queue is clear</p>
            </div>
          ) : (
            items.map((item) => (
              <button
                key={item.audit_id}
                type="button"
                onClick={() => setSelectedCallId(item.call_id)}
                className={`w-full rounded-xl border p-4 text-left transition ${
                  selectedCallId === item.call_id
                    ? "border-indigo-500 bg-indigo-50/40 ring-1 ring-indigo-500"
                    : "border-slate-200 bg-white hover:bg-slate-50"
                }`}
              >
                <div className="flex items-center justify-between">
                  <span className="font-mono text-xs font-bold text-slate-900">{item.call_id}</span>
                  <VerdictBadge verdict={item.verdict} />
                </div>
                <div className="mt-1 text-xs text-slate-500">
                  Machine: <strong>{item.original_machine_verdict}</strong> · Policy{" "}
                  <span className="font-mono">{item.policy_version}</span>
                </div>
                {item.review_reasons[0] && (
                  <p className="mt-2 line-clamp-2 text-xs text-slate-700">
                    {item.review_reasons[0]}
                  </p>
                )}
              </button>
            ))
          )}
        </div>

        <div className="lg:col-span-7">
          {detail ? (
            <div className="rounded-xl border border-slate-200 bg-white p-6 shadow-2xs space-y-5">
              <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-200 pb-4">
                <div>
                  <div className="flex items-center gap-2">
                    <h2 className="font-mono text-lg font-bold text-slate-900">{detail.call_id}</h2>
                    <VerdictBadge verdict={detail.verdict} />
                  </div>
                  <div className="mt-1 text-xs text-slate-500">
                    Original Machine Verdict:{" "}
                    <strong className="text-slate-800">{detail.original_machine_verdict}</strong> · Model:{" "}
                    <span className="font-mono">{detail.model_version}</span>
                  </div>
                </div>
                <Link
                  to={`/calls/${encodeURIComponent(detail.call_id)}`}
                  className="text-xs font-semibold text-indigo-600 hover:text-indigo-500"
                >
                  Open Full Transcript →
                </Link>
              </div>

              {detail.audit_result.review_reasons.length > 0 && (
                <div className="rounded-lg border border-amber-200 bg-amber-50 p-3 text-xs text-amber-900">
                  <div className="font-semibold">Flagged Reasons:</div>
                  <ul className="mt-1 list-disc pl-4 space-y-0.5">
                    {detail.audit_result.review_reasons.map((r, i) => (
                      <li key={i}>{r}</li>
                    ))}
                  </ul>
                </div>
              )}

              <form onSubmit={(e) => void handleSubmitDecision(e)} className="space-y-3">
                <div className="grid gap-3 sm:grid-cols-2">
                  <div>
                    <label className="block text-xs font-medium text-slate-700">Reviewer ID</label>
                    <input
                      type="text"
                      required
                      value={reviewerId}
                      onChange={(e) => setReviewerId(e.target.value)}
                      className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-xs"
                    />
                  </div>
                  <div>
                    <label className="block text-xs font-medium text-slate-700">Adjudication Decision</label>
                    <select
                      value={decision}
                      onChange={(e) => setDecision(e.target.value as Verdict)}
                      className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-xs"
                    >
                      <option value="PASS">PASS</option>
                      <option value="FAIL">FAIL</option>
                      <option value="REVIEW">REVIEW</option>
                    </select>
                  </div>
                </div>

                <div>
                  <label className="block text-xs font-medium text-slate-700">Review Rationale</label>
                  <textarea
                    required
                    rows={3}
                    value={comments}
                    onChange={(e) => setComments(e.target.value)}
                    placeholder="Document review justification..."
                    className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-xs"
                  />
                </div>

                <button
                  type="submit"
                  disabled={submitting}
                  className="inline-flex items-center gap-1.5 rounded-lg bg-slate-900 px-4 py-2 text-xs font-semibold text-white hover:bg-slate-800 disabled:opacity-50"
                >
                  {submitting && <Loader2 className="h-3.5 w-3.5 animate-spin" />}
                  Submit Review Decision
                </button>
              </form>

              {detail.human_reviews.length > 0 && (
                <div className="border-t border-slate-200 pt-4 space-y-2">
                  <div className="text-xs font-semibold uppercase tracking-wide text-slate-500">
                    Audit History ({detail.human_reviews.length})
                  </div>
                  {detail.human_reviews.map((hr, idx) => (
                    <div key={idx} className="rounded-lg border border-slate-200 bg-slate-50 p-3 text-xs">
                      <div className="flex items-center justify-between">
                        <span className="font-semibold text-slate-900">{hr.reviewer_id}</span>
                        <VerdictBadge verdict={hr.decision} />
                      </div>
                      <p className="mt-1 text-slate-700">{hr.comments}</p>
                    </div>
                  ))}
                </div>
              )}
            </div>
          ) : (
            <div className="rounded-xl border border-dashed border-slate-300 p-10 text-center text-xs text-slate-500">
              Select a call from the review queue to inspect and record an adjudication decision.
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
