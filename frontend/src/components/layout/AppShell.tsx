import { useEffect, useState, type ReactNode } from "react";
import { NavLink } from "react-router-dom";
import {
  AlertTriangle,
  BarChart3,
  BookOpen,
  BookMarked,
  ClipboardEdit,
  FileSpreadsheet,
  FileText,
  FlaskConical,
  GraduationCap,
  History,
  Info,
  LayoutDashboard,
  Menu,
  UserCheck,
  Users,
  X,
} from "lucide-react";
import { systemApi } from "../../api/systemClient";
import type { SystemHealthResponse } from "../../types/system";

interface AppShellProps {
  children: ReactNode;
}

const ENGINEERING_NAV_ITEMS = [
  { to: "/engineering", label: "Overview", icon: LayoutDashboard, end: true },
  { to: "/engineering/students", label: "Students", icon: Users, end: false },
  { to: "/engineering/subjects", label: "Subjects", icon: BookOpen, end: false },
  { to: "/engineering/upload", label: "Excel Data Upload", icon: FileSpreadsheet, end: false },
  { to: "/engineering/entry", label: "Marks & Attendance", icon: ClipboardEdit, end: false },
  { to: "/engineering/analysis", label: "Performance Analysis", icon: BarChart3, end: false },
  { to: "/engineering/risk", label: "Risk Assessment", icon: AlertTriangle, end: false },
  { to: "/engineering/resources", label: "Learning Resources", icon: BookMarked, end: false },
  { to: "/engineering/reports", label: "Reports", icon: FileText, end: false },
];

const OULAD_NAV_ITEMS = [
  { to: "/research/oulad", label: "Research Dashboard", icon: LayoutDashboard, end: true },
  { to: "/research/oulad/predict", label: "Individual Prediction", icon: UserCheck, end: false },
  { to: "/research/oulad/bulk", label: "Bulk Excel Upload", icon: FileSpreadsheet, end: false },
  { to: "/research/oulad/history", label: "Prediction History", icon: History, end: false },
  { to: "/research/oulad/about", label: "About Prototype", icon: Info, end: false },
];

function StatusDot({ tone }: { tone: "emerald" | "amber" | "red" | "slate" }) {
  const color =
    tone === "emerald"
      ? "bg-emerald-400"
      : tone === "amber"
      ? "bg-amber-400"
      : tone === "red"
      ? "bg-red-400"
      : "bg-slate-400";
  return <span className={`h-2 w-2 rounded-full shrink-0 ${color}`} />;
}

