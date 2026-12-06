import { useEffect, useState } from "react";
import { BarChart3 } from "lucide-react";
import { vigilApi } from "../api/client";
import { formatCategoryLabel } from "../components/Badges";
import type { AuditSummaryListResponse, ViolationExplorerResponse } from "../types/vigil";

export function AnalyticsPage() {
  const [audits, setAudits] = useState<AuditSummaryListResponse | null>(null);
  const [violations, setViolations] = useState<ViolationExplorerResponse | null>(null);

  useEffect(() => {
    void Promise.all([
      vigilApi.listAudits({ limit: 500 }),
      vigilApi.listViolations({ limit: 500 }),
    ])
      .then(([a, v]) => {
        setAudits(a);
        setViolations(v);
      })
      .catch(() => {});
  }, []);

  const ruleTotals = new Map<string, number>();
  const categoryTotals = new Map<string, number>();

  for (const item of violations?.items ?? []) {
    ruleTotals.set(item.rule_id, (ruleTotals.get(item.rule_id) ?? 0) + 1);
    categoryTotals.set(item.category, (categoryTotals.get(item.category) ?? 0) + 1);
  }

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-xl font-bold text-slate-900">Compliance Analytics</h1>
        <p className="text-sm text-slate-500">
          Aggregate verdict distribution, top triggered compliance rules, and category breakdown.
        </p>
      </div>

      <div className="grid gap-6 md:grid-cols-2">
        <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-2xs">
          <div className="flex items-center gap-2 text-sm font-semibold text-slate-900">
            <BarChart3 className="h-4 w-4 text-indigo-600" />
            Verdict Breakdown
          </div>
          <div className="mt-4 space-y-3 text-xs">
            {(["PASS", "FAIL", "REVIEW"] as const).map((v) => {
              const count = audits?.verdict_counts[v] ?? 0;
              const pct = audits && audits.total > 0 ? Math.round((count / audits.total) * 100) : 0;
              const color =
                v === "PASS" ? "bg-emerald-500" : v === "FAIL" ? "bg-rose-500" : "bg-amber-500";
              return (
                <div key={v}>
                  <div className="flex justify-between font-medium text-slate-700">
                    <span>{v}</span>
                    <span>
                      {count} ({pct}%)
                    </span>
                  </div>
                  <div className="mt-1 h-2 w-full rounded-full bg-slate-100">
                    <div className={`h-full rounded-full ${color}`} style={{ width: `${pct}%` }} />
                  </div>
                </div>
              );
            })}
          </div>
        </div>

        <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-2xs">
          <div className="text-sm font-semibold text-slate-900">Top Violated Rules</div>
          {ruleTotals.size === 0 ? (
            <p className="mt-4 text-xs text-slate-500">No violations recorded yet.</p>
          ) : (
            <div className="mt-4 space-y-2 text-xs">
              {[...ruleTotals.entries()]
                .sort((a, b) => b[1] - a[1])
                .map(([ruleId, count]) => (
                  <div
                    key={ruleId}
                    className="flex items-center justify-between rounded-lg bg-slate-50 px-3 py-2"
                  >
                    <span className="font-mono font-semibold text-slate-800">{ruleId}</span>
                    <span className="font-bold text-slate-900">{count}</span>
                  </div>
                ))}
            </div>
          )}
        </div>
      </div>

      <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-2xs">
        <div className="text-sm font-semibold text-slate-900">Violations by Category</div>
        {categoryTotals.size === 0 ? (
          <p className="mt-3 text-xs text-slate-500">No violations recorded yet.</p>
        ) : (
          <div className="mt-3 grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
            {[...categoryTotals.entries()].map(([cat, count]) => (
              <div
                key={cat}
                className="flex items-center justify-between rounded-lg border border-slate-200 px-3.5 py-2.5 text-xs"
              >
                <span className="font-medium text-slate-700">{formatCategoryLabel(cat)}</span>
                <span className="font-mono font-bold text-slate-900">{count}</span>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
