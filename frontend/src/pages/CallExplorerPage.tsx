import { useCallback, useEffect, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { RefreshCw, Search } from "lucide-react";
import { vigilApi } from "../api/client";
import {
  DetectionMethodBadge,
  SeverityBadge,
  VerdictBadge,
  formatSeconds,
} from "../components/Badges";
import { SampleCallActions } from "../components/SampleCallActions";
import type { AuditSummaryItem, Verdict } from "../types/vigil";

const VERDICT_TABS: Array<{ label: string; value: Verdict | "" }> = [
  { label: "All Calls", value: "" },
  { label: "FAIL", value: "FAIL" },
  { label: "REVIEW", value: "REVIEW" },
  { label: "PASS", value: "PASS" },
];

export function CallExplorerPage() {
  const [searchParams] = useSearchParams();
  const [items, setItems] = useState<AuditSummaryItem[]>([]);
  const [verdictCounts, setVerdictCounts] = useState<Record<string, number>>({});
  const [total, setTotal] = useState(0);
  const [verdictFilter, setVerdictFilter] = useState<Verdict | "">("");
  const [searchInput, setSearchInput] = useState("");
  const [agentFilter, setAgentFilter] = useState(() => searchParams.get("agent") ?? "");
  const [policyFilter, setPolicyFilter] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const fetchCalls = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await vigilApi.listAudits({
        verdict: verdictFilter,
        search: searchInput.trim() || undefined,
        agent_id: agentFilter.trim() || undefined,
        policy_version: policyFilter.trim() || undefined,
        limit: 100,
      });
      setItems(res.items);
      setTotal(res.total);
      setVerdictCounts(res.verdict_counts);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load audited calls.");
    } finally {
      setLoading(false);
    }
  }, [verdictFilter, searchInput, agentFilter, policyFilter]);

  useEffect(() => {
    void fetchCalls();
  }, [fetchCalls]);

  const totalAcrossVerdicts =
    (verdictCounts.PASS ?? 0) + (verdictCounts.FAIL ?? 0) + (verdictCounts.REVIEW ?? 0);

  return (
    <div className="space-y-5">
      <div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-center">
        <div>
          <h1 className="text-xl font-bold text-slate-900">Call Explorer</h1>
          <p className="text-sm text-slate-500">
            Search, filter, and inspect voice-agent transcripts alongside deterministic and ML verdicts.
          </p>
        </div>
        <SampleCallActions onCompleted={() => void fetchCalls()} />
      </div>

      {/* Filters Bar */}
      <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-2xs space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="inline-flex rounded-lg bg-slate-100 p-1">
            {VERDICT_TABS.map((tab) => {
              const count =
                tab.value === "" ? totalAcrossVerdicts : (verdictCounts[tab.value] ?? 0);
              const active = verdictFilter === tab.value;
              return (
                <button
                  key={tab.label}
                  type="button"
                  onClick={() => setVerdictFilter(tab.value)}
                  className={`rounded-md px-3 py-1.5 text-xs font-semibold transition ${
                    active
                      ? "bg-white text-slate-900 shadow-xs"
                      : "text-slate-600 hover:text-slate-900"
                  }`}
                >
                  {tab.label}
                  <span className="ml-1.5 rounded bg-slate-200/70 px-1.5 py-0.5 text-[10px] text-slate-700">
                    {count}
                  </span>
                </button>
              );
            })}
          </div>

          <button
            type="button"
            onClick={() => void fetchCalls()}
            className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
          >
            <RefreshCw className="h-3.5 w-3.5" />
            Refresh
          </button>
        </div>

        <div className="grid gap-3 md:grid-cols-4">
          <div className="relative md:col-span-2">
            <Search className="pointer-events-none absolute top-2.5 left-3 h-4 w-4 text-slate-400" />
            <input
              type="text"
              value={searchInput}
              onChange={(e) => setSearchInput(e.target.value)}
              placeholder="Search call_id, agent_id, rule (POL-001 / INV-001), or evidence..."
              className="w-full rounded-lg border border-slate-300 bg-white py-2 pr-3 pl-9 text-xs text-slate-900 placeholder:text-slate-400 focus:border-indigo-500 focus:outline-none"
            />
          </div>
          <input
            type="text"
            value={agentFilter}
            onChange={(e) => setAgentFilter(e.target.value)}
            placeholder="Filter exact Agent ID..."
            className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-xs text-slate-900 placeholder:text-slate-400 focus:border-indigo-500 focus:outline-none"
          />
          <input
            type="text"
            value={policyFilter}
            onChange={(e) => setPolicyFilter(e.target.value)}
            placeholder="Policy version (e.g. v1.0.0)"
            className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-xs text-slate-900 placeholder:text-slate-400 focus:border-indigo-500 focus:outline-none"
          />
        </div>
      </div>

      {error && (
        <div className="rounded-lg border border-rose-200 bg-rose-50 p-4 text-sm text-rose-700">
          {error}
        </div>
      )}

      {/* Results Table */}
      <div className="overflow-hidden rounded-xl border border-slate-200 bg-white shadow-2xs">
        <div className="border-b border-slate-200 px-5 py-3 text-xs font-medium text-slate-500">
          Showing {items.length} of {total} audited calls
        </div>

        {loading ? (
          <div className="p-8 text-center text-sm text-slate-500">Loading calls...</div>
        ) : items.length === 0 ? (
          <div className="p-10 text-center text-sm text-slate-500">
            No calls match the selected filters.
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="bg-slate-50 text-xs uppercase text-slate-500">
                <tr>
                  <th className="px-5 py-3 font-medium">Call / Audit ID</th>
                  <th className="px-5 py-3 font-medium">Agent &amp; Policy</th>
                  <th className="px-5 py-3 font-medium">Verdict</th>
                  <th className="px-5 py-3 font-medium">Violations &amp; Severity</th>
                  <th className="px-5 py-3 font-medium">Detection Track</th>
                  <th className="px-5 py-3 font-medium">Turns / Duration</th>
                  <th className="px-5 py-3 font-medium text-right">Details</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-200">
                {items.map((item) => (
                  <tr key={item.audit_id} className="hover:bg-slate-50/80">
                    <td className="px-5 py-3.5">
                      <Link
                        to={`/calls/${encodeURIComponent(item.call_id)}`}
                        className="font-mono text-xs font-bold text-indigo-600 hover:text-indigo-500"
                      >
                        {item.call_id}
                      </Link>
                      <div className="mt-0.5 font-mono text-[11px] text-slate-400">
                        {item.audit_id}
                      </div>
                    </td>
                    <td className="px-5 py-3.5">
                      <div className="text-xs font-medium text-slate-800">
                        {item.agent_id ?? "—"}
                      </div>
                      <div className="mt-0.5 font-mono text-[11px] text-slate-400">
                        {item.policy_version} · {item.model_version}
                      </div>
                    </td>
                    <td className="px-5 py-3.5">
                      <div className="flex flex-col items-start gap-1">
                        <VerdictBadge verdict={item.verdict} />
                        {item.original_machine_verdict !== item.verdict && (
                          <span className="text-[10px] text-slate-500">
                            Machine: {item.original_machine_verdict}
                          </span>
                        )}
                      </div>
                    </td>
                    <td className="px-5 py-3.5">
                      <div className="flex flex-wrap items-center gap-1.5">
                        {item.highest_severity && <SeverityBadge severity={item.highest_severity} />}
                        {item.rule_ids.map((rid) => (
                          <span
                            key={rid}
                            className="rounded bg-slate-100 px-1.5 py-0.5 font-mono text-[11px] font-medium text-slate-700"
                          >
                            {rid}
                          </span>
                        ))}
                        {item.violation_count === 0 && (
                          <span className="text-xs text-slate-400">
                            {item.review_reasons.length > 0
                              ? `${item.review_reasons.length} review flag(s)`
                              : "Clean"}
                          </span>
                        )}
                      </div>
                    </td>
                    <td className="px-5 py-3.5">
                      <div className="flex flex-wrap gap-1">
                        {item.detection_methods.length > 0 ? (
                          item.detection_methods.map((m) => (
                            <DetectionMethodBadge key={m} method={m} />
                          ))
                        ) : (
                          <span className="text-xs text-slate-400">Rules / Invariants</span>
                        )}
                      </div>
                    </td>
                    <td className="px-5 py-3.5 text-xs text-slate-600">
                      <div>{item.utterance_count} turns</div>
                      <div className="text-[11px] text-slate-400">
                        {formatSeconds(item.duration_seconds)}
                      </div>
                    </td>
                    <td className="px-5 py-3.5 text-right">
                      <Link
                        to={`/calls/${encodeURIComponent(item.call_id)}`}
                        className="inline-flex items-center rounded-md bg-slate-900 px-2.5 py-1.5 text-xs font-semibold text-white hover:bg-slate-800"
                      >
                        Inspect
                      </Link>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
}
