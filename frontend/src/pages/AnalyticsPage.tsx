import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Legend,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { Activity, AlertTriangle, CheckCircle2, Clock, RefreshCw, ShieldAlert } from "lucide-react";
import { vigilApi } from "../api/client";
import { SeverityBadge, formatCategoryLabel } from "../components/Badges";
import { SampleCallActions } from "../components/SampleCallActions";
import type { AnalyticsSummaryResponse } from "../types/vigil";

const VERDICT_COLORS: Record<string, string> = {
  PASS: "#10b981",
  FAIL: "#f43f5e",
  REVIEW: "#f59e0b",
};

export function AnalyticsPage() {
  const [data, setData] = useState<AnalyticsSummaryResponse | null>(null);
  const [policyFilter, setPolicyFilter] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadAnalytics = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await vigilApi.getAnalyticsSummary(policyFilter.trim() || undefined);
      setData(res);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load compliance analytics.");
    } finally {
      setLoading(false);
    }
  }, [policyFilter]);

  useEffect(() => {
    void loadAnalytics();
  }, [loadAnalytics]);

  const verdictPieData = data
    ? (["PASS", "FAIL", "REVIEW"] as const)
        .map((name) => ({
          name,
          value: data.verdict_distribution[name] ?? 0,
          color: VERDICT_COLORS[name],
        }))
        .filter((d) => d.value > 0)
    : [];

  const categoryBarData = (data?.category_distribution ?? []).map((item) => ({
    name: formatCategoryLabel(item.category),
    count: item.count,
    percentage: item.percentage,
  }));

  const topRulesData = (data?.top_violated_rules ?? []).slice(0, 8);
  const dailyTrendData = data?.daily_trends ?? [];
  const agentStats = data?.agent_stats ?? [];

  return (
    <div className="space-y-6">
      <div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-center">
        <div>
          <h1 className="text-xl font-bold text-slate-900">Compliance Analytics</h1>
          <p className="text-sm text-slate-500">
            Operational insights across audited calls, rule violations, agent risk profiles, and daily trends.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <input
            type="text"
            value={policyFilter}
            onChange={(e) => setPolicyFilter(e.target.value)}
            placeholder="Policy version (all)"
            className="w-36 rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs focus:border-indigo-500 focus:outline-none"
          />
          <button
            type="button"
            onClick={() => void loadAnalytics()}
            className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
          >
            <RefreshCw className="h-3.5 w-3.5" />
            Refresh
          </button>
          <SampleCallActions onCompleted={() => void loadAnalytics()} />
        </div>
      </div>

      {error && (
        <div className="rounded-lg border border-rose-200 bg-rose-50 p-4 text-sm text-rose-700">
          {error}
        </div>
      )}

      {loading && !data ? (
        <div className="rounded-xl border border-slate-200 bg-white p-10 text-center text-sm text-slate-500">
          Loading compliance analytics...
        </div>
      ) : data && data.total_calls_audited === 0 ? (
        <div className="rounded-xl border border-slate-200 bg-white p-12 text-center">
          <Activity className="mx-auto h-9 w-9 text-slate-300" />
          <p className="mt-3 text-sm font-semibold text-slate-800">No analytics data yet</p>
          <p className="mt-1 text-xs text-slate-500">
            Click <strong>Load Demo Calls</strong> above to populate calls across multiple days and agents.
          </p>
        </div>
      ) : (
        data && (
          <>
            {/* Top KPI Summary */}
            <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
              <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-2xs">
                <div className="flex items-center justify-between text-xs font-medium text-slate-500">
                  <span>Total Calls Audited</span>
                  <CheckCircle2 className="h-4 w-4 text-indigo-500" />
                </div>
                <div className="mt-2 text-2xl font-bold text-slate-900">{data.total_calls_audited}</div>
                <div className="mt-1 text-xs text-slate-500">
                  Pass Rate: <strong className="text-emerald-700">{data.pass_rate}%</strong> · Ingested:{" "}
                  {data.total_calls_ingested}
                </div>
              </div>

              <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-2xs">
                <div className="flex items-center justify-between text-xs font-medium text-slate-500">
                  <span>Total Violations</span>
                  <ShieldAlert className="h-4 w-4 text-rose-500" />
                </div>
                <div className="mt-2 text-2xl font-bold text-rose-700">{data.total_violations}</div>
                <div className="mt-1 text-xs text-slate-500">
                  Fail Calls: {data.verdict_distribution.FAIL ?? 0}
                </div>
              </div>

              <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-2xs">
                <div className="flex items-center justify-between text-xs font-medium text-slate-500">
                  <span>Review Workload</span>
                  <AlertTriangle className="h-4 w-4 text-amber-500" />
                </div>
                <div className="mt-2 text-2xl font-bold text-amber-700">{data.pending_review_count}</div>
                <div className="mt-1 text-xs text-slate-500">
                  Completed human reviews: {data.human_reviewed_count}
                </div>
              </div>

              <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-2xs">
                <div className="flex items-center justify-between text-xs font-medium text-slate-500">
                  <span>Avg Audit Latency</span>
                  <Clock className="h-4 w-4 text-slate-400" />
                </div>
                <div className="mt-2 text-2xl font-bold text-slate-900">
                  {data.avg_processing_time_ms} ms
                </div>
                <div className="mt-1 text-xs text-slate-500">
                  ML Findings: {data.detection_method_counts.ml ?? 0} · Hybrid:{" "}
                  {data.detection_method_counts.hybrid ?? 0}
                </div>
              </div>
            </div>

            {/* Row 1 Charts: Verdict Distribution (Pie) & Daily Violation Trends (Area) */}
            <div className="grid gap-6 lg:grid-cols-12">
              <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-2xs lg:col-span-5">
                <h2 className="text-sm font-semibold text-slate-900">
                  PASS / FAIL / REVIEW Distribution
                </h2>
                <p className="text-xs text-slate-500">Proportional outcomes across audited calls</p>
                <div className="mt-4 h-64 w-full">
                  <ResponsiveContainer width="100%" height="100%">
                    <PieChart>
                      <Pie
                        data={verdictPieData}
                        dataKey="value"
                        nameKey="name"
                        cx="50%"
                        cy="50%"
                        innerRadius={52}
                        outerRadius={84}
                        paddingAngle={3}
                      >
                        {verdictPieData.map((entry) => (
                          <Cell key={entry.name} fill={entry.color} />
                        ))}
                      </Pie>
                      <Tooltip />
                      <Legend verticalAlign="bottom" height={28} />
                    </PieChart>
                  </ResponsiveContainer>
                </div>
              </div>

              <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-2xs lg:col-span-7">
                <h2 className="text-sm font-semibold text-slate-900">Daily Call &amp; Violation Trends</h2>
                <p className="text-xs text-slate-500">
                  Chronological volume of violations vs total audited calls per day
                </p>
                <div className="mt-4 h-64 w-full">
                  <ResponsiveContainer width="100%" height="100%">
                    <AreaChart data={dailyTrendData} margin={{ top: 8, right: 16, left: 0, bottom: 0 }}>
                      <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                      <XAxis dataKey="date" tick={{ fontSize: 11 }} stroke="#64748b" />
                      <YAxis allowDecimals={false} tick={{ fontSize: 11 }} stroke="#64748b" />
                      <Tooltip />
                      <Legend verticalAlign="top" height={28} />
                      <Area
                        type="monotone"
                        dataKey="total_calls"
                        name="Calls Audited"
                        stroke="#6366f1"
                        fill="#e0e7ff"
                        strokeWidth={2}
                      />
                      <Area
                        type="monotone"
                        dataKey="violation_count"
                        name="Violations"
                        stroke="#f43f5e"
                        fill="#ffe4e6"
                        strokeWidth={2}
                      />
                    </AreaChart>
                  </ResponsiveContainer>
                </div>
              </div>
            </div>

            {/* Row 2 Charts: Category Distribution & Most Violated Rules */}
            <div className="grid gap-6 lg:grid-cols-2">
              <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-2xs">
                <h2 className="text-sm font-semibold text-slate-900">
                  Violation Category Distribution
                </h2>
                <p className="text-xs text-slate-500">Policy breaches grouped by compliance domain</p>
                {categoryBarData.length === 0 ? (
                  <p className="mt-10 text-center text-xs text-slate-400">No violations recorded yet.</p>
                ) : (
                  <div className="mt-4 h-64 w-full">
                    <ResponsiveContainer width="100%" height="100%">
                      <BarChart data={categoryBarData} margin={{ top: 8, right: 16, left: 0, bottom: 20 }}>
                        <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                        <XAxis
                          dataKey="name"
                          tick={{ fontSize: 10 }}
                          interval={0}
                          angle={-15}
                          textAnchor="end"
                          stroke="#64748b"
                        />
                        <YAxis allowDecimals={false} tick={{ fontSize: 11 }} stroke="#64748b" />
                        <Tooltip />
                        <Bar dataKey="count" name="Violations" fill="#8b5cf6" radius={[4, 4, 0, 0]} />
                      </BarChart>
                    </ResponsiveContainer>
                  </div>
                )}
              </div>

              <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-2xs">
                <h2 className="text-sm font-semibold text-slate-900">Most Violated Rules</h2>
                <p className="text-xs text-slate-500">Ranked policy rules triggering audit failures</p>
                {topRulesData.length === 0 ? (
                  <p className="mt-10 text-center text-xs text-slate-400">No violated rules yet.</p>
                ) : (
                  <div className="mt-4 h-64 w-full">
                    <ResponsiveContainer width="100%" height="100%">
                      <BarChart
                        data={topRulesData}
                        layout="vertical"
                        margin={{ top: 4, right: 20, left: 10, bottom: 4 }}
                      >
                        <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                        <XAxis type="number" allowDecimals={false} tick={{ fontSize: 11 }} stroke="#64748b" />
                        <YAxis
                          type="category"
                          dataKey="rule_id"
                          tick={{ fontSize: 11 }}
                          width={72}
                          stroke="#64748b"
                        />
                        <Tooltip />
                        <Bar dataKey="count" name="Hits" fill="#f43f5e" radius={[0, 4, 4, 0]} />
                      </BarChart>
                    </ResponsiveContainer>
                  </div>
                )}
              </div>
            </div>

            {/* Agent-Wise Violation Statistics */}
            <div className="overflow-hidden rounded-xl border border-slate-200 bg-white shadow-2xs">
              <div className="flex items-center justify-between border-b border-slate-200 px-5 py-3.5">
                <div>
                  <h2 className="text-sm font-semibold text-slate-900">
                    Agent-Wise Violation Statistics
                  </h2>
                  <p className="text-xs text-slate-500">
                    Per-agent audit verdicts, violation totals, and breach ratios
                  </p>
                </div>
                <div className="flex flex-wrap gap-1.5">
                  {topRulesData.slice(0, 3).map((r) => (
                    <span
                      key={r.rule_id}
                      className="inline-flex items-center gap-1 rounded bg-slate-100 px-2 py-0.5 text-[11px]"
                    >
                      <span className="font-mono font-semibold">{r.rule_id}</span>
                      <SeverityBadge severity={r.severity} />
                    </span>
                  ))}
                </div>
              </div>

              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <thead className="bg-slate-50 uppercase text-slate-500">
                    <tr>
                      <th className="px-5 py-3 font-medium">Agent ID</th>
                      <th className="px-5 py-3 font-medium">Calls</th>
                      <th className="px-5 py-3 font-medium text-emerald-700">PASS</th>
                      <th className="px-5 py-3 font-medium text-rose-700">FAIL</th>
                      <th className="px-5 py-3 font-medium text-amber-700">REVIEW</th>
                      <th className="px-5 py-3 font-medium">Violations</th>
                      <th className="px-5 py-3 font-medium">Fail Rate</th>
                      <th className="px-5 py-3 font-medium text-right">Explorer</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-200">
                    {agentStats.map((ag) => (
                      <tr key={ag.agent_id} className="hover:bg-slate-50">
                        <td className="px-5 py-3 font-mono font-bold text-slate-900">
                          {ag.agent_id}
                        </td>
                        <td className="px-5 py-3 font-semibold text-slate-800">{ag.total_calls}</td>
                        <td className="px-5 py-3 text-emerald-700">{ag.pass_count}</td>
                        <td className="px-5 py-3 font-semibold text-rose-700">{ag.fail_count}</td>
                        <td className="px-5 py-3 text-amber-700">{ag.review_count}</td>
                        <td className="px-5 py-3 font-bold text-slate-900">{ag.violation_count}</td>
                        <td className="px-5 py-3">
                          <div className="flex items-center gap-2">
                            <div className="h-1.5 w-20 overflow-hidden rounded-full bg-slate-200">
                              <div
                                className="h-full rounded-full bg-rose-500"
                                style={{ width: `${Math.min(100, ag.fail_rate)}%` }}
                              />
                            </div>
                            <span className="font-mono text-slate-700">{ag.fail_rate}%</span>
                          </div>
                        </td>
                        <td className="px-5 py-3 text-right">
                          <Link
                            to={`/calls?agent=${encodeURIComponent(ag.agent_id)}`}
                            className="font-semibold text-indigo-600 hover:text-indigo-500"
                          >
                            Calls →
                          </Link>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          </>
        )
      )}
    </div>
  );
}
