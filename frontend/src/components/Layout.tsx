import { useEffect, useState, type ReactNode } from "react";
import { NavLink } from "react-router-dom";
import {
  Activity,
  BarChart3,
  CheckSquare,
  Menu,
  PhoneCall,
  Settings as SettingsIcon,
  ShieldAlert,
  ShieldCheck,
  X,
} from "lucide-react";
import { vigilApi } from "../api/client";

const NAV_ITEMS = [
  { to: "/", label: "Overview", icon: Activity, end: true },
  { to: "/calls", label: "Call Explorer", icon: PhoneCall, end: false },
  { to: "/violations", label: "Violations", icon: ShieldAlert, end: false },
  { to: "/reviews", label: "Review Queue", icon: CheckSquare, end: false },
  { to: "/analytics", label: "Analytics", icon: BarChart3, end: false },
  { to: "/settings", label: "Settings", icon: SettingsIcon, end: false },
];

export function Layout({ children }: { children: ReactNode }) {
  const [sidebarOpen, setSidebarOpen] = useState(false);
  const [apiOnline, setApiOnline] = useState<boolean | null>(null);
  const [pendingReviews, setPendingReviews] = useState<number>(0);

  useEffect(() => {
    let active = true;
    const loadStatus = async () => {
      try {
        await vigilApi.getHealth();
        if (active) setApiOnline(true);
      } catch {
        if (active) setApiOnline(false);
      }
      try {
        const rev = await vigilApi.listReviews({ pending_only: true, limit: 1 });
        if (active) setPendingReviews(rev.pending_count);
      } catch {
        // Non-blocking badge fetch
      }
    };
    void loadStatus();
    const timer = window.setInterval(loadStatus, 15000);
    return () => {
      active = false;
      window.clearInterval(timer);
    };
  }, []);

  const navContent = (
    <div className="flex h-full flex-col bg-slate-950 text-slate-200">
      <div className="flex items-center gap-3 border-b border-slate-800 px-5 py-4">
        <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-indigo-500/15 text-indigo-400 ring-1 ring-indigo-500/30">
          <ShieldCheck className="h-5 w-5" />
        </div>
        <div>
          <div className="text-sm font-bold tracking-wider text-white">VIGIL</div>
          <div className="text-[11px] text-slate-400">Compliance Governance</div>
        </div>
      </div>

      <nav className="flex-1 space-y-1 px-3 py-4">
        {NAV_ITEMS.map(({ to, label, icon: Icon, end }) => (
          <NavLink
            key={to}
            to={to}
            end={end}
            onClick={() => setSidebarOpen(false)}
            className={({ isActive }) =>
              `flex items-center justify-between rounded-lg px-3 py-2 text-sm font-medium transition-colors ${
                isActive
                  ? "bg-indigo-600/20 text-white ring-1 ring-indigo-500/30"
                  : "text-slate-400 hover:bg-slate-900 hover:text-slate-100"
              }`
            }
          >
            <span className="flex items-center gap-2.5">
              <Icon className="h-4 w-4" />
              {label}
            </span>
            {to === "/reviews" && pendingReviews > 0 && (
              <span className="rounded-full bg-amber-500/20 px-2 py-0.5 text-[11px] font-semibold text-amber-300 ring-1 ring-amber-400/30">
                {pendingReviews}
              </span>
            )}
          </NavLink>
        ))}
      </nav>

      <div className="border-t border-slate-800 px-4 py-3 text-xs text-slate-400">
        <div className="flex items-center justify-between">
          <span>Audit API</span>
          <span className="inline-flex items-center gap-1.5">
            <span
              className={`h-2 w-2 rounded-full ${
                apiOnline === null
                  ? "bg-slate-500"
                  : apiOnline
                    ? "bg-emerald-400"
                    : "bg-rose-500"
              }`}
            />
            {apiOnline === null ? "Checking" : apiOnline ? "Connected" : "Offline"}
          </span>
        </div>
        <div className="mt-1 flex items-center justify-between text-[11px] text-slate-500">
          <span>Active Policy</span>
          <span className="font-mono text-slate-300">v1.0.0</span>
        </div>
      </div>
    </div>
  );

  return (
    <div className="flex min-h-screen bg-slate-50 text-slate-900">
      {/* Desktop Sidebar */}
      <aside className="hidden w-64 shrink-0 md:block">{navContent}</aside>

      {/* Mobile Sidebar Drawer */}
      {sidebarOpen && (
        <div className="fixed inset-0 z-50 flex md:hidden">
          <div className="fixed inset-0 bg-slate-950/60" onClick={() => setSidebarOpen(false)} />
          <div className="relative z-10 w-64">
            <button
              type="button"
              onClick={() => setSidebarOpen(false)}
              className="absolute top-3 right-3 rounded p-1 text-slate-400 hover:text-white"
              aria-label="Close menu"
            >
              <X className="h-5 w-5" />
            </button>
            {navContent}
          </div>
        </div>
      )}

      {/* Main Content */}
      <div className="flex min-w-0 flex-1 flex-col">
        <header className="flex items-center justify-between border-b border-slate-200 bg-white px-4 py-3 md:px-8">
          <div className="flex items-center gap-3">
            <button
              type="button"
              onClick={() => setSidebarOpen(true)}
              className="rounded-md p-1.5 text-slate-600 hover:bg-slate-100 md:hidden"
              aria-label="Open menu"
            >
              <Menu className="h-5 w-5" />
            </button>
            <div className="text-xs font-medium tracking-wide text-slate-500 uppercase">
              Voice Integrity, Governance &amp; Invariant Layer
            </div>
          </div>
          <div className="flex items-center gap-3 text-xs text-slate-500">
            <span className="hidden rounded-md bg-slate-100 px-2.5 py-1 font-mono text-slate-700 sm:inline">
              Hybrid Rules + ML
            </span>
          </div>
        </header>

        <main className="mx-auto w-full max-w-7xl flex-1 p-4 md:p-8">{children}</main>
      </div>
    </div>
  );
}
