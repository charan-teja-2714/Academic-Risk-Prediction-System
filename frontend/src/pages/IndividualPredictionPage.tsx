import { useEffect, useMemo, useState, type FormEvent } from "react";
import {
  AlertCircle,
  AlertTriangle,
  CheckCircle2,
  ChevronDown,
  ChevronUp,
  Loader2,
  RotateCcw,
  ShieldAlert,
} from "lucide-react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { OuladApiError, ouladApi } from "../api/ouladClient";
import type {
  CheckpointDay,
  CoreInputFieldSpec,
  IndividualPredictionResponse,
  OuladModelInfoResponse,
} from "../types/oulad";

const CHECKPOINTS: Array<{ day: CheckpointDay; desc: string }> = [
  { day: 28, desc: "Week 4" },
  { day: 60, desc: "Week 9" },
  { day: 90, desc: "Week 13" },
  { day: 120, desc: "Week 17" },
];

const OUTCOME_COLORS: Record<string, string> = {
  Distinction: "#15803D",
  Pass: "#1D4ED8",
  Fail: "#B45309",
  Withdrawn: "#B91C1C",
};

const COMPLETENESS_DISPLAY: Record<
  string,
  { label: string; style: string; note: string }
> = {
  complete_oulad: {
    label: "Complete Information",
    style: "bg-emerald-50 text-emerald-700 border-emerald-200",
    note: "All expected course and online activity details were provided.",
  },
  partial_core_oulad: {
    label: "Partial Information",
    style: "bg-amber-50 text-amber-800 border-amber-200",
    note: "Some optional or detailed online activity fields were left blank. Missing information can affect prediction quality.",
  },
  limited_missing_vle: {
    label: "Incomplete Information (No Learning Activity)",
    style: "bg-red-50 text-red-800 border-red-200",
    note: "Online learning activity details were not provided. This result is based on incomplete information and is not equivalent to a complete record.",
  },
};

// Fallback primary order matching the simplified UX specification
const PRIMARY_FEATURE_SET = new Set([
  "age_band",
  "num_of_prev_attempts",
  "studied_credits",
  "assess_due_count_by_cutoff",
  "assess_submitted_count",
  "assess_mean_score",
  "assess_latest_score",
  "vle_total_clicks",
  "vle_active_days",
  "vle_recent_clicks_14d",
]);

const PLACEHOLDER_HINTS: Record<string, string> = {
  num_of_prev_attempts: "e.g., 0",
  studied_credits: "e.g., 60",
  assess_due_count_by_cutoff: "e.g., 2",
  assess_submitted_count: "e.g., 2",
  assess_mean_score: "0 - 100 (optional)",
  assess_latest_score: "0 - 100 (optional)",
  vle_total_clicks: "Optional online activities",
  vle_active_days: "Optional active days",
  vle_recent_clicks_14d: "Optional last 14 days",
};

