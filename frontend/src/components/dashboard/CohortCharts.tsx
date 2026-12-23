import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Legend,
  Pie,
  PieChart,
  ResponsiveContainer,
  Scatter,
  ScatterChart,
  Tooltip,
  XAxis,
  YAxis,
  ZAxis,
} from "recharts";
import type { BatchSummaryResponse, RiskCategory } from "../../types/api";

const RISK_COLORS: Record<RiskCategory, string> = {
  Low: "#059669",
  Moderate: "#D97706",
  High: "#DC2626",
};

interface CohortChartsProps {
  batch: BatchSummaryResponse;
  onSelectStudent?: (recordId: number) => void;
}

export function CohortCharts({ batch, onSelectStudent }: CohortChartsProps) {
  const riskData = (["High", "Moderate", "Low"] as RiskCategory[]).map((name) => ({
    name,
    value: batch.risk_counts[name] || 0,
    color: RISK_COLORS[name],
  }));

  const highPoints = batch.scatter_points.filter(
    (p) => p.risk_category === "High" && p.attendance_pct !== null
  );
  const modPoints = batch.scatter_points.filter(
    (p) => p.risk_category === "Moderate" && p.attendance_pct !== null
  );
  const lowPoints = batch.scatter_points.filter(
    (p) => p.risk_category === "Low" && p.attendance_pct !== null
  );

  const topShap = batch.mean_abs_shap_global.slice(0, 8);

  return (
    <div className="grid grid-cols-1 gap-5 lg:grid-cols-2">
      {/* Risk Distribution */}
      <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-[0_1px_2px_rgba(15,23,42,0.03)]">
        <div className="mb-3">
          <h3 className="text-sm font-semibold text-slate-900">Academic Risk Distribution</h3>
          <p className="text-xs text-slate-500">
            Predicted directly by {batch.classifier_algorithm} classifier
          </p>
        </div>
        <div className="h-60">
          <ResponsiveContainer width="100%" height="100%">
            <PieChart>
              <Pie
                data={riskData}
                dataKey="value"
                nameKey="name"
                cx="50%"
                cy="50%"
                innerRadius={56}
                outerRadius={86}
                paddingAngle={2}
              >
                {riskData.map((entry) => (
                  <Cell key={entry.name} fill={entry.color} />
                ))}
              </Pie>
              <Tooltip
                formatter={(value: number, name: string) => [
                  `${value} (${batch.student_count ? ((value / batch.student_count) * 100).toFixed(1) : 0}%)`,
                  `${name} Risk`,
                ]}
                contentStyle={{ fontSize: 12, borderRadius: 8, borderColor: "#e2e8f0" }}
              />
              <Legend
                iconType="circle"
                formatter={(value) => <span className="text-xs text-slate-700">{value} Risk</span>}
              />
            </PieChart>
          </ResponsiveContainer>
        </div>
      </div>

      {/* Predicted Final Score Histogram */}
      <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-[0_1px_2px_rgba(15,23,42,0.03)]">
        <div className="mb-3">
          <h3 className="text-sm font-semibold text-slate-900">Predicted Final Exam Score Distribution</h3>
          <p className="text-xs text-slate-500">
            Predicted by {batch.regressor_algorithm} regressor (0–100 scale)
          </p>
        </div>
        <div className="h-60">
          <ResponsiveContainer width="100%" height="100%">
            <BarChart data={batch.score_histogram} margin={{ top: 8, right: 12, left: -12, bottom: 0 }}>
              <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" vertical={false} />
              <XAxis dataKey="range" tick={{ fontSize: 11, fill: "#64748b" }} axisLine={false} tickLine={false} />
              <YAxis allowDecimals={false} tick={{ fontSize: 11, fill: "#64748b" }} axisLine={false} tickLine={false} />
              <Tooltip
                formatter={(value: number) => [`${value} students`, "Count"]}
                contentStyle={{ fontSize: 12, borderRadius: 8, borderColor: "#e2e8f0" }}
              />
              <Bar dataKey="count" radius={[6, 6, 0, 0]} maxBarSize={42}>
                {batch.score_histogram.map((b) => {
                  const color =
                    b.range === "0–39" || b.range === "40–49"
                      ? "#DC2626"
                      : b.range === "50–59"
                      ? "#D97706"
                      : b.range === "60–69"
                      ? "#6366F1"
                      : "#059669";
                  return <Cell key={b.range} fill={color} />;
                })}
              </Bar>
            </BarChart>
          </ResponsiveContainer>
        </div>
      </div>

      {/* Attendance vs Predicted Score Scatter */}
      <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-[0_1px_2px_rgba(15,23,42,0.03)]">
        <div className="mb-3">
          <h3 className="text-sm font-semibold text-slate-900">Attendance vs. Predicted Final Score</h3>
          <p className="text-xs text-slate-500">Click any point to inspect that student&apos;s SHAP explanation</p>
        </div>
        <div className="h-64">
          <ResponsiveContainer width="100%" height="100%">
            <ScatterChart margin={{ top: 10, right: 16, bottom: 12, left: -8 }}>
              <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
              <XAxis
                type="number"
                dataKey="attendance_pct"
                name="Attendance"
                unit="%"
                domain={[0, 100]}
                tick={{ fontSize: 11, fill: "#64748b" }}
              />
              <YAxis
                type="number"
                dataKey="predicted_final_score"
                name="Predicted Score"
                domain={[0, 100]}
                tick={{ fontSize: 11, fill: "#64748b" }}
              />
              <ZAxis range={[44, 44]} />
              <Tooltip
                cursor={{ strokeDasharray: "3 3" }}
                content={({ active, payload }) => {
                  if (!active || !payload?.length) return null;
                  const p = payload[0].payload as BatchSummaryResponse["scatter_points"][number];
                  return (
                    <div className="rounded-lg border border-slate-200 bg-white p-2.5 text-xs shadow-md">
                      <div className="font-semibold text-slate-900">
                        {p.student_name} ({p.student_id})
                      </div>
                      <div className="mt-1 space-y-0.5 text-slate-600 tabular-nums">
                        <div>Attendance: {p.attendance_pct}%</div>
                        <div>Predicted Score: {p.predicted_final_score.toFixed(1)}</div>
                        <div>P(High Risk): {(p.prob_high * 100).toFixed(1)}%</div>
                      </div>
                    </div>
                  );
                }}
              />
              <Legend wrapperStyle={{ fontSize: 11 }} />
              <Scatter
                name="High Risk"
                data={highPoints}
                fill="#DC2626"
                fillOpacity={0.8}
                className="cursor-pointer"
                onClick={(pt) => {
                  const id = (pt as { record_id?: number | null }).record_id;
                  if (id && onSelectStudent) onSelectStudent(id);
                }}
              />
              <Scatter
                name="Moderate Risk"
                data={modPoints}
                fill="#D97706"
                fillOpacity={0.78}
                className="cursor-pointer"
                onClick={(pt) => {
                  const id = (pt as { record_id?: number | null }).record_id;
                  if (id && onSelectStudent) onSelectStudent(id);
                }}
              />
              <Scatter
                name="Low Risk"
                data={lowPoints}
                fill="#059669"
                fillOpacity={0.72}
                className="cursor-pointer"
                onClick={(pt) => {
                  const id = (pt as { record_id?: number | null }).record_id;
                  if (id && onSelectStudent) onSelectStudent(id);
                }}
              />
            </ScatterChart>
          </ResponsiveContainer>
        </div>
      </div>

      {/* Cohort Mean |SHAP| Drivers */}
      <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-[0_1px_2px_rgba(15,23,42,0.03)]">
        <div className="mb-3">
          <h3 className="text-sm font-semibold text-slate-900">Top Cohort Drivers (Mean |SHAP| — High Risk)</h3>
          <p className="text-xs text-slate-500">
            Average magnitude of each feature&apos;s SHAP impact across this uploaded cohort
          </p>
        </div>
        <div className="h-64">
          <ResponsiveContainer width="100%" height="100%">
            <BarChart data={topShap} layout="vertical" margin={{ top: 4, right: 20, left: 20, bottom: 4 }}>
              <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" horizontal={false} />
              <XAxis type="number" tick={{ fontSize: 11, fill: "#64748b" }} axisLine={false} tickLine={false} />
              <YAxis
                type="category"
                dataKey="display_name"
                width={136}
                tick={{ fontSize: 11, fill: "#334155" }}
                axisLine={false}
                tickLine={false}
              />
              <Tooltip
                formatter={(value: number) => [value.toFixed(4), "Mean |SHAP|"]}
                contentStyle={{ fontSize: 12, borderRadius: 8, borderColor: "#e2e8f0" }}
              />
              <Bar dataKey="mean_abs_shap" fill="#4F46E5" radius={[0, 6, 6, 0]} maxBarSize={20} />
            </BarChart>
          </ResponsiveContainer>
        </div>
      </div>
    </div>
  );
}

