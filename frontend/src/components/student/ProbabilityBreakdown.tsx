import type { RiskCategory } from "../../types/api";

interface ProbabilityBreakdownProps {
  probabilities: Record<RiskCategory, number>;
  predictedCategory: RiskCategory;
  elevatedRiskProb: number;
  classifierAlgorithm: string;
}

const META: Record<RiskCategory, { bar: string; text: string; bg: string }> = {
  High: { bar: "bg-red-500", text: "text-red-700", bg: "bg-red-50" },
  Moderate: { bar: "bg-amber-500", text: "text-amber-700", bg: "bg-amber-50" },
  Low: { bar: "bg-emerald-500", text: "text-emerald-700", bg: "bg-emerald-50" },
};

export function ProbabilityBreakdown({
  probabilities,
  predictedCategory,
  elevatedRiskProb,
  classifierAlgorithm,
}: ProbabilityBreakdownProps) {
  return (
    <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-[0_1px_2px_rgba(15,23,42,0.03)] space-y-4">
      <div>
        <h3 className="text-sm font-semibold text-slate-900">Academic Risk Class Probabilities</h3>
        <p className="text-xs text-slate-500">
          Calibrated output from trained {classifierAlgorithm} model (sums to 100%)
        </p>
      </div>

      {/* Stacked overview bar */}
      <div className="flex h-3 w-full overflow-hidden rounded-full bg-slate-100">
        {(["High", "Moderate", "Low"] as RiskCategory[]).map((cat) => (
          <div
            key={cat}
            className={META[cat].bar}
            style={{ width: `${(probabilities[cat] || 0) * 100}%` }}
            title={`${cat} Risk: ${((probabilities[cat] || 0) * 100).toFixed(1)}%`}
          />
        ))}
      </div>

      <div className="space-y-2.5">
        {(["High", "Moderate", "Low"] as RiskCategory[]).map((cat) => {
          const val = probabilities[cat] || 0;
          const isPred = cat === predictedCategory;
          return (
            <div
              key={cat}
              className={`flex items-center justify-between rounded-lg border px-3 py-2 text-xs ${
                isPred ? `${META[cat].bg} border-slate-300` : "border-slate-100 bg-slate-50/50"
              }`}
            >
              <div className="flex items-center gap-2">
                <span className={`h-2.5 w-2.5 rounded-full ${META[cat].bar}`} />
                <span className="font-semibold text-slate-800">{cat} Risk</span>
                {isPred && (
                  <span className="rounded bg-white/90 px-1.5 py-0.5 text-[10px] font-semibold text-slate-700 border border-slate-200">
                    Predicted
                  </span>
                )}
              </div>
              <span className={`font-mono text-sm font-bold tabular-nums ${META[cat].text}`}>
                {(val * 100).toFixed(1)}%
              </span>
            </div>
          );
        })}
      </div>

      <div className="border-t border-slate-100 pt-3 flex items-center justify-between text-xs text-slate-600">
        <span>Combined At-Risk (Moderate + High)</span>
        <span className="font-mono font-semibold text-slate-900 tabular-nums">
          {(elevatedRiskProb * 100).toFixed(1)}%
        </span>
      </div>
    </div>
  );
}

