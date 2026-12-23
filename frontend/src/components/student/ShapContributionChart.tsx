import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import type { ShapFeatureContribution } from "../../types/api";

interface ShapContributionChartProps {
  contributions: ShapFeatureContribution[];
  baseValue: number;
  unit: string;
  mode: "risk_high" | "risk_moderate" | "risk_low" | "score";
}

export function ShapContributionChart({
  contributions,
  baseValue,
  unit,
  mode,
}: ShapContributionChartProps) {
  const chartData = contributions.map((c) => ({
    ...c,
    label: c.was_imputed ? `${c.display_name} *` : c.display_name,
  }));

  const sumShap = contributions.reduce((acc, c) => acc + c.shap_value, 0);
  const totalOutput = baseValue + sumShap;

  const getBarColor = (val: number) => {
    if (mode === "score" || mode === "risk_low") {
      // Positive increases predicted final score / Low-Risk probability (good)
      return val >= 0 ? "#059669" : "#DC2626";
    }
    // For High / Moderate risk modes, positive pushes toward risk (red), negative reduces risk (emerald)
    return val >= 0 ? "#DC2626" : "#059669";
  };

  const positiveMeaning =
    mode === "score"
      ? "Green bars raise predicted final score"
      : mode === "risk_low"
      ? "Green bars increase Low-Risk probability"
      : "Red bars push toward higher risk";
  const negativeMeaning =
    mode === "score"
      ? "Red bars lower predicted final score"
      : mode === "risk_low"
      ? "Red bars reduce Low-Risk probability"
      : "Green bars push toward lower risk";

  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-slate-600">
        <div className="flex flex-wrap items-center gap-3">
          <span className="inline-flex items-center gap-1.5">
            <span className="h-2.5 w-2.5 rounded-sm bg-red-600" />
            {mode === "score" || mode === "risk_low" ? negativeMeaning : positiveMeaning}
          </span>
          <span className="inline-flex items-center gap-1.5">
            <span className="h-2.5 w-2.5 rounded-sm bg-emerald-600" />
            {mode === "score" || mode === "risk_low" ? positiveMeaning : negativeMeaning}
          </span>
        </div>
        <div className="font-mono text-[11px] text-slate-600 tabular-nums">
          Base {baseValue.toFixed(3)} + ΣSHAP {sumShap >= 0 ? "+" : ""}
          {sumShap.toFixed(3)} = <strong>{totalOutput.toFixed(3)}</strong> ({unit})
        </div>
      </div>

      <div className="h-[340px]">
        <ResponsiveContainer width="100%" height="100%">
          <BarChart
            data={chartData}
            layout="vertical"
            margin={{ top: 8, right: 28, left: 16, bottom: 8 }}
          >
            <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" horizontal={false} />
            <XAxis
              type="number"
              tick={{ fontSize: 11, fill: "#64748b" }}
              axisLine={false}
              tickLine={false}
            />
            <YAxis
              type="category"
              dataKey="label"
              width={158}
              tick={{ fontSize: 11, fill: "#334155" }}
              axisLine={false}
              tickLine={false}
            />
            <ReferenceLine x={0} stroke="#475569" strokeWidth={1.5} />
            <Tooltip
              content={({ active, payload }) => {
                if (!active || !payload?.length) return null;
                const d = payload[0].payload as ShapFeatureContribution;
                return (
                  <div className="rounded-lg border border-slate-200 bg-white p-3 text-xs shadow-lg max-w-xs">
                    <div className="font-semibold text-slate-900">{d.display_name}</div>
                    <div className="mt-1 space-y-1 text-slate-600 tabular-nums">
                      <div>
                        Observed value:{" "}
                        <strong className="text-slate-900">
                          {d.raw_value !== null ? `${d.raw_value} ${d.unit}`.trim() : "Blank (imputed with median)"}
                        </strong>
                      </div>
                      <div>
                        SHAP contribution:{" "}
                        <strong className={d.shap_value >= 0 ? "text-slate-900" : "text-slate-900"}>
                          {d.shap_value >= 0 ? "+" : ""}
                          {d.shap_value.toFixed(4)} {unit}
                        </strong>
                      </div>
                      {d.was_imputed && (
                        <div className="text-[11px] text-amber-700">
                          * Value was missing in Excel and imputed using training median.
                        </div>
                      )}
                    </div>
                  </div>
                );
              }}
            />
            <Bar dataKey="shap_value" radius={[3, 3, 3, 3]} maxBarSize={22}>
              {chartData.map((entry) => (
                <Cell key={entry.feature} fill={getBarColor(entry.shap_value)} />
              ))}
            </Bar>
          </BarChart>
        </ResponsiveContainer>
      </div>
    </div>
  );
}

