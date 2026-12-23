import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { AlertTriangle, ArrowLeft, Info } from "lucide-react";
import { api } from "../api/client";
import type { StudentDetailResponse } from "../types/api";
import { ErrorBanner } from "../components/common/ErrorBanner";
import { LoadingState } from "../components/common/LoadingState";
import { RiskBadge } from "../components/common/RiskBadge";
import { FactorListCard } from "../components/student/FactorListCard";
import { ProbabilityBreakdown } from "../components/student/ProbabilityBreakdown";
import { ShapContributionChart } from "../components/student/ShapContributionChart";

type ShapViewMode = "risk_high" | "risk_moderate" | "risk_low" | "score";

export function StudentDetailPage() {
  const { recordId } = useParams();
  const [student, setStudent] = useState<StudentDetailResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [shapMode, setShapMode] = useState<ShapViewMode>("risk_high");

  useEffect(() => {
    const idNum = Number(recordId);
    if (!Number.isFinite(idNum) || idNum <= 0) {
      setError("Invalid student record ID.");
      setLoading(false);
      return;
    }
    setLoading(true);
    api
      .getStudentDetail(idNum)
      .then(setStudent)
      .catch((e) => setError(e instanceof Error ? e.message : "Failed to load student analysis."))
      .finally(() => setLoading(false));
  }, [recordId]);

  if (loading) return <LoadingState message="Computing individual SHAP analysis view..." />;
  if (error || !student) {
    return (
      <div className="space-y-4">
        <Link to="/" className="inline-flex items-center gap-1.5 text-xs font-medium text-indigo-700 hover:underline">
          <ArrowLeft className="h-3.5 w-3.5" /> Back to Dashboard
        </Link>
        <ErrorBanner message={error || "Student record not found."} />
      </div>
    );
  }

  const featureEntries = Object.entries(student.raw_features);
  const imputedSet = new Set(student.imputed_fields);

  const activeShap = (() => {
    if (shapMode === "score") {
      return {
        contributions: student.regressor_contributions,
        baseValue: student.regressor_base_value,
        unit: student.regressor_output_unit,
        explainer: student.regressor_explainer,
        algorithm: student.regressor_algorithm,
      };
    }
    const cls = shapMode === "risk_high" ? "High" : shapMode === "risk_moderate" ? "Moderate" : "Low";
    return {
      contributions: student.classifier_contributions_by_class[cls],
      baseValue: student.classifier_base_values[cls] ?? 0,
      unit: student.classifier_output_unit,
      explainer: student.classifier_explainer,
      algorithm: student.classifier_algorithm,
    };
  })();

  const scoreBarColor =
    student.predicted_final_score < 50
      ? "bg-red-500"
      : student.predicted_final_score < 65
      ? "bg-amber-500"
      : "bg-emerald-500";

  return (
    <div className="space-y-6">
      {/* Breadcrumb */}
      <div className="flex flex-wrap items-center justify-between gap-2">
        <Link
          to={`/?batch=${encodeURIComponent(student.batch_id)}`}
          className="inline-flex items-center gap-1.5 text-xs font-semibold text-indigo-700 hover:text-indigo-800"
        >
          <ArrowLeft className="h-3.5 w-3.5" />
          Back to {student.batch_label}
        </Link>
        <span className="text-xs text-slate-500">
          Model <code className="font-mono text-slate-700">{student.model_version}</code>
        </span>
      </div>

      {/* Header Card */}
      <div className="rounded-xl border border-slate-200 bg-white p-6 shadow-[0_1px_2px_rgba(15,23,42,0.03)]">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div>
            <div className="flex flex-wrap items-center gap-2.5">
              <h1 className="text-2xl font-bold tracking-tight text-slate-900">{student.student_name}</h1>
              <span className="rounded-md bg-slate-100 px-2 py-0.5 font-mono text-xs font-medium text-slate-700">
                {student.student_id}
              </span>
              {student.is_demo && (
                <span className="rounded-full border border-amber-200 bg-amber-50 px-2.5 py-0.5 text-[11px] font-semibold text-amber-800">
                  DEMO / SYNTHETIC
                </span>
              )}
            </div>
            <p className="mt-1.5 text-sm text-slate-500">
              {[
                student.program || "Unspecified Program",
                student.semester || null,
                student.section ? `Section ${student.section}` : null,
              ]
                .filter(Boolean)
                .join(" · ")}
            </p>
          </div>
          <RiskBadge category={student.predicted_risk_category} size="lg" />
        </div>

        {student.is_demo && (
          <div className="mt-4 flex items-start gap-2 rounded-lg border border-amber-200 bg-amber-50/70 px-3 py-2 text-xs text-amber-900">
            <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0 text-amber-600" />
            <span>{student.disclaimer}</span>
          </div>
        )}
      </div>

      {/* Top Metrics Row: Predicted Score + Risk Probabilities */}
      <div className="grid grid-cols-1 gap-5 lg:grid-cols-2">
        <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-[0_1px_2px_rgba(15,23,42,0.03)] flex flex-col justify-between gap-4">
          <div>
            <h3 className="text-sm font-semibold text-slate-900">Predicted Final Examination Score</h3>
            <p className="text-xs text-slate-500">
              Direct regression output from {student.regressor_algorithm} (0–100 scale)
            </p>
          </div>
          <div className="flex items-baseline gap-2">
            <span className="text-5xl font-bold tracking-tight text-slate-900 tabular-nums">
              {student.predicted_final_score.toFixed(1)}
            </span>
            <span className="text-lg font-medium text-slate-400">/ 100</span>
          </div>
          <div className="space-y-1.5">
            <div className="h-3 w-full overflow-hidden rounded-full bg-slate-100">
              <div
                className={`h-full rounded-full transition-all ${scoreBarColor}`}
                style={{ width: `${Math.min(100, Math.max(0, student.predicted_final_score))}%` }}
              />
            </div>
            <div className="flex justify-between text-[11px] text-slate-400 tabular-nums">
              <span>0</span>
              <span>50</span>
              <span>65</span>
              <span>100</span>
            </div>
          </div>
          <p className="text-xs text-slate-500">
            Note: Risk category (<strong>{student.predicted_risk_category} Risk</strong>) is predicted independently by the trained{" "}
            <strong>{student.classifier_algorithm}</strong> classifier, not by applying a threshold rule to this score.
          </p>
        </div>

        <ProbabilityBreakdown
          probabilities={student.probabilities}
          predictedCategory={student.predicted_risk_category}
          elevatedRiskProb={student.elevated_risk_prob}
          classifierAlgorithm={student.classifier_algorithm}
        />
      </div>

      {/* Academic Performance Summary Grid */}
      <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-[0_1px_2px_rgba(15,23,42,0.03)]">
        <div className="mb-4 flex flex-wrap items-center justify-between gap-2">
          <div>
            <h3 className="text-sm font-semibold text-slate-900">Academic Performance Summary</h3>
            <p className="text-xs text-slate-500">Observed feature values extracted from the uploaded Excel sheet</p>
          </div>
          {student.imputed_fields.length > 0 && (
            <span className="rounded-full border border-amber-200 bg-amber-50 px-2.5 py-0.5 text-[11px] font-medium text-amber-800">
              {student.imputed_fields.length} field(s) imputed with training median
            </span>
          )}
        </div>
        <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-5">
          {featureEntries.map(([fname, val]) => {
            const meta = student.feature_metadata[fname];
            const isImputed = imputedSet.has(fname);
            const normVal = student.normalized_features[fname];
            const wasRescaled = val !== null && normVal !== null && Math.abs(val - normVal) > 0.01;
            return (
              <div
                key={fname}
                className={`rounded-lg border p-3 ${
                  isImputed ? "border-amber-200 bg-amber-50/40" : "border-slate-200/80 bg-slate-50/50"
                }`}
              >
                <div className="truncate text-[11px] font-medium text-slate-500">
                  {meta?.display_name || fname}
                </div>
                <div className="mt-1 text-lg font-bold text-slate-900 tabular-nums">
                  {val !== null ? (
                    <>
                      {val}
                      {meta?.unit ? <span className="ml-1 text-xs font-medium text-slate-500">{meta.unit}</span> : null}
                    </>
                  ) : (
                    <span className="text-xs font-semibold text-amber-700">Median Imputed</span>
                  )}
                </div>
                {wasRescaled && (
                  <div className="mt-0.5 text-[10px] text-indigo-600 tabular-nums">
                    Scaled to {normVal?.toFixed(2)} for model
                  </div>
                )}
              </div>
            );
          })}
        </div>
      </div>

      {/* Interactive SHAP Feature Contribution Chart */}
      <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-[0_1px_2px_rgba(15,23,42,0.03)] space-y-4">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <h3 className="text-sm font-semibold text-slate-900">SHAP Feature Contribution Chart</h3>
            <p className="text-xs text-slate-500">
              Computed live via <code className="font-mono text-slate-700">shap.{activeShap.explainer}</code> on{" "}
              {activeShap.algorithm} (unit: <strong>{activeShap.unit}</strong>)
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-1 rounded-lg bg-slate-100 p-1">
            {[
              { id: "risk_high" as const, label: "High Risk" },
              { id: "risk_moderate" as const, label: "Moderate Risk" },
              { id: "risk_low" as const, label: "Low Risk" },
              { id: "score" as const, label: "Predicted Score" },
            ].map((tab) => (
              <button
                key={tab.id}
                type="button"
                onClick={() => setShapMode(tab.id)}
                className={`rounded-md px-2.5 py-1 text-xs font-semibold transition-colors ${
                  shapMode === tab.id
                    ? "bg-white text-indigo-700 shadow-sm"
                    : "text-slate-600 hover:text-slate-900"
                }`}
              >
                {tab.label}
              </button>
            ))}
          </div>
        </div>

        <ShapContributionChart
          contributions={activeShap.contributions}
          baseValue={activeShap.baseValue}
          unit={activeShap.unit}
          mode={shapMode}
        />

        <div className="flex items-start gap-2 rounded-lg bg-slate-50 px-3 py-2 text-[11px] text-slate-600 border border-slate-200/70">
          <Info className="mt-0.5 h-3.5 w-3.5 shrink-0 text-slate-400" />
          <span>
            Each bar shows the exact additive feature attribution relative to the model&apos;s expected base value. Values marked with{" "}
            <strong>*</strong> were blank in Excel and filled by the training pipeline&apos;s median imputer.
          </span>
        </div>
      </div>

      {/* Risk-Increasing vs Risk-Reducing Factors */}
      <div className="grid grid-cols-1 gap-5 lg:grid-cols-2">
        <FactorListCard
          title="Factors Contributing to Increased Risk"
          subtitle="Features with positive SHAP impact pushing High-Risk output upward"
          variant="risk"
          factors={student.risk_increasing_factors}
          unit={student.classifier_output_unit}
        />
        <FactorListCard
          title="Factors Contributing to Reduced Risk"
          subtitle="Features with negative SHAP impact pulling High-Risk output downward"
          variant="protective"
          factors={student.risk_reducing_factors}
          unit={student.classifier_output_unit}
        />
      </div>
    </div>
  );
}

