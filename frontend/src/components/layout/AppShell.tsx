import { useEffect, useState, type ReactNode } from "react";
import { NavLink } from "react-router-dom";
import {
  FileSpreadsheet,
  GraduationCap,
  History,
  Info,
  LayoutDashboard,
  Menu,
  UserCheck,
  X,
} from "lucide-react";
import { ouladApi } from "../../api/ouladClient";

interface AppShellProps {
  children: ReactNode;
}

const NAV_ITEMS = [
  { to: "/", label: "Dashboard", icon: LayoutDashboard, end: true },
  { to: "/predict", label: "Individual Prediction", icon: UserCheck, end: false },
  { to: "/bulk", label: "Bulk Excel Upload", icon: FileSpreadsheet, end: false },
  { to: "/history", label: "Prediction History", icon: History, end: false },
  { to: "/about", label: "About the System", icon: Info, end: false },
];

export function AppShell({ children }: AppShellProps) {
  const [online, setOnline] = useState<"checking" | "ready" | "offline">("checking");
  const [drawerOpen, setDrawerOpen] = useState(false);

  useEffect(() => {
    ouladApi
      .getHealth()
      .then((h) => setOnline(h.status === "ok" ? "ready" : "offline"))
      .catch(() => setOnline("offline"));
  }, []);

  const renderLinks = (onSelect?: () => void) =>
    NAV_ITEMS.map((item) => (
      <NavLink
        key={item.to}
        to={item.to}
        end={item.end}
        onClick={onSelect}
        className={({ isActive }) =>
          `flex items-center gap-3 rounded-lg px-3 py-2.5 text-sm font-medium transition-colors ${
            isActive
              ? "bg-white/15 text-white"
              : "text-slate-300 hover:bg-white/10 hover:text-white"
          }`
        }
      >
        <item.icon className="h-4 w-4 shrink-0" />
        <span>{item.label}</span>
      </NavLink>
    ));

  const statusCard = (
    <div className="rounded-lg bg-[#0A1A30] border border-white/10 p-3 text-xs text-slate-300 space-y-1">
      <div className="flex items-center justify-between">
        <span className="font-medium text-slate-400">System Status</span>
        <span className="inline-flex items-center gap-1.5 font-medium text-slate-200">
          <span
            className={`h-2 w-2 rounded-full ${
              online === "ready"
                ? "bg-emerald-400"
                : online === "offline"
                ? "bg-red-400"
                : "bg-amber-400"
            }`}
          />
          {online === "ready" ? "Ready" : online === "offline" ? "Unavailable" : "Checking"}
        </span>
      </div>
      <div className="text-[11px] text-slate-400 leading-snug">
        Guidance tool only · Not a final academic judgment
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
              Academic Support
            </div>
            <div className="text-[11px] text-slate-300 truncate">
              Student Prediction Portal
            </div>
          </div>
        </div>

        <nav className="flex-1 space-y-1 p-3">{renderLinks()}</nav>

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
                <span className="text-sm font-semibold">Academic Support</span>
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
            <nav className="flex-1 space-y-1 p-3">
              {renderLinks(() => setDrawerOpen(false))}
            </nav>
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
          <span className="text-sm font-semibold">Academic Support</span>
          <span
            className={`h-2.5 w-2.5 rounded-full ${
              online === "ready" ? "bg-emerald-400" : online === "offline" ? "bg-red-400" : "bg-amber-400"
            }`}
          />
        </header>

        <main className="flex-1 mx-auto w-full max-w-[1320px] px-4 py-6 sm:px-6 lg:px-8">
          {children}
        </main>

        <footer className="border-t border-slate-200 bg-white px-6 py-3 text-xs text-slate-500 flex flex-col sm:flex-row sm:items-center sm:justify-between gap-2">
          <span>
            Online learning activity is not classroom attendance.
          </span>
          <span>
            Risk scores are uncalibrated estimates meant to support — not replace — academic judgment.
          </span>
        </footer>
      </div>
    </div>
  );
}
