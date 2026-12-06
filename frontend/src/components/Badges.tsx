import type { DetectionMethod, Severity, Verdict } from "../types/vigil";

export function VerdictBadge({ verdict, size = "sm" }: { verdict: Verdict; size?: "sm" | "lg" }) {
  const styles: Record<Verdict, string> = {
    PASS: "bg-emerald-50 text-emerald-700 ring-1 ring-emerald-600/20",
    FAIL: "bg-rose-50 text-rose-700 ring-1 ring-rose-600/20",
    REVIEW: "bg-amber-50 text-amber-800 ring-1 ring-amber-600/25",
  };
  const sizing = size === "lg" ? "px-3 py-1 text-xs font-bold tracking-wider" : "px-2 py-0.5 text-[11px] font-semibold";
  return (
    <span className={`inline-flex items-center rounded-md uppercase ${sizing} ${styles[verdict]}`}>
      {verdict}
    </span>
  );
}

export function SeverityBadge({ severity }: { severity: Severity }) {
  const styles: Record<Severity, string> = {
    CRITICAL: "bg-rose-600 text-white",
    HIGH: "bg-orange-100 text-orange-800 ring-1 ring-orange-500/30",
    MEDIUM: "bg-amber-100 text-amber-800 ring-1 ring-amber-500/30",
    LOW: "bg-slate-100 text-slate-700 ring-1 ring-slate-300",
  };
  return (
    <span className={`inline-flex items-center rounded px-2 py-0.5 text-[11px] font-semibold tracking-wide ${styles[severity]}`}>
      {severity}
    </span>
  );
}

export function DetectionMethodBadge({ method }: { method: DetectionMethod }) {
  const meta: Record<DetectionMethod, { label: string; style: string }> = {
    deterministic: {
      label: "Deterministic",
      style: "bg-sky-50 text-sky-700 ring-1 ring-sky-600/20",
    },
    invariant: {
      label: "Invariant",
      style: "bg-indigo-50 text-indigo-700 ring-1 ring-indigo-600/20",
    },
    ml: {
      label: "Semantic ML",
      style: "bg-violet-50 text-violet-700 ring-1 ring-violet-600/20",
    },
    hybrid: {
      label: "Deterministic + ML",
      style: "bg-fuchsia-50 text-fuchsia-700 ring-1 ring-fuchsia-600/20",
    },
  };
  const item = meta[method];
  return (
    <span className={`inline-flex items-center rounded px-2 py-0.5 text-[11px] font-medium ${item.style}`}>
      {item.label}
    </span>
  );
}

export function formatCategoryLabel(category: string): string {
  return category
    .toLowerCase()
    .split("_")
    .map((part) => part.charAt(0).toUpperCase() + part.slice(1))
    .join(" ");
}

export function formatSeconds(sec: number | null | undefined): string {
  if (sec === null || sec === undefined || Number.isNaN(sec)) return "—";
  const mins = Math.floor(sec / 60);
  const rem = (sec % 60).toFixed(0).padStart(2, "0");
  return `${String(mins).padStart(2, "0")}:${rem}`;
}
