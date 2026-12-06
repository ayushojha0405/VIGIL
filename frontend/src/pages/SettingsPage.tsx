import { useEffect, useState } from "react";
import { vigilApi } from "../api/client";
import { SeverityBadge, formatCategoryLabel } from "../components/Badges";
import type {
  DatabaseHealthResponse,
  HealthResponse,
  RedisHealthResponse,
  RuleCatalogItem,
} from "../types/vigil";

export function SettingsPage() {
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [dbHealth, setDbHealth] = useState<DatabaseHealthResponse | null>(null);
  const [redisHealth, setRedisHealth] = useState<RedisHealthResponse | null>(null);
  const [rules, setRules] = useState<RuleCatalogItem[]>([]);

  useEffect(() => {
    void Promise.all([
      vigilApi.getHealth().catch(() => null),
      vigilApi.getDbHealth().catch(() => null),
      vigilApi.getRedisHealth().catch(() => null),
      vigilApi.listRuleCatalog().catch(() => []),
    ]).then(([h, db, rd, r]) => {
      setHealth(h);
      setDbHealth(db);
      setRedisHealth(rd);
      setRules(r);
    });
  }, []);

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-xl font-bold text-slate-900">System Settings &amp; Policy Catalog</h1>
        <p className="text-sm text-slate-500">
          Inspect backend runtime posture, storage connectors, and registered deterministic compliance policies.
        </p>
      </div>

      <div className="grid gap-4 md:grid-cols-3">
        <div className="rounded-xl border border-slate-200 bg-white p-4 text-xs shadow-2xs">
          <div className="font-semibold text-slate-500">Application</div>
          <div className="mt-1 text-base font-bold text-slate-900">
            {health ? `${health.application} v${health.version}` : "Unavailable"}
          </div>
          <div className="mt-1 text-slate-500">Status: {health?.status ?? "offline"}</div>
        </div>
        <div className="rounded-xl border border-slate-200 bg-white p-4 text-xs shadow-2xs">
          <div className="font-semibold text-slate-500">Database Storage</div>
          <div className="mt-1 font-mono text-base font-bold text-slate-900">
            {dbHealth?.storage_backend ?? "—"}
          </div>
          <div className="mt-1 text-slate-500">{dbHealth?.detail ?? "Connected"}</div>
        </div>
        <div className="rounded-xl border border-slate-200 bg-white p-4 text-xs shadow-2xs">
          <div className="font-semibold text-slate-500">Queue &amp; Job Store</div>
          <div className="mt-1 font-mono text-base font-bold text-slate-900">
            {redisHealth?.job_store_backend ?? "—"}
          </div>
          <div className="mt-1 text-slate-500">{redisHealth?.detail ?? "Connected"}</div>
        </div>
      </div>

      <div className="overflow-hidden rounded-xl border border-slate-200 bg-white shadow-2xs">
        <div className="border-b border-slate-200 px-5 py-3.5">
          <h2 className="text-sm font-semibold text-slate-900">
            Registered Compliance Policy Catalog ({rules.length} rules)
          </h2>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="bg-slate-50 uppercase text-slate-500">
              <tr>
                <th className="px-5 py-3 font-medium">Rule ID</th>
                <th className="px-5 py-3 font-medium">Invariant</th>
                <th className="px-5 py-3 font-medium">Policy Rule</th>
                <th className="px-5 py-3 font-medium">Category</th>
                <th className="px-5 py-3 font-medium">Severity</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-200">
              {rules.map((r) => (
                <tr key={r.rule_id} className="hover:bg-slate-50">
                  <td className="px-5 py-3 font-mono font-bold text-slate-900">{r.rule_id}</td>
                  <td className="px-5 py-3 font-mono text-indigo-700">{r.invariant_id ?? "—"}</td>
                  <td className="px-5 py-3">
                    <div className="font-semibold text-slate-800">{r.name}</div>
                    <div className="text-slate-500">{r.description}</div>
                  </td>
                  <td className="px-5 py-3 text-slate-600">{formatCategoryLabel(r.category)}</td>
                  <td className="px-5 py-3">
                    <SeverityBadge severity={r.severity} />
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
