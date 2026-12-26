import { useEffect, useMemo, useRef, useState, type DragEvent } from "react";
import {
  AlertTriangle,
  CheckCircle2,
  Download,
  FileSpreadsheet,
  Info,
  Trash2,
  UploadCloud,
  XCircle,
} from "lucide-react";
import { ErrorBanner } from "../../components/common/ErrorBanner";
import { LoadingState } from "../../components/common/LoadingState";
import {
  MAX_UPLOAD_BYTES,
  SEMESTER_LEVEL_TEMPLATE_CONTRACT,
  SUBJECT_LEVEL_TEMPLATE_CONTRACT,
  type ValidationSeverity,
  type WorkbookValidationReport,
} from "../../demo/engineeringTemplateContracts";
import { inspectXlsxFile } from "../../demo/xlsxInspector";

type ReportTab = "overview" | "issues" | "preview";

function formatFileSize(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
}

const SEVERITY_BADGE: Record<ValidationSeverity, string> = {
  error: "border-red-200 bg-red-50 text-red-700",
  warning: "border-amber-200 bg-amber-50 text-amber-800",
  info: "border-blue-200 bg-blue-50 text-blue-700",
};

export function EngineeringUploadPage() {
  const inputRef = useRef<HTMLInputElement | null>(null);
  const [dragging, setDragging] = useState(false);
  const [busy, setBusy] = useState(false);
  const [uiError, setUiError] = useState<string | null>(null);
  const [report, setReport] = useState<WorkbookValidationReport | null>(null);
  const [activeTab, setActiveTab] = useState<ReportTab>("overview");
  const [severityFilter, setSeverityFilter] = useState<"all" | ValidationSeverity>("all");
  const [previewSheetName, setPreviewSheetName] = useState<string>("");

  // Release temporary references cleanly on unmount
  useEffect(() => {
    return () => {
      if (inputRef.current) {
        inputRef.current.value = "";
      }
    };
  }, []);

  const dataSheets = useMemo(
    () => (report ? report.sheet_summaries.filter((s) => s.present && s.is_data_sheet) : []),
    [report]
  );

  // Pick a sensible default preview sheet when a report loads
  useEffect(() => {
    if (!report) {
      setPreviewSheetName("");
      return;
    }
    const withRows = dataSheets.find((s) => s.data_row_count > 0);
    setPreviewSheetName(withRows?.sheet_name ?? dataSheets[0]?.sheet_name ?? "");
    if (report.counts.blocking_errors > 0 || report.counts.warnings > 0) {
      setActiveTab("issues");
    } else {
      setActiveTab("overview");
    }
  }, [report, dataSheets]);

  const filteredIssues = useMemo(() => {
    if (!report) return [];
    if (severityFilter === "all") return report.issues;
    return report.issues.filter((i) => i.severity === severityFilter);
  }, [report, severityFilter]);

  const selectedPreviewSheet = useMemo(
    () => dataSheets.find((s) => s.sheet_name === previewSheetName) ?? null,
    [dataSheets, previewSheetName]
  );

  const handleFile = async (file: File) => {
    setUiError(null);
    setReport(null);

    if (!/\.xlsx$/i.test(file.name)) {
      setUiError(`Unsupported file '${file.name}'. Please upload an .xlsx Excel workbook.`);
      return;
    }
    if (file.size > MAX_UPLOAD_BYTES) {
      setUiError(
        `File '${file.name}' (${formatFileSize(file.size)}) exceeds the 15 MB upload limit.`
      );
      return;
    }

    setBusy(true);
    try {
      const parsed = await inspectXlsxFile(file);
      setReport(parsed);
    } catch {
      setUiError(
        "Unable to inspect this workbook in the browser. Verify the file is a valid, uncorrupted .xlsx archive."
      );
    } finally {
      setBusy(false);
    }
  };

  const handleDrop = (e: DragEvent<HTMLDivElement>) => {
    e.preventDefault();
    setDragging(false);
    if (busy) return;
    const dropped = e.dataTransfer.files?.[0];
    if (dropped) {
      void handleFile(dropped);
    }
  };

  const handleClearFile = () => {
    setReport(null);
    setUiError(null);
    setSeverityFilter("all");
    setPreviewSheetName("");
    setActiveTab("overview");
    if (inputRef.current) {
      inputRef.current.value = "";
    }
  };

  return (
    <div className="space-y-5">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-start sm:justify-between gap-3">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-[#0F2747]">Excel Data Upload</h1>
          <p className="text-sm text-slate-600 mt-0.5">
            Validate approved <span className="font-medium">v0.3.1</span> academic workbooks before institutional import. Files are inspected locally in your browser and are not uploaded or saved to a database.
          </p>
        </div>
      </div>

      {/* Approved Template Downloads */}
      <div className="rounded-lg border border-slate-200 bg-white p-4">
        <h2 className="text-sm font-semibold text-[#0F2747]">Approved v0.3.1 Templates</h2>
        <p className="text-xs text-slate-500 mt-0.5">
          Download an official blank workbook, populate your records without altering sheet names or header rows, and select it below for validation preview.
        </p>
        <div className="mt-3 grid grid-cols-1 md:grid-cols-2 gap-3">
          {[SUBJECT_LEVEL_TEMPLATE_CONTRACT, SEMESTER_LEVEL_TEMPLATE_CONTRACT].map((tpl) => (
            <div
              key={tpl.scope}
              className="flex items-center justify-between gap-3 rounded-md border border-slate-200 bg-slate-50/60 px-3.5 py-2.5"
            >
              <div className="min-w-0">
                <div className="flex items-center gap-2 text-xs font-semibold text-slate-800">
                  <FileSpreadsheet className="h-4 w-4 text-[#0F2747] shrink-0" />
                  <span className="truncate">{tpl.displayName}</span>
                </div>
                <div className="text-[11px] text-slate-500 mt-0.5">
                  Schema v{tpl.schemaVersion} · {tpl.sheets.filter((s) => s.isDataSheet).length} data sheets
                </div>
              </div>
              <a
                href={tpl.downloadPath}
                download={tpl.downloadFilename}
                className="inline-flex items-center gap-1.5 rounded-md border border-slate-200 bg-white px-2.5 py-1.5 text-xs font-medium text-[#0F2747] hover:bg-slate-50 shrink-0"
              >
                <Download className="h-3.5 w-3.5" />
                Download
              </a>
            </div>
          ))}
        </div>
      </div>

      {/* Error Banner */}
      {uiError && <ErrorBanner message={uiError} onDismiss={() => setUiError(null)} />}

      {/* Dropzone */}
      <div className="rounded-lg border border-slate-200 bg-white p-5">
        <div
          onDragOver={(e) => {
            e.preventDefault();
            if (!busy) setDragging(true);
          }}
          onDragLeave={() => setDragging(false)}
          onDrop={handleDrop}
          onClick={() => !busy && inputRef.current?.click()}
          role="button"
          tabIndex={0}
          onKeyDown={(e) => {
            if (!busy && (e.key === "Enter" || e.key === " ")) {
              e.preventDefault();
              inputRef.current?.click();
            }
          }}
          className={`flex cursor-pointer flex-col items-center justify-center rounded-lg border-2 border-dashed px-6 py-9 text-center transition-colors ${
            dragging
              ? "border-[#0F2747] bg-slate-100"
              : "border-slate-300 bg-slate-50/70 hover:border-slate-400 hover:bg-slate-50"
          } ${busy ? "pointer-events-none opacity-60" : ""}`}
        >
          <input
            ref={inputRef}
            type="file"
            accept=".xlsx"
            aria-label="Select Excel workbook"
            className="hidden"
            onChange={(e) => {
              const f = e.target.files?.[0];
              if (f) void handleFile(f);
              e.target.value = "";
            }}
          />
          <div className="mb-3 flex h-11 w-11 items-center justify-center rounded-full bg-slate-200/80 text-[#0F2747]">
            <UploadCloud className="h-5 w-5" />
          </div>
          <p className="text-sm font-semibold text-slate-800">
            {report ? "Drop a replacement .xlsx workbook, or click to browse" : "Drag and drop your .xlsx workbook here, or click to browse"}
          </p>
          <p className="mt-1 text-xs text-slate-500">
            Accepts <span className="font-mono font-medium text-slate-700">.xlsx</span> only · Maximum file size 15 MB · Local browser preview only
          </p>
        </div>
      </div>

      {/* Busy state */}
      {busy && <LoadingState message="Inspecting workbook sheets, headers, and row records..." />}

      {/* Validation Preview Report */}
      {!busy && report && (
        <div className="rounded-lg border border-slate-200 bg-white overflow-hidden">
          {/* Status Header */}
          <div
            className={`px-5 py-4 border-b flex flex-wrap items-start justify-between gap-3 ${
              report.counts.blocking_errors > 0
                ? "border-red-200 bg-red-50/60"
                : report.counts.warnings > 0
                ? "border-amber-200 bg-amber-50/60"
                : "border-emerald-200 bg-emerald-50/60"
            }`}
          >
            <div className="flex items-start gap-3">
              {report.counts.blocking_errors > 0 ? (
                <XCircle className="h-5 w-5 text-red-600 shrink-0 mt-0.5" />
              ) : report.counts.warnings > 0 ? (
                <AlertTriangle className="h-5 w-5 text-amber-600 shrink-0 mt-0.5" />
              ) : (
                <CheckCircle2 className="h-5 w-5 text-emerald-600 shrink-0 mt-0.5" />
              )}
              <div>
                <h2 className="text-sm font-semibold text-slate-900">
                  {report.filename}
                  <span className="ml-2 font-normal text-xs text-slate-600">
                    ({formatFileSize(report.file_size_bytes)})
                  </span>
                </h2>
                <p className="text-xs text-slate-700 mt-0.5">
                  Detected Template: <strong>{report.detected_template_name}</strong>
                  {" · "}
                  Sheets found: {report.sheet_names.length}
                  {report.template_version_cell ? ` · Metadata version: ${report.template_version_cell}` : ""}
                </p>
              </div>
            </div>
            <button
              type="button"
              onClick={handleClearFile}
              className="inline-flex items-center gap-1.5 rounded-md border border-slate-200 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
            >
              <Trash2 className="h-3.5 w-3.5" />
              Remove File
            </button>
          </div>

          {/* Non-Persisting Demonstration Notice */}
          <div className="border-b border-blue-200 bg-blue-50/70 px-5 py-2.5 flex items-start gap-2.5 text-xs text-blue-900">
            <Info className="h-4 w-4 text-blue-700 shrink-0 mt-0.5" />
            <p>
              <strong>Preview Only — Not Saved:</strong> Uploaded records are validated in-browser only and are <strong>not</strong> written to SQLite or inserted into the demonstration dataset. Institutional import and persistence require authenticated backend integration.
            </p>
          </div>

          {/* Summary Metrics */}
          <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 divide-x divide-y sm:divide-y-0 divide-slate-200 border-b border-slate-200 bg-slate-50/40 text-xs">
            {[
              { label: "Total Data Rows", value: report.counts.total_data_rows, tone: "text-slate-900" },
              { label: "Valid Rows", value: report.counts.valid_rows, tone: "text-emerald-700" },
              { label: "Invalid Rows", value: report.counts.invalid_rows, tone: "text-red-700" },
              { label: "Blocking Errors", value: report.counts.blocking_errors, tone: "text-red-700" },
              { label: "Warnings", value: report.counts.warnings, tone: "text-amber-700" },
              { label: "Info Notes", value: report.counts.info, tone: "text-blue-700" },
            ].map((m) => (
              <div key={m.label} className="px-4 py-3">
                <div className="text-[11px] text-slate-500">{m.label}</div>
                <div className={`text-lg font-semibold tabular-nums mt-0.5 ${m.tone}`}>{m.value}</div>
              </div>
            ))}
          </div>

          {/* Tabs */}
          <div className="border-b border-slate-200 px-5 flex gap-6 text-xs font-medium">
            {[
              { id: "overview" as const, label: `Sheets (${report.sheet_summaries.length})` },
              {
                id: "issues" as const,
                label: `Issues (${report.total_issue_count}${report.issues_truncated ? " capped" : ""})`,
              },
              { id: "preview" as const, label: "Data Preview" },
            ].map((t) => (
              <button
                key={t.id}
                type="button"
                onClick={() => setActiveTab(t.id)}
                className={`py-2.5 border-b-2 transition-colors ${
                  activeTab === t.id
                    ? "border-[#0F2747] text-[#0F2747]"
                    : "border-transparent text-slate-500 hover:text-slate-700"
                }`}
              >
                {t.label}
              </button>
            ))}
          </div>

          {/* Tab Content */}
          <div className="p-5">
            {activeTab === "overview" && (
              <div className="overflow-x-auto rounded-md border border-slate-200">
                <table className="w-full text-left text-xs">
                  <thead className="bg-slate-50 border-b border-slate-200 text-slate-600">
                    <tr>
                      <th className="px-4 py-2 font-medium">Worksheet</th>
                      <th className="px-3 py-2 font-medium">Type</th>
                      <th className="px-3 py-2 font-medium">Status</th>
                      <th className="px-3 py-2 font-medium">Data Rows</th>
                      <th className="px-3 py-2 font-medium">Valid / Invalid</th>
                      <th className="px-4 py-2 font-medium">Header Check</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {report.sheet_summaries.length === 0 ? (
                      <tr>
                        <td colSpan={6} className="px-4 py-6 text-center text-slate-500">
                          Workbook structure was rejected before sheet-level inspection. See the Issues tab for details.
                        </td>
                      </tr>
                    ) : (
                      report.sheet_summaries.map((s) => {
                        const headerIssue = s.missing_headers.length > 0 || s.unexpected_headers.length > 0;
                        return (
                          <tr key={s.sheet_name} className="hover:bg-slate-50/60">
                            <td className="px-4 py-2.5 font-mono text-[11px] font-medium text-slate-900">
                              {s.sheet_name}
                            </td>
                            <td className="px-3 py-2.5 text-slate-600">
                              {s.is_data_sheet ? (s.required ? "Required data" : "Optional data") : "System / meta"}
                            </td>
                            <td className="px-3 py-2.5">
                              {s.present ? (
                                <span className="inline-flex rounded-full border border-emerald-200 bg-emerald-50 px-2 py-0.5 text-[10px] font-medium text-emerald-700">
                                  Present
                                </span>
                              ) : s.required ? (
                                <span className="inline-flex rounded-full border border-red-200 bg-red-50 px-2 py-0.5 text-[10px] font-medium text-red-700">
                                  Missing
                                </span>
                              ) : (
                                <span className="inline-flex rounded-full border border-slate-200 bg-slate-100 px-2 py-0.5 text-[10px] font-medium text-slate-600">
                                  Omitted (optional)
                                </span>
                              )}
                            </td>
                            <td className="px-3 py-2.5 tabular-nums text-slate-700">
                              {s.is_data_sheet ? s.data_row_count : "—"}
                            </td>
                            <td className="px-3 py-2.5 tabular-nums text-slate-700">
                              {s.is_data_sheet ? `${s.valid_row_count} / ${s.invalid_row_count}` : "—"}
                            </td>
                            <td className="px-4 py-2.5 text-slate-600">
                              {s.expected_headers.length === 0 ? (
                                <span className="text-slate-400">Not checked</span>
                              ) : !s.present ? (
                                <span className="text-slate-400">—</span>
                              ) : headerIssue ? (
                                <span className="text-red-700">
                                  {s.missing_headers.length} missing, {s.unexpected_headers.length} unexpected
                                </span>
                              ) : (
                                <span className="text-emerald-700">Exact match ({s.expected_headers.length})</span>
                              )}
                            </td>
                          </tr>
                        );
                      })
                    )}
                  </tbody>
                </table>
              </div>
            )}

            {activeTab === "issues" && (
              <div className="space-y-3">
                <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
                  <div className="flex items-center gap-1.5">
                    {(["all", "error", "warning", "info"] as const).map((sev) => (
                      <button
                        key={sev}
                        type="button"
                        onClick={() => setSeverityFilter(sev)}
                        className={`rounded-full border px-2.5 py-1 text-[11px] font-medium capitalize transition-colors ${
                          severityFilter === sev
                            ? "border-[#0F2747] bg-[#0F2747] text-white"
                            : "border-slate-200 bg-white text-slate-600 hover:bg-slate-50"
                        }`}
                      >
                        {sev}
                      </button>
                    ))}
                  </div>
                  {report.issues_truncated && (
                    <span className="text-amber-700 text-[11px]">
                      Showing first {report.issues.length} of {report.total_issue_count} issues.
                    </span>
                  )}
                </div>

                {filteredIssues.length === 0 ? (
                  <div className="rounded-md border border-slate-200 bg-slate-50 px-4 py-6 text-center text-xs text-slate-500">
                    No issues match the selected severity filter.
                  </div>
                ) : (
                  <div className="max-h-96 overflow-auto rounded-md border border-slate-200">
                    <table className="w-full text-left text-xs">
                      <thead className="sticky top-0 bg-slate-50 border-b border-slate-200 text-slate-600">
                        <tr>
                          <th className="px-3 py-2 font-medium">Severity</th>
                          <th className="px-3 py-2 font-medium">Error Code</th>
                          <th className="px-3 py-2 font-medium">Sheet</th>
                          <th className="px-3 py-2 font-medium">Row</th>
                          <th className="px-3 py-2 font-medium">Field</th>
                          <th className="px-3 py-2 font-medium">Issue &amp; Guidance</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-slate-100">
                        {filteredIssues.map((issue, idx) => (
                          <tr key={`${issue.error_code}-${idx}`} className="align-top">
                            <td className="px-3 py-2.5 whitespace-nowrap">
                              <span className={`inline-flex rounded-full border px-2 py-0.5 text-[10px] font-medium uppercase ${SEVERITY_BADGE[issue.severity]}`}>
                                {issue.severity}
                              </span>
                            </td>
                            <td className="px-3 py-2.5 font-mono text-[10px] text-slate-700 whitespace-nowrap">
                              {issue.error_code}
                            </td>
                            <td className="px-3 py-2.5 font-mono text-[10px] text-slate-600 whitespace-nowrap">
                              {issue.sheet_name ?? "—"}
                            </td>
                            <td className="px-3 py-2.5 tabular-nums text-slate-700 whitespace-nowrap">
                              {issue.row_number ?? "—"}
                            </td>
                            <td className="px-3 py-2.5 font-mono text-[10px] text-slate-700">
                              {issue.field_path ?? "—"}
                            </td>
                            <td className="px-3 py-2.5 space-y-1">
                              <div className="text-slate-800">{issue.message}</div>
                              <div className="text-[11px] text-slate-500">
                                Correction: {issue.suggested_correction}
                              </div>
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
              </div>
            )}

            {activeTab === "preview" && (
              <div className="space-y-3">
                {dataSheets.length === 0 ? (
                  <div className="rounded-md border border-slate-200 bg-slate-50 px-4 py-6 text-center text-xs text-slate-500">
                    No recognizable data sheets available to preview.
                  </div>
                ) : (
                  <>
                    <div className="flex flex-wrap items-center gap-3 text-xs">
                      <label className="inline-flex items-center gap-2 text-slate-700">
                        <span className="font-medium">Preview sheet:</span>
                        <select
                          aria-label="Select worksheet for preview"
                          value={previewSheetName}
                          onChange={(e) => setPreviewSheetName(e.target.value)}
                          className="rounded border border-slate-200 bg-white px-2.5 py-1.5 text-xs"
                        >
                          {dataSheets.map((s) => (
                            <option key={s.sheet_name} value={s.sheet_name}>
                              {s.sheet_name} ({s.data_row_count} rows)
                            </option>
                          ))}
                        </select>
                      </label>
                      {selectedPreviewSheet && selectedPreviewSheet.data_row_count > selectedPreviewSheet.preview_rows.length && (
                        <span className="text-slate-500">
                          Showing first {selectedPreviewSheet.preview_rows.length} of {selectedPreviewSheet.data_row_count} rows.
                        </span>
                      )}
                    </div>

                    {selectedPreviewSheet && selectedPreviewSheet.preview_rows.length === 0 ? (
                      <div className="rounded-md border border-slate-200 bg-slate-50 px-4 py-6 text-center text-xs text-slate-500">
                        Sheet <span className="font-mono">{selectedPreviewSheet.sheet_name}</span> contains headers only (0 data rows).
                      </div>
                    ) : selectedPreviewSheet ? (
                      <div className="max-h-96 overflow-auto rounded-md border border-slate-200">
                        <table className="w-full text-left text-[11px]">
                          <thead className="sticky top-0 bg-slate-50 border-b border-slate-200 text-slate-600">
                            <tr>
                              <th className="px-3 py-2 font-medium whitespace-nowrap">Row</th>
                              {selectedPreviewSheet.expected_headers.map((h) => (
                                <th key={h} className="px-3 py-2 font-mono font-medium whitespace-nowrap">
                                  {h}
                                </th>
                              ))}
                            </tr>
                          </thead>
                          <tbody className="divide-y divide-slate-100">
                            {selectedPreviewSheet.preview_rows.map((r) => (
                              <tr key={r.excel_row} className="hover:bg-slate-50/50">
                                <td className="px-3 py-1.5 tabular-nums text-slate-500 whitespace-nowrap">
                                  {r.excel_row}
                                </td>
                                {selectedPreviewSheet.expected_headers.map((h) => {
                                  const v = r.values[h];
                                  return (
                                    <td key={h} className="px-3 py-1.5 whitespace-nowrap font-mono text-slate-800">
                                      {v === null || v === undefined ? (
                                        <span className="italic text-slate-400">blank</span>
                                      ) : (
                                        String(v)
                                      )}
                                    </td>
                                  );
                                })}
                              </tr>
                            ))}
                          </tbody>
                        </table>
                      </div>
                    ) : null}
                  </>
                )}
              </div>
            )}
          </div>
        </div>
      )}

      {/* Client vs Backend Validation Scope Notice */}
      <div className="rounded-lg border border-slate-200 bg-slate-50 p-4 text-xs text-slate-600 space-y-1.5">
        <div className="font-semibold text-[#0F2747]">Validation Scope in Frontend Preview</div>
        <p>
          <strong>Checked here (in-browser):</strong> <code>.xlsx</code> extension, 15 MB size limit, client-side ZIP expansion guard (100×), macro/external-link/embedded-object flags, formula-cell detection, exact v0.3.1 sheet &amp; header matching, forbidden PII headers, required fields, enum values, ISO/serial dates, numeric ranges (scores, credits, attendance), and duplicate keys inside the workbook.
        </p>
        <p>
          <strong>Requires backend integration (not executed here):</strong> authenticated tenant/RBAC authorization, full server-side ZIP-bomb/OOXML security scanning, regulation JSON validation &amp; SHA-256 checksum check, database UUID/composite foreign-key lookups, persisted <code>max_score</code> mismatch checks, historical batch duplicate detection, and transactional SQLite/PostgreSQL commit.
        </p>
      </div>
    </div>
  );
}

