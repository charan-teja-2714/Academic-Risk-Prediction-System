import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { ArrowLeft, FlaskConical, Lock, ShieldAlert } from "lucide-react";
import { engineeringApi } from "../../api/engineeringClient";
import type { EngineeringStatusResponse } from "../../types/engineering";

interface EngineeringDisabledWorkflowPageProps {
  title: string;
  scopeLabel: string;
  description: string;
  requirements: string[];
}

export function EngineeringDisabledWorkflowPage({
  title,
  scopeLabel,
  description,
  requirements,
}: EngineeringDisabledWorkflowPageProps) {
  const [status, setStatus] = useState<EngineeringStatusResponse | null>(null);

  useEffect(() => {
    engineeringApi
      .getStatus()
      .then(setStatus)
      .catch(() => setStatus(null));
  }, []);

  return (
    <div className="space-y-6 max-w-3xl">
      <Link
        to="/engineering"
        className="inline-flex items-center gap-1.5 text-xs font-medium text-slate-600 hover:text-[#0F2747]"
      >
        <ArrowLeft className="h-3.5 w-3.5" />
        Back to Engineering Overview
      </Link>

      <div className="rounded-xl border border-slate-200 bg-white p-6 space-y-5">
        <div className="flex flex-wrap items-center gap-2">
          <span className="inline-flex items-center gap-1.5 rounded-full border border-amber-200 bg-amber-50 px-3 py-1 text-xs font-semibold text-amber-900">
            <Lock className="h-3.5 w-3.5" />
            Unavailable
          </span>
          <span className="rounded-full bg-slate-100 px-2.5 py-1 text-xs font-medium text-slate-600">
            {scopeLabel}
          </span>
          {status?.error_code && (
            <span className="rounded-full border border-slate-200 bg-slate-50 px-2.5 py-1 font-mono text-[11px] text-slate-600">
              {status.error_code}
            </span>
          )}
        </div>

        <div className="space-y-2">
          <h1 className="text-2xl font-semibold tracking-tight text-[#0F2747]">{title}</h1>
          <p className="text-sm text-slate-600 leading-relaxed">{description}</p>
        </div>

        <div className="rounded-lg border border-slate-200 bg-slate-50 p-4 space-y-2">
          <div className="flex items-center gap-2 text-xs font-semibold text-[#0F2747]">
            <ShieldAlert className="h-4 w-4 text-amber-700" />
            Why this workflow is currently disabled
          </div>
          <p className="text-xs text-slate-600 leading-relaxed">
            {status?.message ??
              "Engineering-college predictions are disabled until real anonymized institutional data is collected and a validated engineering-college model is approved. OULAD research models and legacy synthetic demo models are never used as fallbacks."}
          </p>
        </div>

        <div className="space-y-2">
          <h2 className="text-sm font-semibold text-[#0F2747]">Prerequisites before activation</h2>
          <ul className="list-disc pl-5 space-y-1.5 text-xs text-slate-600">
            {requirements.map((req) => (
              <li key={req}>{req}</li>
            ))}
          </ul>
        </div>

        <div className="border-t border-slate-200 pt-4 flex flex-wrap items-center justify-between gap-3">
          <span className="text-xs text-slate-500">
            No active prediction form is rendered for this unvalidated scope.
          </span>
          <Link
            to="/research/oulad"
            className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 bg-white px-3.5 py-2 text-xs font-medium text-[#0F2747] hover:bg-slate-50"
          >
            <FlaskConical className="h-3.5 w-3.5 text-amber-700" />
            Go to OULAD Research Prototype
          </Link>
        </div>
      </div>
    </div>
  );
}

