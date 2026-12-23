import { ArrowDownRight, ArrowUpRight } from "lucide-react";
import type { ShapFeatureContribution } from "../../types/api";

interface FactorListCardProps {
  title: string;
  subtitle: string;
  variant: "risk" | "protective";
  factors: ShapFeatureContribution[];
  unit: string;
}

export function FactorListCard({ title, subtitle, variant, factors, unit }: FactorListCardProps) {
  const isRisk = variant === "risk";
  const maxAbs = Math.max(...factors.map((f) => Math.abs(f.shap_value)), 0.001);

  return (
    <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-[0_1px_2px_rgba(15,23,42,0.03)]">
      <div className="mb-4 flex items-start gap-2.5">
        <div
          className={`mt-0.5 flex h-8 w-8 shrink-0 items-center justify-center rounded-lg ${
            isRisk ? "bg-red-50 text-red-600" : "bg-emerald-50 text-emerald-600"
          }`}
        >
          {isRisk ? <ArrowUpRight className="h-4 w-4" /> : <ArrowDownRight className="h-4 w-4" />}
        </div>
        <div>
          <h3 className="text-sm font-semibold text-slate-900">{title}</h3>
          <p className="text-xs text-slate-500">{subtitle}</p>
        </div>
      </div>

      {factors.length === 0 ? (
        <div className="rounded-lg border border-dashed border-slate-200 py-6 text-center text-xs text-slate-500">
          No features showed meaningful impact in this direction for this student.
        </div>
      ) : (
        <div className="space-y-3">
          {factors.map((f) => {
            const pct = Math.min(100, (Math.abs(f.shap_value) / maxAbs) * 100);
            return (
              <div key={f.feature} className="space-y-1.5">
                <div className="flex items-center justify-between gap-2 text-xs">
                  <div className="min-w-0 truncate">
                    <span className="font-medium text-slate-800">{f.display_name}</span>
                    <span className="ml-2 text-slate-500 tabular-nums">
                      ({f.raw_value !== null ? `${f.raw_value} ${f.unit}`.trim() : "imputed"})
                    </span>
                    {f.was_imputed && (
                      <span className="ml-1.5 rounded bg-amber-100 px-1 py-0.5 text-[10px] font-medium text-amber-800">
                        median imputed
                      </span>
                    )}
                  </div>
                  <span
                    className={`shrink-0 font-mono text-[11px] font-semibold tabular-nums ${
                      isRisk ? "text-red-700" : "text-emerald-700"
                    }`}
                  >
                    {f.shap_value >= 0 ? "+" : ""}
                    {f.shap_value.toFixed(3)} {unit}
                  </span>
                </div>
                <div className="h-1.5 w-full overflow-hidden rounded-full bg-slate-100">
                  <div
                    className={`h-full rounded-full ${isRisk ? "bg-red-500" : "bg-emerald-500"}`}
                    style={{ width: `${pct}%` }}
                  />
                </div>
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}

