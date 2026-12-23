import { useState } from "react";
import {
  AlertTriangle,
  ArrowRight,
  CheckCircle2,
  Loader2,
  RefreshCw,
  X,
  XCircle,
} from "lucide-react";
import type { UploadValidationResponse } from "../../types/api";

interface ValidationReportPanelProps {
  report: UploadValidationResponse;
  processing: boolean;
  revalidating: boolean;
  onProcess: (batchLabel: string) => void;
  onRevalidate: (sheetName: string | null, overrides: Record<string, string>) => void;
  onDiscard: () => void;
}

export function ValidationReportPanel({
  report,
  processing,
  revalidating,
  onProcess,
  onRevalidate,
  onDiscard,
}: ValidationReportPanelProps) {
  const [batchLabel, setBatchLabel] = useState(
    `${report.filename.replace(/\.xlsx$/i, "").replace(/_/g, " ")} (${report.total_rows} students)`
  );
  const [activeTab, setActiveTab] = useState<"issues" | "mapping" | "preview">(
    report.error_count > 0 || report.warning_count > 0 ? "issues" : "mapping"
  );
  const [overrides, setOverrides] = useState<Record<string, string>>({});
  const [selectedSheet, setSelectedSheet] = useState<string>(report.selected_sheet || "");

  const hasMappingEdits =
    Object.keys(overrides).length > 0 || (selectedSheet && selectedSheet !== report.selected_sheet);

  const previewKeys =
    report.preview_rows.length > 0
      ? ["excel_row", "student_id", "student_name", "attendance_pct", "internal_assessment_1", "internal_assessment_2", "assignment_avg", "quiz_avg", "previous_gpa"]
      : [];

  return (
    <div className="rounded-xl border border-slate-200 bg-white shadow-sm overflow-hidden">
      {/* Header Status Strip */}
      <div
        className={`flex flex-wrap items-center justify-between gap-4 px-5 py-4 border-b ${
          report.can_process
            ? report.warning_count > 0
              ? "bg-amber-50/70 border-amber-200/80"
              : "bg-emerald-50/70 border-emerald-200/80"
            : "bg-red-50/70 border-red-200/80"
        }`}
      >
        <div className="flex items-start gap-3">
          {report.can_process ? (
            report.warning_count > 0 ? (
              <AlertTriangle className="mt-0.5 h-5 w-5 shrink-0 text-amber-600" />
            ) : (
              <CheckCircle2 className="mt-0.5 h-5 w-5 shrink-0 text-emerald-600" />
            )
          ) : (
            <XCircle className="mt-0.5 h-5 w-5 shrink-0 text-red-600" />
          )}
          <div>
            <div className="flex flex-wrap items-center gap-2">
              <h3 className="text-sm font-bold text-slate-900">
                Pre-Processing Validation: {report.filename}
              </h3>
              {report.is_demo && (
                <span className="rounded-full bg-amber-100 px-2 py-0.5 text-[11px] font-semibold text-amber-800 border border-amber-200">
                  DEMO DATA
                </span>
              )}
            </div>
            <p className="mt-0.5 text-xs text-slate-700">
              {report.can_process
                ? `${report.valid_row_count} of ${report.total_rows} rows ready for prediction${
                    report.warning_count > 0 ? ` · ${report.warning_count} non-blocking warning(s)` : ""
                  }.`
                : `Blocked — ${report.error_count} error(s) across ${report.rows_with_errors} row(s) must be resolved before prediction.`}
            </p>
          </div>
        </div>

        <button
          type="button"
          onClick={onDiscard}
          className="rounded-lg p-1.5 text-slate-500 hover:bg-white/80 hover:text-slate-800"
          title="Close validation panel"
        >
          <X className="h-4 w-4" />
        </button>
      </div>

      <div className="p-5 space-y-5">
        {/* Worksheet Selector & Scale Conversion Info */}
        <div className="flex flex-wrap items-center gap-4 text-xs">
          {report.available_sheets.length > 1 && (
            <label className="inline-flex items-center gap-2 text-slate-600">
              <span className="font-medium">Worksheet:</span>
              <select
                value={selectedSheet}
                onChange={(e) => setSelectedSheet(e.target.value)}
                className="rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs text-slate-800"
              >
                {report.available_sheets.map((s) => (
                  <option key={s} value={s}>
                    {s}
                  </option>
                ))}
              </select>
            </label>
          )}
          <span className="text-slate-500">
            Schema: <code className="font-mono text-slate-700">v{report.schema_version}</code>
          </span>
          {report.scale_conversions.length > 0 && (
            <span className="rounded-lg border border-indigo-200 bg-indigo-50 px-2.5 py-1 text-indigo-800">
              <strong>Auto-scaling active:</strong> {report.scale_conversions.join(" · ")}
            </span>
          )}
        </div>

        {/* 6-Check Summary Grid */}
        <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-2 lg:grid-cols-3">
          {report.checks.map((chk) => {
            const cls =
              chk.status === "passed"
                ? "border-emerald-200/80 bg-emerald-50/40"
                : chk.status === "warning"
                ? "border-amber-200/80 bg-amber-50/40"
                : "border-red-200/80 bg-red-50/40";
            return (
              <div key={chk.rule_code} className={`flex items-start gap-2.5 rounded-lg border p-3 ${cls}`}>
                {chk.status === "passed" ? (
                  <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-emerald-600" />
                ) : chk.status === "warning" ? (
                  <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-amber-600" />
                ) : (
                  <XCircle className="mt-0.5 h-4 w-4 shrink-0 text-red-600" />
                )}
                <div className="min-w-0">
                  <div className="text-xs font-semibold text-slate-900">{chk.check_name}</div>
                  <div className="mt-0.5 text-[11px] text-slate-600 leading-snug">{chk.summary}</div>
                </div>
              </div>
            );
          })}
        </div>

        {/* Detail Tabs */}
        <div>
          <div className="flex items-center gap-1 border-b border-slate-200">
            {[
              { id: "issues" as const, label: `Issues (${report.issues.length}${report.issues_truncated ? "+" : ""})` },
              { id: "mapping" as const, label: "Column Mapping" },
              { id: "preview" as const, label: `Data Preview (${report.preview_rows.length})` },
            ].map((t) => (
              <button
                key={t.id}
                type="button"
                onClick={() => setActiveTab(t.id)}
                className={`border-b-2 px-3.5 py-2 text-xs font-semibold transition-colors ${
                  activeTab === t.id
                    ? "border-indigo-600 text-indigo-700"
                    : "border-transparent text-slate-500 hover:text-slate-800"
                }`}
              >
                {t.label}
              </button>
            ))}
          </div>

          <div className="mt-3">
            {activeTab === "issues" && (
              report.issues.length === 0 ? (
                <div className="rounded-lg border border-emerald-200/70 bg-emerald-50/40 py-6 text-center text-xs font-medium text-emerald-800">
                  No validation errors or warnings found. Dataset is clean.
                </div>
              ) : (
                <div className="max-h-72 overflow-auto rounded-lg border border-slate-200">
                  <table className="w-full text-left text-xs">
                    <thead className="sticky top-0 bg-slate-50 text-slate-600 border-b border-slate-200">
                      <tr>
                        <th className="px-3 py-2 font-semibold">Severity</th>
                        <th className="px-3 py-2 font-semibold">Rule</th>
                        <th className="px-3 py-2 font-semibold">Row</th>
                        <th className="px-3 py-2 font-semibold">Column</th>
                        <th className="px-3 py-2 font-semibold">Value</th>
                        <th className="px-3 py-2 font-semibold">Detail</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100">
                      {report.issues.map((issue, idx) => (
                        <tr key={idx} className={issue.severity === "error" ? "bg-red-50/30" : "bg-amber-50/20"}>
                          <td className="px-3 py-2">
                            <span
                              className={`inline-flex rounded-full px-2 py-0.5 text-[10px] font-semibold uppercase ${
                                issue.severity === "error"
                                  ? "bg-red-100 text-red-800"
                                  : "bg-amber-100 text-amber-800"
                              }`}
                            >
                              {issue.severity}
                            </span>
                          </td>
                          <td className="px-3 py-2 font-mono text-[11px] text-slate-600">{issue.rule}</td>
                          <td className="px-3 py-2 tabular-nums text-slate-700">{issue.row ?? "—"}</td>
                          <td className="px-3 py-2 font-mono text-[11px] text-slate-700">{issue.column ?? "—"}</td>
                          <td className="px-3 py-2 font-mono text-[11px] text-slate-600">{issue.value ?? "—"}</td>
                          <td className="px-3 py-2 text-slate-700">{issue.message}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )
            )}

            {activeTab === "mapping" && (
              <div className="space-y-3">
                <div className="max-h-72 overflow-auto rounded-lg border border-slate-200">
                  <table className="w-full text-left text-xs">
                    <thead className="sticky top-0 bg-slate-50 text-slate-600 border-b border-slate-200">
                      <tr>
                        <th className="px-3 py-2 font-semibold">Schema Field</th>
                        <th className="px-3 py-2 font-semibold">Required</th>
                        <th className="px-3 py-2 font-semibold">Expected Range</th>
                        <th className="px-3 py-2 font-semibold">Matched Excel Header</th>
                        <th className="px-3 py-2 font-semibold">Match</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100">
                      {report.column_mappings.map((m) => (
                        <tr key={m.canonical_name}>
                          <td className="px-3 py-2">
                            <div className="font-medium text-slate-900">{m.display_name}</div>
                            <div className="font-mono text-[10px] text-slate-400">{m.canonical_name}</div>
                          </td>
                          <td className="px-3 py-2">
                            {m.required ? (
                              <span className="rounded bg-slate-100 px-1.5 py-0.5 text-[10px] font-semibold text-slate-700">
                                Required
                              </span>
                            ) : (
                              <span className="text-slate-400">Optional</span>
                            )}
                          </td>
                          <td className="px-3 py-2 tabular-nums text-slate-600">
                            {m.raw_range || "—"}
                            {m.scale_conversion && (
                              <div className="text-[10px] text-indigo-600">→ {m.scale_conversion.split("→")[1]}</div>
                            )}
                          </td>
                          <td className="px-3 py-2">
                            {report.available_headers.length > 0 ? (
                              <select
                                value={overrides[m.canonical_name] ?? m.matched_header ?? ""}
                                onChange={(e) => {
                                  const next = { ...overrides };
                                  if (!e.target.value) delete next[m.canonical_name];
                                  else next[m.canonical_name] = e.target.value;
                                  setOverrides(next);
                                }}
                                className="w-full max-w-[200px] rounded border border-slate-300 bg-white px-2 py-1 text-xs text-slate-800"
                              >
                                <option value="">— Unmapped —</option>
                                {report.available_headers.map((h) => (
                                  <option key={h} value={h}>
                                    {h}
                                  </option>
                                ))}
                              </select>
                            ) : (
                              <span className="text-slate-400">—</span>
                            )}
                          </td>
                          <td className="px-3 py-2">
                            <span
                              className={`inline-flex rounded-full px-2 py-0.5 text-[10px] font-semibold ${
                                m.match_type === "exact"
                                  ? "bg-emerald-50 text-emerald-700"
                                  : m.match_type === "alias" || m.match_type === "override"
                                  ? "bg-indigo-50 text-indigo-700"
                                  : m.required
                                  ? "bg-red-50 text-red-700"
                                  : "bg-slate-100 text-slate-500"
                              }`}
                            >
                              {m.match_type}
                            </span>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
                {report.extra_columns.length > 0 && (
                  <p className="text-[11px] text-slate-500">
                    Unmapped extra columns ignored by model: <span className="font-mono">{report.extra_columns.join(", ")}</span>
                  </p>
                )}
              </div>
            )}

            {activeTab === "preview" && (
              <div className="max-h-72 overflow-auto rounded-lg border border-slate-200">
                <table className="w-full text-left text-xs">
                  <thead className="sticky top-0 bg-slate-50 text-slate-600 border-b border-slate-200">
                    <tr>
                      {previewKeys.map((k) => (
                        <th key={k} className="whitespace-nowrap px-3 py-2 font-semibold">
                          {k.replace(/_/g, " ")}
                        </th>
                      ))}
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100 tabular-nums">
                    {report.preview_rows.map((row, idx) => (
                      <tr
                        key={idx}
                        className={
                          row.has_error
                            ? "bg-red-50/50"
                            : row.has_warning
                            ? "bg-amber-50/40"
                            : ""
                        }
                      >
                        {previewKeys.map((k) => (
                          <td key={k} className="whitespace-nowrap px-3 py-1.5 text-slate-700">
                            {row[k] === null || row[k] === undefined ? (
                              <span className="italic text-slate-400">blank</span>
                            ) : (
                              String(row[k])
                            )}
                          </td>
                        ))}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        </div>

        {/* Action Footer */}
        <div className="flex flex-wrap items-center justify-between gap-3 border-t border-slate-200 pt-4">
          <div className="flex flex-1 flex-wrap items-center gap-2 min-w-[240px]">
            <input
              type="text"
              value={batchLabel}
              onChange={(e) => setBatchLabel(e.target.value)}
              placeholder="Cohort / batch label..."
              disabled={!report.can_process || processing}
              className="w-full max-w-xs rounded-lg border border-slate-300 bg-white px-3 py-2 text-xs text-slate-900 placeholder:text-slate-400 focus:border-indigo-500 focus:outline-none focus:ring-1 focus:ring-indigo-500 disabled:bg-slate-100"
            />
            {hasMappingEdits && (
              <button
                type="button"
                disabled={revalidating}
                onClick={() => onRevalidate(selectedSheet || null, overrides)}
                className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 bg-white px-3 py-2 text-xs font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-50"
              >
                {revalidating ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <RefreshCw className="h-3.5 w-3.5" />}
                Re-Validate Mapping
              </button>
            )}
          </div>

          <button
            type="button"
            disabled={!report.can_process || processing}
            onClick={() => onProcess(batchLabel)}
            className="inline-flex items-center gap-2 rounded-lg bg-indigo-600 px-4 py-2 text-xs font-semibold text-white shadow-sm hover:bg-indigo-700 disabled:cursor-not-allowed disabled:bg-slate-300"
          >
            {processing ? (
              <>
                <Loader2 className="h-4 w-4 animate-spin" />
                Running ML + SHAP...
              </>
            ) : (
              <>
                Run Risk Prediction &amp; SHAP
                <ArrowRight className="h-4 w-4" />
              </>
            )}
          </button>
        </div>
      </div>
    </div>
  );
}

