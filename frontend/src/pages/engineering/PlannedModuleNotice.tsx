import { Link } from "react-router-dom";
import { ArrowLeft, CalendarClock } from "lucide-react";

interface PlannedModuleNoticeProps {
  title: string;
  phaseLabel: string;
  description: string;
}

/**
 * Honest placeholder for upcoming FD-2..FD-8 routes — does not pretend to be a completed feature.
 */
export function PlannedModuleNotice({ title, phaseLabel, description }: PlannedModuleNoticeProps) {
  return (
    <div className="max-w-2xl space-y-5">
      <Link
        to="/engineering"
        className="inline-flex items-center gap-1.5 text-xs font-medium text-slate-600 hover:text-[#0F2747]"
      >
        <ArrowLeft className="h-3.5 w-3.5" />
        Back to Overview
      </Link>

      <div className="rounded-lg border border-slate-200 bg-white p-6 space-y-3">
        <div className="inline-flex items-center gap-1.5 rounded-full border border-slate-200 bg-slate-50 px-2.5 py-0.5 text-[11px] font-medium text-slate-600">
          <CalendarClock className="h-3.5 w-3.5" />
          Planned ({phaseLabel}) — Not yet implemented
        </div>
        <h1 className="text-xl font-semibold tracking-tight text-[#0F2747]">{title}</h1>
        <p className="text-sm text-slate-600 leading-relaxed">{description}</p>
        <p className="text-xs text-slate-500 pt-1">
          The shared demonstration data layer, configurable academic rules, and calculation helpers are ready in this phase. This page will be built in {phaseLabel}.
        </p>
      </div>
    </div>
  );
}

