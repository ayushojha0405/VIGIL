import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { Search } from "lucide-react";
import { vigilApi } from "../api/client";
import {
  DetectionMethodBadge,
  SeverityBadge,
  VerdictBadge,
  formatCategoryLabel,
  formatSeconds,
} from "../components/Badges";
import type { DetectionMethod, Severity, ViolationExplorerItem } from "../types/vigil";

const SEVERITIES: Array<Severity | ""> = ["", "CRITICAL", "HIGH", "MEDIUM", "LOW"];
const METHODS: Array<DetectionMethod | ""> = ["", "hybrid", "deterministic", "invariant", "ml"];

export function ViolationsPage() {
  const [items, setItems] = useState<ViolationExplorerItem[]>([]);
  const [severityCounts, setSeverityCounts] = useState<Record<string, number>>({});
  const [total, setTotal] = useState(0);
  const [severity, setSeverity] = useState<Severity | "">("");
  const [method, setMethod] = useState<DetectionMethod | "">("");
  const [ruleId, setRuleId] = useState("");
  const [search, setSearch] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadViolations = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await vigilApi.listViolations({
        severity,
        detection_method: method,
        rule_id: ruleId.trim() || undefined,
        search: search.trim() || undefined,
        limit: 100,
      });
      setItems(res.items);
      setTotal(res.total);
      setSeverityCounts(res.severity_counts);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load compliance violations.");
    } finally {
      setLoading(false);
    }
  }, [severity, method, ruleId, search]);

  useEffect(() => {
    void loadViolations();
  }, [loadViolations]);

  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-xl font-bold text-slate-900">Violations Explorer</h1>
        <p className="text-sm text-slate-500">
          Inspect policy breaches, rule descriptions, detection tracks, and model confidence across all calls.
        </p>
      </div>

      {/* Filters */}
      <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-2xs space-y-4">
        <div className="flex flex-wrap gap-2">
          {SEVERITIES.map((sev) => {
            const label = sev === "" ? "All Severities" : sev;
            const count =
              sev === ""
                ? Object.values(severityCounts).reduce((a, b) => a + b, 0)
                : (severityCounts[sev] ?? 0);
            return (
              <button
                key={label}
                type="button"
                onClick={() => setSeverity(sev)}
                className={`rounded-lg px-3 py-1.5 text-xs font-semibold transition ${
                  severity === sev
                    ? "bg-slate-900 text-white"
                    : "bg-slate-100 text-slate-700 hover:bg-slate-200"
                }`}
              >
                {label} ({count})
              </button>
            );
          })}
        </div>

        <div className="grid gap-3 md:grid-cols-3">
          <div className="relative">
            <Search className="pointer-events-none absolute top-2.5 left-3 h-4 w-4 text-slate-400" />
            <input
              type="text"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Search evidence text or call_id..."
              className="w-full rounded-lg border border-slate-300 bg-white py-2 pr-3 pl-9 text-xs focus:border-indigo-500 focus:outline-none"
            />
          </div>
          <select
            value={method}
            onChange={(e) => setMethod(e.target.value as DetectionMethod | "")}
            className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-xs text-slate-800 focus:border-indigo-500 focus:outline-none"
          >
            {METHODS.map((m) => (
              <option key={m || "all"} value={m}>
                {m === "" ? "All Detection Methods" : `Method: ${m.toUpperCase()}`}
              </option>
            ))}
          </select>
          <input
            type="text"
            value={ruleId}
            onChange={(e) => setRuleId(e.target.value)}
            placeholder="Filter Rule ID (e.g. POL-001)"
            className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-xs focus:border-indigo-500 focus:outline-none"
          />
        </div>
      </div>

      {error && (
        <div className="rounded-lg border border-rose-200 bg-rose-50 p-4 text-sm text-rose-700">
          {error}
        </div>
      )}

      {/* Violations Cards */}
      <div className="space-y-3">
        <div className="text-xs font-medium text-slate-500">
          Showing {items.length} of {total} violations
        </div>

        {loading ? (
          <div className="rounded-xl border border-slate-200 bg-white p-8 text-center text-sm text-slate-500">
            Loading violations...
          </div>
        ) : items.length === 0 ? (
          <div className="rounded-xl border border-slate-200 bg-white p-10 text-center text-sm text-slate-500">
            No matching violations found.
          </div>
        ) : (
          items.map((item, idx) => (
            <div
              key={`${item.audit_id}-${item.rule_id}-${idx}`}
              className="rounded-xl border border-slate-200 bg-white p-5 shadow-2xs transition hover:border-slate-300"
            >
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex flex-wrap items-center gap-2">
                  <Link
                    to={`/calls/${encodeURIComponent(item.call_id)}`}
                    className="font-mono text-sm font-bold text-indigo-600 hover:text-indigo-500"
                  >
                    {item.call_id}
                  </Link>
                  <VerdictBadge verdict={item.verdict} />
                  <span className="font-mono text-xs font-bold text-slate-800">{item.rule_id}</span>
                  {item.invariant_id && (
                    <span className="rounded bg-indigo-50 px-1.5 py-0.5 font-mono text-[11px] font-semibold text-indigo-700">
                      {item.invariant_id}
                    </span>
                  )}
                  <SeverityBadge severity={item.severity} />
                  <DetectionMethodBadge method={item.detection_method} />
                </div>

                <div className="text-xs text-slate-500">
                  Confidence:{" "}
                  <strong className="font-mono text-slate-900">
                    {(item.confidence * 100).toFixed(1)}%
                  </strong>
                </div>
              </div>

              <div className="mt-2">
                <span className="text-xs font-semibold text-slate-900">
                  {item.rule_name ?? formatCategoryLabel(item.category)}
                </span>
                {item.rule_description && (
                  <span className="ml-2 text-xs text-slate-500">— {item.rule_description}</span>
                )}
              </div>

              <blockquote className="mt-3 rounded-lg border border-slate-200 bg-slate-50 px-3 py-2 text-xs italic text-slate-800">
                &ldquo;{item.evidence_text}&rdquo;
              </blockquote>

              <div className="mt-2 flex flex-wrap items-center justify-between gap-2 text-xs text-slate-500">
                <span>
                  {item.explanation} ({formatSeconds(item.timestamp)})
                </span>
                <Link
                  to={`/calls/${encodeURIComponent(item.call_id)}`}
                  className="font-semibold text-indigo-600 hover:text-indigo-500"
                >
                  Open Call Transcript →
                </Link>
              </div>
            </div>
          ))
        )}
      </div>
    </div>
  );
}