export function IndividualPredictionPage() {
  const [modelInfo, setModelInfo] = useState<OuladModelInfoResponse | null>(null);
  const [studentId, setStudentId] = useState("");
  const [checkpoint, setCheckpoint] = useState<CheckpointDay>(60);
  // Start empty so we never invent default academic values
  const [values, setValues] = useState<Record<string, string>>({});
  const [showAdvanced, setShowAdvanced] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [fieldErrors, setFieldErrors] = useState<Record<string, string>>({});
  const [apiError, setApiError] = useState<string | null>(null);
  const [apiErrorList, setApiErrorList] = useState<string[]>([]);
  const [result, setResult] = useState<IndividualPredictionResponse | null>(null);

  useEffect(() => {
    ouladApi
      .getModelInfo()
      .then(setModelInfo)
      .catch((err) =>
        setApiError(
          err instanceof Error
            ? err.message
            : "Could not load form details. Make sure the backend service is running."
        )
      );
  }, []);

  const sections = useMemo(() => {
    const specs = modelInfo?.feature_schema.core_input_fields ?? [];
    const isPrim = (s: CoreInputFieldSpec) =>
      typeof s.is_primary === "boolean" ? s.is_primary : PRIMARY_FEATURE_SET.has(s.model_feature);
    return {
      primaryBg: specs.filter((s) => s.section === "background" && isPrim(s)),
      primaryAssess: specs.filter((s) => s.section === "assessment" && isPrim(s)),
      primaryVle: specs.filter((s) => s.section === "vle" && isPrim(s)),
      advBg: specs.filter((s) => s.section === "background" && !isPrim(s)),
      advAssess: specs.filter((s) => s.section === "assessment" && !isPrim(s)),
      advVle: specs.filter((s) => s.section === "vle" && !isPrim(s)),
    };
  }, [modelInfo]);

  const advancedCount =
    sections.advBg.length + sections.advAssess.length + sections.advVle.length;

  const updateVal = (key: string, val: string) => {
    setValues((prev) => ({ ...prev, [key]: val }));
    if (fieldErrors[key]) {
      setFieldErrors((prev) => {
        const next = { ...prev };
        delete next[key];
        return next;
      });
    }
  };

  const resetForm = () => {
    setStudentId("");
    setCheckpoint(60);
    setValues({});
    setFieldErrors({});
    setApiError(null);
    setApiErrorList([]);
    setResult(null);
  };

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    if (submitting || !modelInfo) return;

    const nextErrs: Record<string, string> = {};
    const trimmedId = studentId.trim();
    if (!trimmedId) {
      nextErrs.__student_id = "Please enter a Student ID.";
    } else if (trimmedId.toUpperCase().startsWith("EXAMPLE-")) {
      nextErrs.__student_id = "Replace the EXAMPLE- placeholder with an actual Student ID.";
    }

    const payloadFeatures: Record<string, string | number | null> = {};
    let hasAdvancedError = false;

    for (const spec of modelInfo.feature_schema.core_input_fields) {
      const raw = (values[spec.model_feature] ?? "").trim();
      if (!raw) {
        if (spec.required) {
          nextErrs[spec.model_feature] = `${spec.excel_header} is required.`;
        }
        payloadFeatures[spec.model_feature] = null;
        continue;
      }
      if (spec.kind === "categorical") {
        if (spec.allowed_values && !spec.allowed_values.includes(raw)) {
          nextErrs[spec.model_feature] = "Select one of the listed options.";
        }
        payloadFeatures[spec.model_feature] = raw;
      } else {
        const num = Number(raw);
        if (!Number.isFinite(num)) {
          nextErrs[spec.model_feature] = "Enter a valid number.";
        } else if (spec.kind === "integer" && !Number.isInteger(num)) {
          nextErrs[spec.model_feature] = "Enter a whole number.";
        } else if (spec.min_value !== null && num < spec.min_value) {
          nextErrs[spec.model_feature] = `Must be at least ${spec.min_value}.`;
        } else if (spec.max_value !== null && num > spec.max_value) {
          nextErrs[spec.model_feature] = `Must be at most ${spec.max_value}.`;
        } else if (spec.cutoff_bounded && num > checkpoint) {
          nextErrs[spec.model_feature] = `Cannot exceed Day ${checkpoint}.`;
        }
        payloadFeatures[spec.model_feature] = Number.isFinite(num) ? num : null;
      }

      if (nextErrs[spec.model_feature]) {
        const isPrim =
          typeof spec.is_primary === "boolean"
            ? spec.is_primary
            : PRIMARY_FEATURE_SET.has(spec.model_feature);
        if (!isPrim) hasAdvancedError = true;
      }
    }

    // Cross-field checks
    const numOrNull = (k: string) =>
      typeof payloadFeatures[k] === "number" ? (payloadFeatures[k] as number) : null;
    const subC = numOrNull("assess_submitted_count");
    const scoredC = numOrNull("assess_scored_count");
    const dueC = numOrNull("assess_due_count_by_cutoff");
    const dueSubC = numOrNull("assess_due_submitted_count");
    const minSc = numOrNull("assess_min_score");
    const maxSc = numOrNull("assess_max_score");
    const firstD = numOrNull("vle_first_click_day");
    const lastD = numOrNull("vle_last_click_day");

    if (subC !== null && scoredC !== null && scoredC > subC) {
      nextErrs.assess_scored_count = "Cannot exceed Assessments Submitted.";
      hasAdvancedError = true;
    }
    if (dueC !== null && dueSubC !== null && dueSubC > dueC) {
      nextErrs.assess_due_submitted_count = "Cannot exceed Assessments Due.";
      hasAdvancedError = true;
    }
    if (minSc !== null && maxSc !== null && minSc > maxSc) {
      nextErrs.assess_min_score = "Cannot exceed Highest Assessment Score.";
      hasAdvancedError = true;
    }
    if (firstD !== null && lastD !== null && firstD > lastD) {
      nextErrs.vle_first_click_day = "Cannot be after Last Activity Day.";
      hasAdvancedError = true;
    }

    if (Object.keys(nextErrs).length > 0) {
      setFieldErrors(nextErrs);
      if (hasAdvancedError) setShowAdvanced(true);
      setApiError("Please review the highlighted fields below.");
      setApiErrorList([]);
      return;
    }

    setFieldErrors({});
    setApiError(null);
    setApiErrorList([]);
    setSubmitting(true);
    try {
      const res = await ouladApi.predictIndividual({
        student_reference: trimmedId,
        checkpoint_day: checkpoint,
        features: payloadFeatures,
      });
      setResult(res);
    } catch (err) {
      if (err instanceof OuladApiError) {
        setApiError(err.message);
        setApiErrorList(err.errors ?? []);
      } else {
        setApiError(err instanceof Error ? err.message : "Could not generate prediction.");
      }
    } finally {
      setSubmitting(false);
    }
  };

  const renderField = (spec: CoreInputFieldSpec) => {
    const val = values[spec.model_feature] ?? "";
    const err = fieldErrors[spec.model_feature];
    const maxAttr =
      spec.cutoff_bounded && spec.max_value !== null
        ? Math.min(spec.max_value, checkpoint)
        : spec.max_value ?? undefined;

    return (
      <div key={spec.model_feature} className="space-y-1">
        <label
          htmlFor={spec.model_feature}
          className="flex items-center justify-between text-xs font-medium text-slate-700"
        >
          <span>
            {spec.excel_header}
            {spec.required && <span className="ml-0.5 text-red-600">*</span>}
          </span>
          {!spec.required && (
            <span className="text-[10px] font-normal text-slate-400">Optional</span>
          )}
        </label>

        {spec.kind === "categorical" ? (
          <select
            id={spec.model_feature}
            value={val}
            onChange={(e) => updateVal(spec.model_feature, e.target.value)}
            className={`w-full rounded-lg border bg-white px-3 py-2 text-sm text-slate-900 focus:outline-none focus:ring-1 ${
              err
                ? "border-red-400 focus:border-red-500 focus:ring-red-500"
                : "border-slate-300 focus:border-blue-600 focus:ring-blue-600"
            }`}
          >
            <option value="">Leave blank if unknown</option>
            {(spec.allowed_values ?? []).map((opt) => (
              <option key={opt} value={opt}>
                {opt}
              </option>
            ))}
          </select>
        ) : (
          <input
            id={spec.model_feature}
            type="number"
            step={spec.kind === "integer" ? "1" : "any"}
            min={spec.min_value ?? undefined}
            max={maxAttr}
            value={val}
            onChange={(e) => updateVal(spec.model_feature, e.target.value)}
            placeholder={PLACEHOLDER_HINTS[spec.model_feature] || "Leave blank if unavailable"}
            className={`w-full rounded-lg border bg-white px-3 py-2 text-sm text-slate-900 tabular-nums focus:outline-none focus:ring-1 ${
              err
                ? "border-red-400 focus:border-red-500 focus:ring-red-500"
                : "border-slate-300 focus:border-blue-600 focus:ring-blue-600"
            }`}
          />
        )}

        {err ? (
          <p className="text-[11px] font-medium text-red-600">{err}</p>
        ) : (
          <p className="text-[11px] leading-snug text-slate-500">{spec.description}</p>
        )}
      </div>
    );
  };

  const chartData = result
    ? (["Distinction", "Pass", "Fail", "Withdrawn"] as const).map((lbl) => ({
        name: lbl,
        score: Number(((result.class_scores[lbl] ?? 0) * 100).toFixed(1)),
      }))
    : [];

  const completenessMeta = result
    ? COMPLETENESS_DISPLAY[result.data_completeness] ?? COMPLETENESS_DISPLAY.partial_core_oulad
    : null;

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight text-[#0F2747]">
          Individual Student Prediction
        </h1>
        <p className="mt-1 text-sm text-slate-600">
          Enter key details for one student to estimate academic risk and likely outcome at a chosen course checkpoint. Fields marked <span className="text-red-600">*</span> are required.
        </p>
      </div>

      {apiError && (
        <div className="rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-800 space-y-1">
          <div className="flex items-start gap-2">
            <AlertCircle className="h-4 w-4 mt-0.5 shrink-0" />
            <span>{apiError}</span>
          </div>
          {apiErrorList.length > 0 && (
            <ul className="list-disc pl-6 text-xs space-y-0.5">
              {apiErrorList.map((msg, idx) => (
                <li key={idx}>{msg}</li>
              ))}
            </ul>
          )}
        </div>
      )}

      <div className="grid grid-cols-1 gap-6 xl:grid-cols-3">
        {/* Clean Simplified Form */}
        <form onSubmit={handleSubmit} className="xl:col-span-2 space-y-5" noValidate>
          {/* Course Checkpoint Selector */}
          <div className="rounded-xl border border-slate-200 bg-white p-5 space-y-2.5">
            <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-1">
              <span className="text-sm font-semibold text-[#0F2747]">Review Checkpoint</span>
              <span className="text-xs text-slate-500">
                Evaluate progress recorded up to this day of the course
              </span>
            </div>
            <div className="grid grid-cols-2 sm:grid-cols-4 gap-2">
              {CHECKPOINTS.map((cp) => (
                <button
                  key={cp.day}
                  type="button"
                  onClick={() => setCheckpoint(cp.day)}
                  className={`rounded-lg border px-3 py-2 text-center transition-colors ${
                    checkpoint === cp.day
                      ? "border-[#0F2747] bg-[#EEF3F8] text-[#0F2747]"
                      : "border-slate-200 bg-white text-slate-600 hover:bg-slate-50"
                  }`}
                >
                  <div className="text-sm font-semibold">Day {cp.day}</div>
                  <div className="text-[11px] text-slate-500">{cp.desc}</div>
                </button>
              ))}
            </div>
          </div>

          {/* Section A: Student Information */}
          <section className="rounded-xl border border-slate-200 bg-white p-5 space-y-4">
            <h2 className="text-sm font-semibold text-[#0F2747]">
              Section A: Student Information
            </h2>
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
              <div className="space-y-1">
                <label htmlFor="student_id" className="text-xs font-medium text-slate-700">
                  Student ID <span className="text-red-600">*</span>
                </label>
                <input
                  id="student_id"
                  type="text"
                  value={studentId}
                  onChange={(e) => {
                    setStudentId(e.target.value);
                    if (fieldErrors.__student_id) {
                      setFieldErrors((prev) => {
                        const n = { ...prev };
                        delete n.__student_id;
                        return n;
                      });
                    }
                  }}
                  placeholder="e.g., STU-2026-014"
                  className={`w-full rounded-lg border px-3 py-2 text-sm text-slate-900 focus:outline-none focus:ring-1 ${
                    fieldErrors.__student_id
                      ? "border-red-400 focus:border-red-500 focus:ring-red-500"
                      : "border-slate-300 focus:border-blue-600 focus:ring-blue-600"
                  }`}
                />
                {fieldErrors.__student_id ? (
                  <p className="text-[11px] font-medium text-red-600">{fieldErrors.__student_id}</p>
                ) : (
                  <p className="text-[11px] text-slate-500">
                    Used only to label your result and history record.
                  </p>
                )}
              </div>
              {sections.primaryBg.map(renderField)}
            </div>
          </section>

          {/* Section B: Academic Performance */}
          <section className="rounded-xl border border-slate-200 bg-white p-5 space-y-4">
            <h2 className="text-sm font-semibold text-[#0F2747]">
              Section B: Academic Performance
            </h2>
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
              {sections.primaryAssess.map(renderField)}
            </div>
          </section>

          {/* Section C: Learning Activity */}
          <section className="rounded-xl border border-slate-200 bg-white p-5 space-y-4">
            <div className="space-y-2">
              <h2 className="text-sm font-semibold text-[#0F2747]">
                Section C: Learning Activity
              </h2>
              <div className="flex items-start gap-2 rounded-lg border border-amber-200 bg-amber-50 px-3 py-2 text-xs text-amber-900">
                <AlertTriangle className="h-4 w-4 shrink-0 mt-0.5" />
                <span>
                  Enter online course platform activity only — <strong>not</strong> classroom attendance. Leaving these blank is allowed, but predictions made with missing activity details are flagged as incomplete.
                </span>
              </div>
            </div>
            <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
              {sections.primaryVle.map(renderField)}
            </div>
          </section>

          {/* Expandable Advanced Details */}
          <section className="rounded-xl border border-slate-200 bg-white overflow-hidden">
            <button
              type="button"
              onClick={() => setShowAdvanced((v) => !v)}
              className="w-full flex items-center justify-between px-5 py-4 text-left hover:bg-slate-50 transition-colors"
            >
              <div>
                <div className="text-sm font-semibold text-[#0F2747]">
                  Advanced Details (Optional · {advancedCount} fields)
                </div>
                <p className="text-xs text-slate-500 mt-0.5">
                  Expand to enter additional background, grading, timing, or online activity details when available.
                </p>
              </div>
              {showAdvanced ? (
                <ChevronUp className="h-5 w-5 text-slate-500 shrink-0" />
              ) : (
                <ChevronDown className="h-5 w-5 text-slate-500 shrink-0" />
              )}
            </button>

            {showAdvanced && (
              <div className="border-t border-slate-200 p-5 space-y-6 bg-slate-50/40">
                <div className="space-y-3">
                  <h3 className="text-xs font-semibold uppercase tracking-wide text-slate-500">
                    Additional Student Information
                  </h3>
                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                    {sections.advBg.map(renderField)}
                  </div>
                </div>
                <div className="space-y-3">
                  <h3 className="text-xs font-semibold uppercase tracking-wide text-slate-500">
                    Additional Assessment Details
                  </h3>
                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                    {sections.advAssess.map(renderField)}
                  </div>
                </div>
                <div className="space-y-3">
                  <h3 className="text-xs font-semibold uppercase tracking-wide text-slate-500">
                    Additional Online Learning Activity
                  </h3>
                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                    {sections.advVle.map(renderField)}
                  </div>
                </div>
              </div>
            )}
          </section>

          {/* Prominent Actions */}
          <div className="flex flex-col-reverse sm:flex-row sm:items-center sm:justify-end gap-3 pt-1">
            <button
              type="button"
              onClick={resetForm}
              disabled={submitting}
              className="inline-flex items-center justify-center gap-2 rounded-lg border border-slate-300 bg-white px-4 py-2.5 text-sm font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-50"
            >
              <RotateCcw className="h-4 w-4" />
              Reset Form
            </button>
            <button
              type="submit"
              disabled={submitting || !modelInfo}
              className="inline-flex items-center justify-center gap-2 rounded-lg bg-[#0F2747] px-6 py-3 text-sm font-semibold text-white shadow-sm hover:bg-[#1E3A5F] disabled:opacity-60"
            >
              {submitting && <Loader2 className="h-4 w-4 animate-spin" />}
              {submitting ? "Calculating Prediction..." : "Predict Academic Risk"}
            </button>
          </div>
        </form>

        {/* Simplified Results Panel */}
        <aside>
          <div className="rounded-xl border border-slate-200 bg-white p-5 xl:sticky xl:top-6 space-y-4">
            <h2 className="text-base font-semibold text-[#0F2747]">Prediction Results</h2>

            {!result ? (
              <div className="rounded-lg border border-dashed border-slate-300 bg-slate-50 p-6 text-center text-xs text-slate-500 space-y-2">
                <p>
                  Fill in the required fields and select <strong>Predict Academic Risk</strong> to review the student&apos;s Day {checkpoint} estimate.
                </p>
              </div>
            ) : (
              <div className="space-y-4">
                <div className="flex items-center justify-between border-b border-slate-100 pb-3">
                  <div>
                    <div className="text-[11px] uppercase tracking-wide text-slate-500">Student ID</div>
                    <div className="font-mono text-sm font-semibold text-slate-900">
                      {result.student_reference}
                    </div>
                  </div>
                  <span className="rounded-md bg-slate-100 px-2.5 py-1 text-xs font-medium text-slate-700">
                    Day {result.checkpoint_day}
                  </span>
                </div>

                {/* Risk Status & Risk Score */}
                <div
                  className={`rounded-lg border p-4 ${
                    result.risk_status === "At Risk"
                      ? "border-red-200 bg-red-50"
                      : "border-emerald-200 bg-emerald-50"
                  }`}
                >
                  <div className="flex items-center gap-1.5 text-xs font-medium text-slate-700">
                    {result.risk_status === "At Risk" ? (
                      <ShieldAlert className="h-4 w-4 text-red-700" />
                    ) : (
                      <CheckCircle2 className="h-4 w-4 text-emerald-700" />
                    )}
                    Academic Risk Status
                  </div>
                  <div
                    className={`mt-1 text-2xl font-bold ${
                      result.risk_status === "At Risk" ? "text-red-800" : "text-emerald-800"
                    }`}
                  >
                    {result.risk_status}
                  </div>
                  <div className="mt-2 pt-2 border-t border-black/10 text-xs text-slate-800">
                    Risk Score:{" "}
                    <strong className="tabular-nums text-sm">
                      {(result.risk_score * 100).toFixed(1)}%
                    </strong>
                    <div className="text-[11px] text-slate-600 mt-0.5">
                      Uncalibrated estimate — not a guaranteed probability of failure.
                    </div>
                  </div>
                </div>

                {/* Predicted Academic Outcome */}
                <div className="rounded-lg border border-slate-200 bg-slate-50 p-4 space-y-2">
                  <div className="text-xs font-medium text-slate-500">
                    Predicted Academic Outcome
                  </div>
                  <div className="text-lg font-semibold text-[#0F2747]">
                    {result.predicted_outcome}
                  </div>
                  <div className="h-40 w-full">
                    <ResponsiveContainer width="100%" height="100%">
                      <BarChart data={chartData} margin={{ top: 8, right: 8, left: -22, bottom: 0 }}>
                        <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" />
                        <XAxis dataKey="name" tick={{ fontSize: 11, fill: "#334155" }} />
                        <YAxis domain={[0, 100]} tick={{ fontSize: 10, fill: "#64748B" }} unit="%" />
                        <Tooltip formatter={(v: number) => [`${v}%`, "Estimated score"]} />
                        <Bar dataKey="score" radius={[4, 4, 0, 0]}>
                          {chartData.map((entry) => (
                            <Cell key={entry.name} fill={OUTCOME_COLORS[entry.name] || "#1D4ED8"} />
                          ))}
                        </Bar>
                      </BarChart>
                    </ResponsiveContainer>
                  </div>
                </div>

                {/* Data Completeness Warning */}
                {completenessMeta && (
                  <div className={`rounded-lg border p-3.5 text-xs space-y-1 ${completenessMeta.style}`}>
                    <div className="font-semibold flex items-center gap-1.5">
                      {result.data_completeness !== "complete_oulad" && (
                        <AlertTriangle className="h-3.5 w-3.5 shrink-0" />
                      )}
                      Data Completeness: {completenessMeta.label}
                    </div>
                    <p className="text-[11px] leading-snug">{completenessMeta.note}</p>
                    {result.warnings.length > 0 && (
                      <ul className="list-disc pl-4 pt-1 text-[11px] space-y-0.5">
                        {result.warnings.map((w, i) => (
                          <li key={i}>{w}</li>
                        ))}
                      </ul>
                    )}
                  </div>
                )}

                <p className="text-[11px] leading-snug text-slate-500">
                  Use this estimate as a prompt for supportive guidance, not as a final academic decision.
                </p>
              </div>
            )}
          </div>
        </aside>
      </div>
    </div>
  );
}