export function AppShell({ children }: AppShellProps) {
  const [health, setHealth] = useState<SystemHealthResponse | null>(null);
  const [healthState, setHealthState] = useState<"checking" | "ok" | "offline">("checking");
  const [drawerOpen, setDrawerOpen] = useState(false);

  useEffect(() => {
    systemApi
      .getHealth()
      .then((h) => {
        setHealth(h);
        setHealthState("ok");
      })
      .catch(() => {
        setHealth(null);
        setHealthState("offline");
      });
  }, []);

  const eng = health?.domains?.engineering_college;
  const oulad = health?.domains?.oulad_research;
  const legacy = health?.domains?.legacy_synthetic_demo;

  const engLabel =
    healthState === "checking"
      ? "Checking"
      : healthState === "offline"
      ? "Offline"
      : eng?.models_validated
      ? "Validated"
      : "Not validated";
  const engTone: "emerald" | "amber" | "red" | "slate" =
    healthState === "checking"
      ? "slate"
      : healthState === "offline"
      ? "red"
      : eng?.models_validated
      ? "emerald"
      : "amber";

  const ouladLabel =
    healthState === "checking"
      ? "Checking"
      : healthState === "offline"
      ? "Offline"
      : !oulad?.enabled
      ? "Disabled"
      : oulad.models_loaded
      ? "Ready (research)"
      : "Degraded";
  const ouladTone: "emerald" | "amber" | "red" | "slate" =
    healthState === "checking"
      ? "slate"
      : healthState === "offline"
      ? "red"
      : !oulad?.enabled
      ? "slate"
      : oulad.models_loaded
      ? "emerald"
      : "red";

  const legacyLabel =
    healthState === "checking"
      ? "Checking"
      : healthState === "offline"
      ? "Offline"
      : legacy?.enabled
      ? "Enabled (demo)"
      : "Disabled";
  const legacyTone: "emerald" | "amber" | "red" | "slate" =
    healthState === "checking"
      ? "slate"
      : healthState === "offline"
      ? "red"
      : legacy?.enabled
      ? "amber"
      : "slate";

  const renderGroupLinks = (
    items: typeof ENGINEERING_NAV_ITEMS,
    onSelect?: () => void
  ) =>
    items.map((item) => (
      <NavLink
        key={item.to}
        to={item.to}
        end={item.end}
        onClick={onSelect}
        className={({ isActive }) =>
          `flex items-center gap-2.5 rounded-lg px-3 py-2 text-sm font-medium transition-colors ${
            isActive
              ? "bg-white/15 text-white"
              : "text-slate-300 hover:bg-white/10 hover:text-white"
          }`
        }
      >
        <item.icon className="h-4 w-4 shrink-0" />
        <span className="truncate">{item.label}</span>
      </NavLink>
    ));

  const renderNav = (onSelect?: () => void) => (
    <nav className="flex-1 overflow-y-auto p-3 space-y-5">
      <div className="space-y-1">
        <div className="px-3 pb-1 text-[10px] font-semibold uppercase tracking-wider text-slate-400">
          Academic Management
        </div>
        {renderGroupLinks(ENGINEERING_NAV_ITEMS, onSelect)}
      </div>

      <div className="border-t border-white/10 pt-4 space-y-1">
        <div className="flex items-center justify-between px-3 pb-1">
          <span className="inline-flex items-center gap-1.5 text-[10px] font-semibold uppercase tracking-wider text-amber-300">
            <FlaskConical className="h-3 w-3" />
            OULAD Research
          </span>
          <span className="rounded bg-amber-500/20 px-1.5 py-0.5 text-[9px] font-semibold text-amber-200">
            Prototype
          </span>
        </div>
        {renderGroupLinks(OULAD_NAV_ITEMS, onSelect)}
      </div>
    </nav>
  );

  const statusCard = (
    <div className="rounded-lg bg-[#0A1A30] border border-white/10 p-3 text-[11px] text-slate-300 space-y-2">
      <div className="text-[10px] font-semibold uppercase tracking-wider text-slate-400">
        Domain Status
      </div>
      <div className="space-y-1.5">
        <div className="flex items-center justify-between gap-2">
          <span className="text-slate-300">Engineering College</span>
          <span className="inline-flex items-center gap-1.5 font-medium text-slate-100">
            <StatusDot tone={engTone} />
            {engLabel}
          </span>
        </div>
        <div className="flex items-center justify-between gap-2">
          <span className="text-slate-300">OULAD Research</span>
          <span className="inline-flex items-center gap-1.5 font-medium text-slate-100">
            <StatusDot tone={ouladTone} />
            {ouladLabel}
          </span>
        </div>
        <div className="flex items-center justify-between gap-2">
          <span className="text-slate-300">Legacy Demo</span>
          <span className="inline-flex items-center gap-1.5 font-medium text-slate-100">
            <StatusDot tone={legacyTone} />
            {legacyLabel}
          </span>
        </div>
      </div>
    </div>
  );

  return (
    <div className="min-h-screen flex bg-[#F4F6F9]">
      {/* Persistent Desktop Sidebar */}
      <aside className="hidden lg:flex lg:w-64 lg:flex-col lg:fixed lg:inset-y-0 bg-[#0F2747] text-white border-r border-slate-800">
        <div className="flex h-16 items-center gap-3 px-5 border-b border-white/10">
          <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-blue-600 text-white">
            <GraduationCap className="h-5 w-5" />
          </div>
          <div className="leading-tight min-w-0">
            <div className="text-sm font-semibold tracking-tight text-white truncate">
              Academic Analytics
            </div>
            <div className="text-[11px] text-slate-300 truncate">
              Separated Domain Portal
            </div>
          </div>
        </div>

        {renderNav()}

        <div className="p-3 border-t border-white/10">{statusCard}</div>
      </aside>

      {/* Mobile Navigation Drawer */}
      {drawerOpen && (
        <div className="fixed inset-0 z-50 flex lg:hidden">
          <div
            className="fixed inset-0 bg-slate-900/50"
            onClick={() => setDrawerOpen(false)}
          />
          <aside className="relative z-10 flex w-72 max-w-[82vw] flex-col bg-[#0F2747] text-white">
            <div className="flex h-16 items-center justify-between px-4 border-b border-white/10">
              <div className="flex items-center gap-2.5">
                <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-blue-600">
                  <GraduationCap className="h-4 w-4" />
                </div>
                <span className="text-sm font-semibold">Academic Analytics</span>
              </div>
              <button
                type="button"
                aria-label="Close navigation"
                onClick={() => setDrawerOpen(false)}
                className="rounded-md p-1.5 text-slate-300 hover:bg-white/10"
              >
                <X className="h-5 w-5" />
              </button>
            </div>
            {renderNav(() => setDrawerOpen(false))}
            <div className="p-3 border-t border-white/10">{statusCard}</div>
          </aside>
        </div>
      )}

      {/* Main Area */}
      <div className="flex flex-1 flex-col lg:pl-64 min-w-0">
        <header className="flex lg:hidden items-center justify-between bg-[#0F2747] text-white px-4 h-14 border-b border-slate-800">
          <button
            type="button"
            aria-label="Open navigation"
            onClick={() => setDrawerOpen(true)}
            className="rounded-md p-1.5 hover:bg-white/10"
          >
            <Menu className="h-5 w-5" />
          </button>
          <span className="text-sm font-semibold">Academic Analytics</span>
          <StatusDot tone={engTone} />
        </header>

        <main className="flex-1 mx-auto w-full max-w-[1320px] px-4 py-6 sm:px-6 lg:px-8">
          {children}
        </main>

        <footer className="border-t border-slate-200 bg-white px-6 py-3 text-xs text-slate-500 flex flex-col sm:flex-row sm:items-center sm:justify-between gap-2">
          <span>
            Engineering College views use illustrative demo data; validated ML predictions and DB persistence remain disabled.
          </span>
          <span>
            OULAD Research Prototype results are uncalibrated UK online-learning estimates.
          </span>
        </footer>
      </div>
    </div>
  );
}
