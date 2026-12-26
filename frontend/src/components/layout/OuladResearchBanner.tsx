import type { ReactNode } from "react";
import { FlaskConical } from "lucide-react";

interface OuladResearchBannerProps {
  children: ReactNode;
}

export function OuladResearchBanner({ children }: OuladResearchBannerProps) {
  return (
    <div className="space-y-5">
      <div
        role="note"
        className="flex items-start gap-2.5 rounded-lg border border-amber-300 bg-amber-50 px-4 py-3 text-sm text-amber-950"
      >
        <FlaskConical className="h-4 w-4 mt-0.5 shrink-0 text-amber-700" />
        <div>
          <span className="font-semibold">
            OULAD Research Prototype — UK Open University dataset. Not validated for Indian engineering colleges.
          </span>
          <span className="ml-1 text-xs text-amber-900">
            Online learning activity is not classroom attendance, and risk scores are uncalibrated research estimates.
          </span>
        </div>
      </div>
      {children}
    </div>
  );
}

