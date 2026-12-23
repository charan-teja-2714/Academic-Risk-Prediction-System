import { useEffect, useState } from "react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { AlertTriangle, CheckCircle2, Database, Layers } from "lucide-react";
import { api } from "../api/client";
import type { ModelInfoResponse, RiskCategory } from "../types/api";
import { ErrorBanner } from "../components/common/ErrorBanner";
import { LoadingState } from "../components/common/LoadingState";

export function ModelCardPage() {
  const [info, setInfo] = useState<ModelInfoResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api
      .getModelInfo()
      .then(setInfo)
      .catch((e) => setError(e instanceof Error ? e.message : "Failed to load model card."))
      .finally(() => setLoading(false));
  }, []);

  if (loading) return <LoadingState message="Loading versioned model card & metrics..." />;
  if (error || !info) return <ErrorBanner message={error || "Model information unavailable."} />;

  const { metadata, model_comparison } = info;
  const clfEntries = Object.entries(model_comparison.classifiers);
  const regEntries = Object.entries(model_comparison.regressors);
  const selectedClf = model_comparison.selected_classifier;
  const selectedClfData = model_comparison.classifiers[selectedClf];

  const clfChartData = clfEntries.map(([name, m]) => ({
    name: name.replace(" Regression", " Reg."),
    "Macro F1": Number(m.test.f1_macro.toFixed(3)),
    "ROC-AUC (OvR)": Number(m.test.roc_auc_ovr_macro.toFixed(3)),
    "High-Risk Recall": Number(m.test.high_risk_recall.toFixed(3)),
  }));

  const regChartData = regEntries.map(([name, m]) => ({
    name: name.replace(" Baseline", ""),
    MAE: Number(m.test.mae.toFixed(2)),
    RMSE: Number(m.test.rmse.toFixed(2)),
  }));

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight text-slate-900">Model Card &amp; Evaluation Metrics</h1>
        <p className="mt-1 text-sm text-slate-500">
          Transparent provenance, leak-free train/test split details, and side-by-side comparison across Logistic Regression, Random Forest, and XGBoost.
        </p>
      </div>

      {/* Dataset Provenance & Integrity Banner */}
      <div
        className={`rounded-xl border p-5 ${
          metadata.dataset.is_demo
            ? "border-amber-200 bg-amber-50/70"
            : "border-emerald-200 bg-emerald-50/60"
        }`}
      >
        <div className="flex items-start gap-3">
          {metadata.dataset.is_demo ? (
            <AlertTriangle className="mt-0.5 h-5 w-5 shrink-0 text-amber-600" />
          ) : (
            <Database className="mt-0.5 h-5 w-5 shrink-0 text-emerald-600" />
          )}
          <div className="space-y-1.5 text-xs">
            <div className="flex flex-wrap items-center gap-2">
              <span className="text-sm font-bold text-slate-900">
                Training Dataset: {metadata.dataset.dataset_label}
              </span>
              <span className="rounded-full bg-white px-2 py-0.5 font-mono text-[11px] font-medium text-slate-700 border border-slate-200">
                {metadata.dataset.academic_level}
              </span>
              {metadata.dataset.is_demo && (
                <span className="rounded-full bg-amber-200/80 px-2 py-0.5 text-[10px] font-bold text-amber-950">
                  SYNTHETIC DEMO
                </span>
              )}
            </div>
            <p className="text-slate-700 leading-relaxed">{metadata.dataset.disclaimer}</p>
            <div className="pt-1 flex flex-wrap gap-x-5 gap-y-1 text-slate-600 tabular-nums">
              <span>Artifact: <strong className="font-mono">{info.active_version}</strong></span>
              <span>Samples: <strong>{metadata.dataset.n_samples}</strong></span>
              <span>Train / Test: <strong>{metadata.split.n_train} / {metadata.split.n_test}</strong></span>
              <span>Trained: <strong>{new Date(metadata.trained_at_utc).toLocaleString()}</strong></span>
            </div>
          </div>
        </div>
      </div>

      {/* Classification Comparison Table + Chart */}
      <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-[0_1px_2px_rgba(15,23,42,0.03)] space-y-5">
        <div>
          <h2 className="text-base font-semibold text-slate-900">Risk Classification Comparison (Low / Moderate / High)</h2>
          <p className="text-xs text-slate-500">{metadata.selection_criteria.classifier}</p>
        </div>

        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="bg-slate-50 text-slate-600 border-b border-slate-200">
              <tr>
                <th className="px-3 py-2.5 font-semibold">Algorithm</th>
                <th className="px-3 py-2.5 font-semibold">CV Macro F1</th>
                <th className="px-3 py-2.5 font-semibold">Test Macro F1</th>
                <th className="px-3 py-2.5 font-semibold">Test Weighted F1</th>
                <th className="px-3 py-2.5 font-semibold">Test ROC-AUC (OvR)</th>
                <th className="px-3 py-2.5 font-semibold">Test Macro Recall</th>
                <th className="px-3 py-2.5 font-semibold">High-Risk Recall</th>
                <th className="px-3 py-2.5 font-semibold">Scaled</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 tabular-nums">
              {clfEntries.map(([name, m]) => {
                const isBest = name === selectedClf;
                return (
                  <tr key={name} className={isBest ? "bg-indigo-50/40" : ""}>
                    <td className="px-3 py-2.5 font-semibold text-slate-900 whitespace-nowrap">
                      <span className="inline-flex items-center gap-1.5">
                        {name}
                        {isBest && (
                          <span className="inline-flex items-center gap-1 rounded-full bg-indigo-100 px-2 py-0.5 text-[10px] font-bold text-indigo-800">
                            <CheckCircle2 className="h-3 w-3" /> Active
                          </span>
                        )}
                      </span>
                    </td>
                    <td className="px-3 py-2.5">
                      {m.cv.f1_macro_mean.toFixed(4)} ± {m.cv.f1_macro_std.toFixed(4)}
                    </td>
                    <td className="px-3 py-2.5 font-semibold">{m.test.f1_macro.toFixed(4)}</td>
                    <td className="px-3 py-2.5">{m.test.f1_weighted.toFixed(4)}</td>
                    <td className="px-3 py-2.5">{m.test.roc_auc_ovr_macro.toFixed(4)}</td>
                    <td className="px-3 py-2.5">{m.test.recall_macro.toFixed(4)}</td>
                    <td className="px-3 py-2.5 font-semibold text-red-700">{m.test.high_risk_recall.toFixed(4)}</td>
                    <td className="px-3 py-2.5 text-slate-500">{m.scaled_features ? "StandardScaler" : "None (Tree)"}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>

        <div className="grid grid-cols-1 gap-5 lg:grid-cols-2">
          <div className="h-60">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={clfChartData} margin={{ top: 8, right: 12, left: -12, bottom: 0 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" vertical={false} />
                <XAxis dataKey="name" tick={{ fontSize: 11, fill: "#475569" }} axisLine={false} tickLine={false} />
                <YAxis domain={[0, 1]} tick={{ fontSize: 11, fill: "#64748b" }} axisLine={false} tickLine={false} />
                <Tooltip contentStyle={{ fontSize: 12, borderRadius: 8 }} />
                <Legend wrapperStyle={{ fontSize: 11 }} />
                <Bar dataKey="Macro F1" fill="#4F46E5" radius={[4, 4, 0, 0]} />
                <Bar dataKey="ROC-AUC (OvR)" fill="#0EA5E9" radius={[4, 4, 0, 0]} />
                <Bar dataKey="High-Risk Recall" fill="#DC2626" radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>

          {/* Confusion Matrix for Active Classifier */}
          <div>
            <h3 className="mb-2 text-xs font-semibold uppercase tracking-wider text-slate-500">
              Held-Out Test Confusion Matrix ({selectedClf})
            </h3>
            <table className="w-full border-collapse text-center text-xs tabular-nums">
              <thead>
                <tr>
                  <th className="p-2 text-[11px] font-medium text-slate-500">Actual \ Pred</th>
                  {selectedClfData.test.confusion_matrix.labels.map((lbl) => (
                    <th key={lbl} className="p-2 font-semibold text-slate-700 border border-slate-200 bg-slate-50">
                      {lbl}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {selectedClfData.test.confusion_matrix.matrix.map((row, rIdx) => {
                  const rowLabel = selectedClfData.test.confusion_matrix.labels[rIdx] as RiskCategory;
                  return (
                    <tr key={rowLabel}>
                      <td className="p-2 font-semibold text-slate-700 border border-slate-200 bg-slate-50">
                        {rowLabel}
                      </td>
                      {row.map((cnt, cIdx) => (
                        <td
                          key={cIdx}
                          className={`p-2.5 border border-slate-200 font-semibold ${
                            rIdx === cIdx ? "bg-indigo-50 text-indigo-800" : "bg-white text-slate-600"
                          }`}
                        >
                          {cnt}
                        </td>
                      ))}
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </div>
      </div>

      {/* Regression Comparison Table + Chart */}
      <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-[0_1px_2px_rgba(15,23,42,0.03)] space-y-5">
        <div>
          <h2 className="text-base font-semibold text-slate-900">Final Exam Score Regression Comparison (0–100 Scale)</h2>
          <p className="text-xs text-slate-500">{metadata.selection_criteria.regressor}</p>
        </div>

        <div className="grid grid-cols-1 gap-5 lg:grid-cols-5">
          <div className="lg:col-span-3 overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="bg-slate-50 text-slate-600 border-b border-slate-200">
                <tr>
                  <th className="px-3 py-2.5 font-semibold">Algorithm</th>
                  <th className="px-3 py-2.5 font-semibold">CV RMSE</th>
                  <th className="px-3 py-2.5 font-semibold">Test MAE</th>
                  <th className="px-3 py-2.5 font-semibold">Test RMSE</th>
                  <th className="px-3 py-2.5 font-semibold">Test R²</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 tabular-nums">
                {regEntries.map(([name, m]) => {
                  const isBest = name === model_comparison.selected_regressor;
                  return (
                    <tr key={name} className={isBest ? "bg-indigo-50/40" : ""}>
                      <td className="px-3 py-2.5 font-semibold text-slate-900 whitespace-nowrap">
                        <span className="inline-flex items-center gap-1.5">
                          {name}
                          {isBest && (
                            <span className="rounded-full bg-indigo-100 px-2 py-0.5 text-[10px] font-bold text-indigo-800">
                              Active
                            </span>
                          )}
                        </span>
                      </td>
                      <td className="px-3 py-2.5">{m.cv.rmse_mean.toFixed(3)} ± {m.cv.rmse_std.toFixed(3)}</td>
                      <td className="px-3 py-2.5">{m.test.mae.toFixed(3)}</td>
                      <td className="px-3 py-2.5 font-semibold">{m.test.rmse.toFixed(3)}</td>
                      <td className="px-3 py-2.5">{m.test.r2.toFixed(4)}</td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>

          <div className="lg:col-span-2 h-48">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={regChartData} margin={{ top: 8, right: 12, left: -12, bottom: 0 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" vertical={false} />
                <XAxis dataKey="name" tick={{ fontSize: 11, fill: "#475569" }} axisLine={false} tickLine={false} />
                <YAxis tick={{ fontSize: 11, fill: "#64748b" }} axisLine={false} tickLine={false} />
                <Tooltip contentStyle={{ fontSize: 12, borderRadius: 8 }} />
                <Legend wrapperStyle={{ fontSize: 11 }} />
                <Bar dataKey="MAE" fill="#6366F1" radius={[4, 4, 0, 0]} />
                <Bar dataKey="RMSE" fill="#0F172A" radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>
      </div>

      {/* Leakage Controls & Library Versions */}
      <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-[0_1px_2px_rgba(15,23,42,0.03)] space-y-3">
        <div className="flex items-center gap-2">
          <Layers className="h-4 w-4 text-indigo-600" />
          <h3 className="text-sm font-semibold text-slate-900">Methodology, Labeling &amp; Leakage Safeguards</h3>
        </div>
        <ul className="list-disc space-y-1.5 pl-5 text-xs text-slate-600">
          <li><strong>Split policy:</strong> {metadata.split.strategy}.</li>
          <li><strong>Training label note:</strong> {metadata.risk_labeling_thresholds.note} (High &lt; {metadata.risk_labeling_thresholds.high_risk_lt}, Moderate &lt; {metadata.risk_labeling_thresholds.moderate_risk_lt}).</li>
          <li><strong>SHAP explainers:</strong> Classifier uses <code className="font-mono">{metadata.selected_models.classifier.shap_explainer}</code> ({metadata.selected_models.classifier.shap_output_unit}); Regressor uses <code className="font-mono">{metadata.selected_models.regressor.shap_explainer}</code> ({metadata.selected_models.regressor.shap_output_unit}).</li>
          <li>
            <strong>Libraries:</strong>{" "}
            {Object.entries(metadata.library_versions)
              .map(([k, v]) => `${k} ${v}`)
              .join(" · ")}
          </li>
        </ul>
      </div>
    </div>
  );
}

