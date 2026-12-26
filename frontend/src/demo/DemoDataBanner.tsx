import type { ReactNode } from "react";
import { RotateCcw } from "lucide-react";
import { useDemo } from "./DemoContext";

interface DemoDataBannerProps {
  children: ReactNode;
}

/**
 * Single subtle strip distinguishing illustrative demonstration data from live institutional records.
 */
export function DemoDataBanner({ children }: DemoDataBannerProps) {
  const { resetDemoData } = useDemo();

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-slate-200 bg-white px-4 py-2 text-xs text-slate-600">
        <span>
          <span className="font-semibold text-slate-800">Demonstration Mode</span>
          {" — "}
          Showing illustrative pseudonymous records and configurable rule-based calculations. Not connected to live institutional records.
        </span>
        <button
          type="button"
          onClick={resetDemoData}
          className="inline-flex items-center gap-1.5 rounded-md border border-slate-200 bg-slate-50 px-2.5 py-1 text-[11px] font-medium text-slate-700 hover:bg-slate-100 transition-colors"
        >
          <RotateCcw className="h-3 w-3" />
          Reset demo data
        </button>
      </div>
      {children}
    </div>
  );
}

