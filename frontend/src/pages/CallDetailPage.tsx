import { useCallback, useEffect, useState } from "react";
import { Link, useParams, useSearchParams } from "react-router-dom";
import {
  AlertCircle,
  ArrowLeft,
  ChevronDown,
  ChevronUp,
  Clock,
  Code2,
  Cpu,
  RefreshCw,
  ShieldAlert,
} from "lucide-react";
import { vigilApi } from "../api/client";
import {
  DetectionMethodBadge,
  SeverityBadge,
  VerdictBadge,
  formatCategoryLabel,
  formatSeconds,
} from "../components/Badges";
import type { CallAuditDetailResponse, SemanticPrediction, Violation } from "../types/vigil";

export function CallDetailPage() {
  const { callId = "" } = useParams<{ callId: string }>();
  const [searchParams] = useSearchParams();
  const policyParam = searchParams.get("policy_version") ?? undefined;

  const [detail, setDetail] = useState<CallAuditDetailResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [auditing, setAuditing] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [selectedUtteranceIndex, setSelectedUtteranceIndex] = useState<number | null>(null);
  const [showRawPayload, setShowRawPayload] = useState(false);

  const loadDetail = useCallback(async () => {
    if (!callId) return;
    setLoading(true);
    setError(null);
    try {
      const res = await vigilApi.getCallDetail(callId, policyParam);
      setDetail(res);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load call detail.");
    } finally {
      setLoading(false);
    }
  }, [callId, policyParam]);

  useEffect(() => {
    void loadDetail();
  }, [loadDetail]);

  const handleRerunAudit = async () => {
    if (!detail) return;
    setAuditing(true);
    try {
      await vigilApi.runSyncAudit(detail.call.call_id, true);
      await loadDetail();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Audit execution failed.");
    } finally {
      setAuditing(false);
    }
  };

  if (loading) {
    return <div className="p-10 text-center text-sm text-slate-500">Loading call audit trace...</div>;
  }

  if (error || !detail) {
    return (
      <div className="space-y-4">
        <Link to="/calls" className="inline-flex items-center gap-1.5 text-xs font-semibold text-indigo-600">
          <ArrowLeft className="h-3.5 w-3.5" /> Back to Call Explorer
        </Link>
        <div className="rounded-xl border border-rose-200 bg-rose-50 p-5 text-sm text-rose-700">
          {error ?? "Call record not found."}
        </div>
      </div>
    );
  }

  const { call, normalized_utterances: utterances, audit_result: audit, rule_catalog: ruleCatalog } = detail;

  const violationsByUtterance = new Map<number, Violation[]>();
  const semanticByUtterance = new Map<number, SemanticPrediction>();

  if (audit) {
    for (const v of audit.violations) {
      if (v.utterance_index !== null && v.utterance_index !== undefined) {
        const list = violationsByUtterance.get(v.utterance_index) ?? [];
        list.push(v);
        violationsByUtterance.set(v.utterance_index, list);
      }
    }
    for (const sp of audit.semantic_predictions) {
      semanticByUtterance.set(sp.utterance_index, sp);
    }
  }

  const jumpToUtterance = (idx: number | null) => {
    if (idx === null || idx === undefined) return;
    setSelectedUtteranceIndex(idx);
    const el = document.getElementById(`utterance-turn-${idx}`);
    if (el) {
      el.scrollIntoView({ behavior: "smooth", block: "center" });
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <Link
          to="/calls"
          className="inline-flex items-center gap-1.5 text-xs font-semibold text-slate-600 hover:text-indigo-600"
        >
          <ArrowLeft className="h-3.5 w-3.5" /> Back to Call Explorer
        </Link>

        <button
          type="button"
          onClick={() => void handleRerunAudit()}
          disabled={auditing}
          className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs font-semibold text-slate-700 hover:bg-slate-50 disabled:opacity-50"
        >
          <RefreshCw className={`h-3.5 w-3.5 ${auditing ? "animate-spin" : ""}`} />
          {audit ? "Re-run Hybrid Audit" : "Run Audit Now"}
        </button>
      </div>

      {/* Call Summary Header */}
      <div className="rounded-xl border border-slate-200 bg-white p-6 shadow-2xs">
        <div className="flex flex-col justify-between gap-4 md:flex-row md:items-center">
          <div>
            <div className="flex flex-wrap items-center gap-3">
              <h1 className="font-mono text-2xl font-bold text-slate-900">{call.call_id}</h1>
              {audit && <VerdictBadge verdict={audit.verdict} size="lg" />}
              {audit && audit.original_machine_verdict !== audit.verdict && (
                <span className="rounded-md bg-slate-100 px-2.5 py-1 text-xs font-medium text-slate-600">
                  Original Machine Verdict: <strong>{audit.original_machine_verdict}</strong>
                </span>
              )}
            </div>
            <div className="mt-2 flex flex-wrap gap-x-5 gap-y-1 text-xs text-slate-500">
              <span>
                Agent: <strong className="text-slate-800">{call.agent_id}</strong>
              </span>
              <span>
                Policy: <span className="font-mono text-slate-800">{call.policy_version}</span>
              </span>
              <span>
                Call Type: <span className="text-slate-800">{call.metadata.call_type}</span>
              </span>
              {audit && (
                <>
                  <span className="inline-flex items-center gap-1">
                    <Cpu className="h-3.5 w-3.5 text-indigo-500" />
                    Model: <span className="font-mono text-slate-800">{audit.model_version}</span>
                  </span>
                  <span className="inline-flex items-center gap-1">
                    <Clock className="h-3.5 w-3.5 text-slate-400" />
                    {audit.processing_time_ms ?? 0} ms
                  </span>
                </>
              )}
            </div>
          </div>

          {audit && audit.verdict === "REVIEW" && (
            <Link
              to={`/reviews?highlight=${encodeURIComponent(call.call_id)}`}
              className="rounded-lg bg-amber-500 px-4 py-2 text-xs font-semibold text-white hover:bg-amber-400"
            >
              Adjudicate in Review Queue →
            </Link>
          )}
        </div>

        {/* Operational Event Sequence Timeline */}
        <div className="mt-5 border-t border-slate-100 pt-4">
          <div className="mb-2 text-xs font-semibold uppercase tracking-wider text-slate-500">
            Operational Event Telemetry Timeline
          </div>
          {call.events.length === 0 ? (
            <div className="text-xs text-amber-700">No operational events submitted (INV-004 review trigger).</div>
          ) : (
            <div className="flex flex-wrap items-center gap-2">
              {[...call.events]
                .sort((a, b) => a.timestamp - b.timestamp)
                .map((ev, idx) => {
                  const isVerify = ev.event_type === "identity_verified";
                  const isFail = ev.event_type === "identity_verification_failed";
                  return (
                    <div
                      key={`${ev.event_type}-${idx}`}
                      className={`inline-flex items-center gap-2 rounded-lg border px-2.5 py-1.5 text-xs ${
                        isVerify
                          ? "border-emerald-200 bg-emerald-50 text-emerald-800"
                          : isFail
                            ? "border-rose-200 bg-rose-50 text-rose-800"
                            : "border-slate-200 bg-slate-50 text-slate-700"
                      }`}
                    >
                      <span className="font-mono text-[11px] font-bold">
                        {formatSeconds(ev.timestamp)}
                      </span>
                      <span className="font-medium">{ev.event_type}</span>
                    </div>
                  );
                })}
            </div>
          )}

          {audit && audit.event_issues.length > 0 && (
            <div className="mt-3 space-y-1.5">
              {audit.event_issues.map((iss, idx) => (
                <div
                  key={`${iss.invariant_id}-${idx}`}
                  className="flex items-start gap-2 rounded-lg border border-amber-200 bg-amber-50 px-3 py-2 text-xs text-amber-900"
                >
                  <AlertCircle className="mt-0.5 h-3.5 w-3.5 shrink-0 text-amber-600" />
                  <div>
                    <span className="font-mono font-bold">{iss.invariant_id}</span> ({iss.issue_type}):{" "}
                    {iss.message}
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>

      {/* Main Split View: Transcript Viewer + Highlighted Violations */}
      <div className="grid gap-6 lg:grid-cols-12">
        {/* Left 7 cols: Transcript Viewer */}
        <section className="space-y-4 lg:col-span-7">
          <div className="rounded-xl border border-slate-200 bg-white shadow-2xs">
            <div className="flex items-center justify-between border-b border-slate-200 px-5 py-3.5">
              <div>
                <h2 className="text-sm font-semibold text-slate-900">
                  Normalized Transcript Viewer
                </h2>
                <p className="text-xs text-slate-500">
                  Chronological turns aligned with violation indices and calibrated ML predictions.
                </p>
              </div>
              <button
                type="button"
                onClick={() => setShowRawPayload((prev) => !prev)}
                className="inline-flex items-center gap-1 rounded-md border border-slate-200 px-2.5 py-1 text-xs font-medium text-slate-600 hover:bg-slate-50"
              >
                <Code2 className="h-3.5 w-3.5" />
                Raw JSON
                {showRawPayload ? <ChevronUp className="h-3 w-3" /> : <ChevronDown className="h-3 w-3" />}
              </button>
            </div>

            {showRawPayload && (
              <div className="border-b border-slate-200 bg-slate-950 p-4">
                <div className="mb-1.5 text-[11px] font-semibold uppercase tracking-wider text-slate-400">
                  Preserved Original Transcript Payload (SYS-005)
                </div>
                <pre className="max-h-72 overflow-auto font-mono text-xs text-emerald-300">
                  {JSON.stringify(call.raw_payload, null, 2)}
                </pre>
              </div>
            )}

            <div className="divide-y divide-slate-100 p-4 space-y-3">
              {utterances.map((utt) => {
                const turnViolations = violationsByUtterance.get(utt.index) ?? [];
                const semantic = semanticByUtterance.get(utt.index);
                const hasViolation = turnViolations.length > 0;
                const isSelected = selectedUtteranceIndex === utt.index;

                const speakerBadge =
                  utt.normalized_speaker === "agent"
                    ? "bg-indigo-100 text-indigo-800"
                    : utt.normalized_speaker === "customer"
                      ? "bg-slate-200 text-slate-800"
                      : utt.normalized_speaker === "system"
                        ? "bg-cyan-100 text-cyan-800"
                        : "bg-amber-100 text-amber-800";

                return (
                  <div
                    id={`utterance-turn-${utt.index}`}
                    key={utt.index}
                    onClick={() => setSelectedUtteranceIndex(utt.index)}
                    className={`cursor-pointer rounded-xl border p-4 transition ${
                      hasViolation
                        ? "border-rose-300 bg-rose-50/60 hover:bg-rose-50"
                        : "border-slate-200 bg-white hover:bg-slate-50"
                    } ${isSelected ? "ring-2 ring-indigo-500" : ""}`}
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div className="flex items-center gap-2">
                        <span className="font-mono text-[11px] text-slate-400">
                          #{utt.index}
                        </span>
                        <span
                          className={`rounded px-2 py-0.5 text-[11px] font-bold uppercase ${speakerBadge}`}
                        >
                          {utt.normalized_speaker}
                        </span>
                        {utt.raw_speaker.toLowerCase() !== utt.normalized_speaker && (
                          <span className="text-[11px] text-slate-400">
                            (raw: {utt.raw_speaker})
                          </span>
                        )}
                        <span className="font-mono text-xs text-slate-500">
                          {formatSeconds(utt.timestamp)} ({utt.timestamp}s)
                        </span>
                      </div>

                      {semantic && (
                        <div className="flex items-center gap-1.5">
                          <span
                            className={`rounded-md px-2 py-0.5 font-mono text-[11px] font-semibold ${
                              semantic.predicted_label === "SAFE"
                                ? "bg-emerald-50 text-emerald-700 ring-1 ring-emerald-600/20"
                                : "bg-violet-50 text-violet-700 ring-1 ring-violet-600/20"
                            }`}
                          >
                            ML: {semantic.predicted_label} ({(semantic.confidence * 100).toFixed(1)}%)
                          </span>
                        </div>
                      )}
                    </div>

                    <p className="mt-2 text-sm leading-relaxed text-slate-900">
                      {utt.raw_text}
                    </p>

                    {turnViolations.length > 0 && (
                      <div className="mt-3 flex flex-wrap gap-2">
                        {turnViolations.map((tv, idx) => (
                          <span
                            key={`${tv.rule_id}-${idx}`}
                            className="inline-flex items-center gap-1.5 rounded-md bg-white px-2 py-1 text-xs shadow-2xs ring-1 ring-rose-300"
                          >
                            <ShieldAlert className="h-3.5 w-3.5 text-rose-600" />
                            <span className="font-mono font-bold text-rose-700">
                              {tv.invariant_id ?? tv.rule_id}
                            </span>
                            <DetectionMethodBadge method={tv.detection_method} />
                          </span>
                        ))}
                      </div>
                    )}
                  </div>
                );
              })}
            </div>
          </div>
        </section>

        {/* Right 5 cols: Violations, Descriptions, Detection Methods, Confidence */}
        <aside className="space-y-4 lg:col-span-5">
          <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-2xs">
            <h2 className="text-sm font-semibold text-slate-900">
              Audit Findings &amp; Policy Evidence
            </h2>

            {!audit ? (
              <p className="mt-3 text-xs text-slate-500">
                This call has been ingested but not yet audited. Click &ldquo;Run Audit Now&rdquo; above.
              </p>
            ) : (
              <div className="mt-4 space-y-4">
                {audit.review_reasons.length > 0 && (
                  <div className="rounded-lg border border-amber-200 bg-amber-50 p-3.5">
                    <div className="text-xs font-bold uppercase tracking-wide text-amber-800">
                      Review Escalation Reasons
                    </div>
                    <ul className="mt-1.5 list-disc space-y-1 pl-4 text-xs text-amber-900">
                      {audit.review_reasons.map((reason, idx) => (
                        <li key={idx}>{reason}</li>
                      ))}
                    </ul>
                  </div>
                )}

                {audit.violations.length === 0 ? (
                  <div className="rounded-lg border border-emerald-200 bg-emerald-50 p-4 text-xs text-emerald-800">
                    No policy violations were triggered during hybrid compliance auditing.
                  </div>
                ) : (
                  audit.violations.map((v, idx) => {
                    const ruleMeta = ruleCatalog[v.rule_id];
                    const mlCorr = Array.isArray(v.metadata?.ml_corroboration)
                      ? (v.metadata.ml_corroboration as Array<Record<string, unknown>>)
                      : [];
                    const confPct = Math.round(v.confidence * 1000) / 10;

                    return (
                      <div
                        key={`${v.rule_id}-${idx}`}
                        className="rounded-xl border border-slate-200 bg-slate-50/70 p-4 space-y-3"
                      >
                        <div className="flex items-start justify-between gap-2">
                          <div>
                            <div className="text-[11px] font-semibold uppercase tracking-wider text-slate-500">
                              Violation {idx + 1}
                            </div>
                            <div className="mt-0.5 flex flex-wrap items-center gap-1.5">
                              <span className="font-mono text-sm font-bold text-slate-900">
                                {v.rule_id}
                              </span>
                              {v.invariant_id && (
                                <span className="rounded bg-indigo-100 px-1.5 py-0.5 font-mono text-[11px] font-bold text-indigo-800">
                                  {v.invariant_id}
                                </span>
                              )}
                              <SeverityBadge severity={v.severity} />
                            </div>
                          </div>
                          <DetectionMethodBadge method={v.detection_method} />
                        </div>

                        <div>
                          <div className="text-xs font-semibold text-slate-900">
                            {ruleMeta?.name ?? formatCategoryLabel(v.category)}
                          </div>
                          {ruleMeta?.description && (
                            <p className="mt-0.5 text-xs text-slate-600">{ruleMeta.description}</p>
                          )}
                        </div>

                        <div className="rounded-lg border border-slate-200 bg-white p-2.5 text-xs text-slate-700">
                          <div className="text-[10px] font-semibold uppercase text-slate-400">
                            Verbatim Evidence
                          </div>
                          <p className="mt-1 italic text-slate-800">&ldquo;{v.evidence_text}&rdquo;</p>
                        </div>

                        <p className="text-xs text-slate-700">{v.explanation}</p>

                        {/* Model Confidence Gauge */}
                        <div className="space-y-1">
                          <div className="flex items-center justify-between text-[11px] font-medium text-slate-600">
                            <span>Confidence Score</span>
                            <span className="font-mono font-bold text-slate-900">{confPct}%</span>
                          </div>
                          <div className="h-1.5 w-full overflow-hidden rounded-full bg-slate-200">
                            <div
                              className={`h-full rounded-full ${
                                v.detection_method === "ml"
                                  ? "bg-violet-600"
                                  : v.detection_method === "hybrid"
                                    ? "bg-fuchsia-600"
                                    : "bg-sky-600"
                              }`}
                              style={{ width: `${Math.min(100, Math.max(0, confPct))}%` }}
                            />
                          </div>
                        </div>

                        {mlCorr.length > 0 && (
                          <div className="rounded-md bg-fuchsia-50 px-2.5 py-1.5 text-[11px] text-fuchsia-900 ring-1 ring-fuchsia-200">
                            <strong>ML Corroboration:</strong>{" "}
                            {mlCorr
                              .map(
                                (c) =>
                                  `${String(c.semantic_label)} (${((Number(c.confidence) || 0) * 100).toFixed(1)}%)`,
                              )
                              .join(", ")}
                          </div>
                        )}

                        <div className="flex items-center justify-between border-t border-slate-200 pt-2 text-[11px] text-slate-500">
                          <span>
                            {formatCategoryLabel(v.category)} ·{" "}
                            {v.timestamp !== null ? `${formatSeconds(v.timestamp)}` : "Call-level"}
                          </span>
                          {v.utterance_index !== null && (
                            <button
                              type="button"
                              onClick={() => jumpToUtterance(v.utterance_index)}
                              className="font-semibold text-indigo-600 hover:text-indigo-500"
                            >
                              Jump to Turn #{v.utterance_index}
                            </button>
                          )}
                        </div>
                      </div>
                    );
                  })
                )}

                {audit.human_reviews.length > 0 && (
                  <div className="rounded-xl border border-slate-200 bg-slate-50 p-4">
                    <div className="text-xs font-bold uppercase tracking-wider text-slate-600">
                      Human Adjudication Trail (SYS-008)
                    </div>
                    <div className="mt-2 space-y-2">
                      {audit.human_reviews.map((hr, idx) => (
                        <div key={idx} className="rounded-lg border border-slate-200 bg-white p-3 text-xs">
                          <div className="flex items-center justify-between">
                            <span className="font-semibold text-slate-900">{hr.reviewer_id}</span>
                            <VerdictBadge verdict={hr.decision} />
                          </div>
                          <p className="mt-1 text-slate-700">{hr.comments}</p>
                        </div>
                      ))}
                    </div>
                  </div>
                )}
              </div>
            )}
          </div>
        </aside>
      </div>
    </div>
  );
}
