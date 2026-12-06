import { useState } from "react";
import { FilePlus2, Loader2, Sparkles, X } from "lucide-react";
import { ApiClientError, vigilApi } from "../api/client";
import { SAMPLE_DEMO_CALLS } from "../data/sampleCalls";

export function SampleCallActions({ onCompleted }: { onCompleted: () => void }) {
  const [seeding, setSeeding] = useState(false);
  const [modalOpen, setModalOpen] = useState(false);
  const [jsonInput, setJsonInput] = useState(() =>
    JSON.stringify(SAMPLE_DEMO_CALLS[0], null, 2),
  );
  const [submitting, setSubmitting] = useState(false);
  const [feedback, setFeedback] = useState<{ type: "ok" | "err"; text: string } | null>(null);

  const handleLoadSamples = async () => {
    setSeeding(true);
    setFeedback(null);
    try {
      let auditedCount = 0;
      for (const sample of SAMPLE_DEMO_CALLS) {
        await vigilApi.ingestCall(sample);
        await vigilApi.runSyncAudit(String(sample.call_id));
        auditedCount += 1;
      }
      setFeedback({ type: "ok", text: `Ingested and audited ${auditedCount} sample calls.` });
      onCompleted();
    } catch (err) {
      const msg = err instanceof ApiClientError ? err.message : "Failed to load sample calls.";
      setFeedback({ type: "err", text: msg });
    } finally {
      setSeeding(false);
    }
  };

  const handleCustomSubmit = async () => {
    setSubmitting(true);
    setFeedback(null);
    try {
      const parsed = JSON.parse(jsonInput) as Record<string, unknown>;
      if (!parsed.call_id) {
        throw new Error("Payload must include call_id");
      }
      await vigilApi.ingestCall(parsed);
      await vigilApi.runSyncAudit(String(parsed.call_id), true);
      setModalOpen(false);
      setFeedback({ type: "ok", text: `Audited call ${String(parsed.call_id)}.` });
      onCompleted();
    } catch (err) {
      const msg =
        err instanceof Error ? err.message : "Failed to ingest and audit call payload.";
      setFeedback({ type: "err", text: msg });
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="flex flex-wrap items-center gap-2">
      <button
        type="button"
        onClick={() => void handleLoadSamples()}
        disabled={seeding}
        className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs font-semibold text-slate-700 shadow-xs transition hover:bg-slate-50 disabled:opacity-50"
      >
        {seeding ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Sparkles className="h-3.5 w-3.5 text-indigo-600" />}
        Load Demo Calls
      </button>

      <button
        type="button"
        onClick={() => {
          setFeedback(null);
          setModalOpen(true);
        }}
        className="inline-flex items-center gap-1.5 rounded-lg bg-indigo-600 px-3 py-1.5 text-xs font-semibold text-white shadow-xs transition hover:bg-indigo-500"
      >
        <FilePlus2 className="h-3.5 w-3.5" />
        Ingest &amp; Audit Call
      </button>

      {feedback && (
        <span
          className={`text-xs font-medium ${
            feedback.type === "ok" ? "text-emerald-700" : "text-rose-600"
          }`}
        >
          {feedback.text}
        </span>
      )}

      {modalOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/50 p-4">
          <div className="w-full max-w-2xl rounded-xl bg-white shadow-xl ring-1 ring-slate-200">
            <div className="flex items-center justify-between border-b border-slate-200 px-5 py-3.5">
              <h3 className="text-sm font-semibold text-slate-900">
                Submit Call Transcript JSON for Hybrid Audit
              </h3>
              <button
                type="button"
                onClick={() => setModalOpen(false)}
                className="rounded p-1 text-slate-400 hover:bg-slate-100 hover:text-slate-700"
              >
                <X className="h-4 w-4" />
              </button>
            </div>
            <div className="space-y-3 p-5">
              <textarea
                value={jsonInput}
                onChange={(e) => setJsonInput(e.target.value)}
                rows={15}
                className="w-full rounded-lg border border-slate-300 bg-slate-50 p-3 font-mono text-xs text-slate-800 focus:border-indigo-500 focus:outline-none"
              />
              {feedback?.type === "err" && (
                <div className="rounded-md bg-rose-50 px-3 py-2 text-xs text-rose-700">
                  {feedback.text}
                </div>
              )}
              <div className="flex justify-end gap-2">
                <button
                  type="button"
                  onClick={() => setModalOpen(false)}
                  className="rounded-lg border border-slate-300 px-3.5 py-2 text-xs font-medium text-slate-700 hover:bg-slate-50"
                >
                  Cancel
                </button>
                <button
                  type="button"
                  onClick={() => void handleCustomSubmit()}
                  disabled={submitting}
                  className="inline-flex items-center gap-1.5 rounded-lg bg-indigo-600 px-4 py-2 text-xs font-semibold text-white hover:bg-indigo-500 disabled:opacity-50"
                >
                  {submitting && <Loader2 className="h-3.5 w-3.5 animate-spin" />}
                  Run Audit
                </button>
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
