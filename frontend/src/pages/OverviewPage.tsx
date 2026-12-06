import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { AlertTriangle, ArrowRight, CheckCircle2, Clock, Database, Server, ShieldAlert } from "lucide-react";
import { vigilApi } from "../api/client";
import { SeverityBadge, VerdictBadge } from "../components/Badges";
import { SampleCallActions } from "../components/SampleCallActions";
import type {
  AuditSummaryItem,
  DatabaseHealthResponse,
  RedisHealthResponse,
} from "../types/vigil";

export function OverviewPage() {
  const [audits, setAudits] = useState<AuditSummaryItem[]>([]);
  const [verdictCounts, setVerdictCounts] = useState<Record<string, number>>({
    PASS: 0,
    FAIL: 0,
    REVIEW: 0,
  });
  const [total, setTotal] = useState(0);
  const [dbHealth, setDbHealth] = useState<DatabaseHealthResponse | null>(null);
  const [redisHealth, setRedisHealth] = useState<RedisHealthResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadData = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [audRes, dbRes, redRes] = await Promise.all([
        vigilApi.listAudits({ limit: 8 }),
        vigilApi.getDbHealth().catch(() => null),
        vigilApi.getRedisHealth().catch(() => null),
      ]);
      setAudits(audRes.items);
      setTotal(audRes.total);
      setVerdictCounts(audRes.verdict_counts);
      setDbHealth(dbRes);
      setRedisHealth(redRes);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load compliance overview.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadData();
  }, [loadData]);

  const passCount = verdictCounts.PASS ?? 0;
  const failCount = verdictCounts.FAIL ?? 0;
  const reviewCount = verdictCounts.REVIEW ?? 0;
  const passRate = total > 0 ? `${Math.round((passCount / total) * 100)}%` : "—";

  return (
    <div className="space-y-6">
      <div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-center">
        <div>
          <h1 className="text-xl font-bold text-slate-900">Compliance Overview</h1>
          <p className="text-sm text-slate-500">
            Real-time deterministic invariant checks, semantic ML findings, and human review posture.
          </p>
        </div>
        <SampleCallActions onCompleted={() => void loadData()} />
      </div>

      {error && (
        <div className="rounded-lg border border-rose-200 bg-rose-50 p-4 text-sm text-rose-700">
          {error}
        </div>
      )}

      {/* KPI Grid */}
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-2xs">
          <div className="flex items-center justify-between text-xs font-medium text-slate-500">
            <span>Audited Calls</span>
            <CheckCircle2 className="h-4 w-4 text-indigo-500" />
          </div>
          <div className="mt-2 text-2xl font-bold text-slate-900">{total}</div>
          <div className="mt-1 text-xs text-slate-500">Pass rate: {passRate}</div>
        </div>

        <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-2xs">
          <div className="flex items-center justify-between text-xs font-medium text-slate-500">
            <span>Failed Compliance</span>
            <ShieldAlert className="h-4 w-4 text-rose-500" />
          </div>
          <div className="mt-2 text-2xl font-bold text-rose-700">{failCount}</div>
          <div className="mt-1 text-xs text-slate-500">Hard rule or confident ML breaches</div>
        </div>

        <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-2xs">
          <div className="flex items-center justify-between text-xs font-medium text-slate-500">
            <span>Review Queue</span>
            <AlertTriangle className="h-4 w-4 text-amber-500" />
          </div>
          <div className="mt-2 text-2xl font-bold text-amber-700">{reviewCount}</div>
          <div className="mt-1 text-xs text-slate-500">Ambiguous or missing telemetry</div>
        </div>

        <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-2xs">
          <div className="flex items-center justify-between text-xs font-medium text-slate-500">
            <span>Infrastructure</span>
            <Database className="h-4 w-4 text-slate-400" />
          </div>
          <div className="mt-2 space-y-1 text-xs">
            <div className="flex items-center justify-between">
              <span className="text-slate-600">Storage Backend</span>
              <span className="font-mono font-semibold text-slate-900">
                {dbHealth?.storage_backend ?? "memory"}
              </span>
            </div>
            <div className="flex items-center justify-between">
              <span className="text-slate-600">Queue Backend</span>
              <span className="font-mono font-semibold text-slate-900">
                {redisHealth?.job_store_backend ?? "memory"}
              </span>
            </div>
          </div>
        </div>
      </div>

      {/* Recent Audits Table */}
      <div className="overflow-hidden rounded-xl border border-slate-200 bg-white shadow-2xs">
        <div className="flex items-center justify-between border-b border-slate-200 px-5 py-3.5">
          <h2 className="text-sm font-semibold text-slate-900">Recent Audited Calls</h2>
          <Link
            to="/calls"
            className="inline-flex items-center gap-1 text-xs font-semibold text-indigo-600 hover:text-indigo-500"
          >
            Open Call Explorer <ArrowRight className="h-3.5 w-3.5" />
          </Link>
        </div>

        {loading ? (
          <div className="p-8 text-center text-sm text-slate-500">Loading audit records...</div>
        ) : audits.length === 0 ? (
          <div className="p-10 text-center">
            <Server className="mx-auto h-8 w-8 text-slate-300" />
            <p className="mt-2 text-sm font-medium text-slate-700">No calls audited yet</p>
            <p className="mt-1 text-xs text-slate-500">
              Click <strong>Load Demo Calls</strong> above or submit a custom transcript JSON payload.
            </p>
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="bg-slate-50 text-xs uppercase text-slate-500">
                <tr>
                  <th className="px-5 py-3 font-medium">Call ID</th>
                  <th className="px-5 py-3 font-medium">Agent</th>
                  <th className="px-5 py-3 font-medium">Verdict</th>
                  <th className="px-5 py-3 font-medium">Violations</th>
                  <th className="px-5 py-3 font-medium">Severity</th>
                  <th className="px-5 py-3 font-medium">Latency</th>
                  <th className="px-5 py-3 font-medium text-right">Inspect</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-200">
                {audits.map((row) => (
                  <tr key={row.audit_id} className="hover:bg-slate-50/80">
                    <td className="px-5 py-3 font-mono text-xs font-semibold text-slate-900">
                      {row.call_id}
                    </td>
                    <td className="px-5 py-3 text-xs text-slate-600">{row.agent_id ?? "—"}</td>
                    <td className="px-5 py-3">
                      <VerdictBadge verdict={row.verdict} />
                    </td>
                    <td className="px-5 py-3 text-xs text-slate-700">
                      {row.violation_count > 0 ? (
                        <div className="flex flex-wrap gap-1">
                          {row.rule_ids.map((rid) => (
                            <span
                              key={rid}
                              className="rounded bg-slate-100 px-1.5 py-0.5 font-mono text-[11px] text-slate-700"
                            >
                              {rid}
                            </span>
                          ))}
                        </div>
                      ) : (
                        <span className="text-slate-400">0</span>
                      )}
                    </td>
                    <td className="px-5 py-3">
                      {row.highest_severity ? (
                        <SeverityBadge severity={row.highest_severity} />
                      ) : (
                        <span className="text-xs text-slate-400">—</span>
                      )}
                    </td>
                    <td className="px-5 py-3 text-xs text-slate-500">
                      <span className="inline-flex items-center gap-1">
                        <Clock className="h-3 w-3" />
                        {row.processing_time_ms != null ? `${row.processing_time_ms} ms` : "—"}
                      </span>
                    </td>
                    <td className="px-5 py-3 text-right">
                      <Link
                        to={`/calls/${encodeURIComponent(row.call_id)}`}
                        className="text-xs font-semibold text-indigo-600 hover:text-indigo-500"
                      >
                        View →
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
