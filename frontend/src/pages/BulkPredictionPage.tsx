import { useMemo, useRef, useState, type DragEvent } from "react";
import {
  AlertCircle,
  AlertTriangle,
  ArrowUpDown,
  CheckCircle2,
  Download,
  FileSpreadsheet,
  Loader2,
  Search,
  Trash2,
  UploadCloud,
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
  BulkPredictionResponse,
  BulkValidationResponse,
  CheckpointDay,
} from "../types/oulad";

const CHECKPOINTS: CheckpointDay[] = [28, 60, 90, 120];
const PAGE_SIZE = 15;
const OUTCOME_COLORS: Record<string, string> = {
  Distinction: "#15803D",
  Pass: "#1D4ED8",
  Fail: "#B45309",
  Withdrawn: "#B91C1C",
};

function formatBytes(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
}

function completenessLabel(code: string): string {
  if (code === "complete_oulad") return "Complete";
  if (code === "partial_core_oulad") return "Partial";
  return "Incomplete (No Activity)";
}

export function BulkPredictionPage() {
  const inputRef = useRef<HTMLInputElement | null>(null);
  const [file, setFile] = useState<File | null>(null);
  const [dragging, setDragging] = useState(false);
  const [checkpoint, setCheckpoint] = useState<CheckpointDay>(60);
  const [validating, setValidating] = useState(false);
  const [predicting, setPredicting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [validation, setValidation] = useState<BulkValidationResponse | null>(null);
  const [confirmed, setConfirmed] = useState(false);
  const [batchResult, setBatchResult] = useState<BulkPredictionResponse | null>(null);

  const [search, setSearch] = useState("");
  const [riskFilter, setRiskFilter] = useState<string>("all");
  const [outcomeFilter, setOutcomeFilter] = useState<string>("all");
  const [sortBy, setSortBy] = useState<"row" | "risk_score" | "student_reference">("row");
  const [sortDir, setSortDir] = useState<"asc" | "desc">("asc");
  const [page, setPage] = useState(1);

  const pickFile = (selected: File | null) => {
    setError(null);
    setValidation(null);
    setBatchResult(null);
    setConfirmed(false);
    if (!selected) {
      setFile(null);
      return;
    }
    const ext = selected.name.toLowerCase().split(".").pop();
    if (ext !== "xlsx" && ext !== "csv") {
      setError("Please upload an .xlsx or .csv file.");
      return;
    }
    setFile(selected);
  };

  const onDrop = (e: DragEvent<HTMLDivElement>) => {
    e.preventDefault();
    setDragging(false);
    pickFile(e.dataTransfer.files?.[0] ?? null);
  };

  const handleCheckpointChange = (day: CheckpointDay) => {
    setCheckpoint(day);
    setValidation(null);
    setConfirmed(false);
    setBatchResult(null);
  };

  const handleValidate = async () => {
    if (!file || validating) return;
    setError(null);
    setBatchResult(null);
    setConfirmed(false);
    setValidating(true);
    try {
      const res = await ouladApi.validateBulkFile(file, checkpoint);
      setValidation(res);
    } catch (err) {
      setError(err instanceof OuladApiError ? err.message : "Could not validate spreadsheet.");
    } finally {
      setValidating(false);
    }
  };

  const handleRunBulkPrediction = async () => {
    if (!file || !validation || validation.valid_rows_count === 0 || !confirmed || predicting) return;
    setError(null);
    setPredicting(true);
    try {
      const res = await ouladApi.predictBulkFile(file, checkpoint);
      setBatchResult(res);
      setPage(1);
    } catch (err) {
      setError(err instanceof OuladApiError ? err.message : "Could not complete bulk prediction.");
    } finally {
      setPredicting(false);
    }
  };

  const filteredRows = useMemo(() => {
    if (!batchResult) return [];
    const q = search.trim().toLowerCase();
    const list = batchResult.results.filter((r) => {
      if (riskFilter !== "all" && r.risk_status !== riskFilter) return false;
      if (outcomeFilter !== "all" && r.predicted_outcome !== outcomeFilter) return false;
      if (q && !r.student_reference.toLowerCase().includes(q)) return false;
      return true;
    });
    list.sort((a, b) => {
      let cmp = 0;
      if (sortBy === "row") cmp = (a.excel_row ?? 0) - (b.excel_row ?? 0);
      else if (sortBy === "risk_score") cmp = a.risk_score - b.risk_score;
      else cmp = a.student_reference.localeCompare(b.student_reference);
      return sortDir === "asc" ? cmp : -cmp;
    });
    return list;
  }, [batchResult, search, riskFilter, outcomeFilter, sortBy, sortDir]);

  const totalPages = Math.max(1, Math.ceil(filteredRows.length / PAGE_SIZE));
  const pagedRows = filteredRows.slice((page - 1) * PAGE_SIZE, page * PAGE_SIZE);

  const toggleSort = (col: "row" | "risk_score" | "student_reference") => {
    if (sortBy === col) setSortDir((d) => (d === "asc" ? "desc" : "asc"));
    else {
      setSortBy(col);
      setSortDir(col === "risk_score" ? "desc" : "asc");
    }
  };

  const outcomeChart = batchResult
    ? (["Distinction", "Pass", "Fail", "Withdrawn"] as const).map((k) => ({
        name: k,
        count: batchResult.outcome_distribution[k] ?? 0,
      }))
    : [];

  return (
    <div className="space-y-6">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-[#0F2747]">
            Bulk Excel Upload
          </h1>
          <p className="mt-1 text-sm text-slate-600">
            Download the template, enter multiple students, check for errors, generate results, and download your report.
          </p>
        </div>
        <a
          href={ouladApi.templateUrl()}
          download
          className="inline-flex items-center justify-center gap-2 rounded-lg bg-[#0F2747] px-4 py-2.5 text-sm font-medium text-white hover:bg-[#1E3A5F] transition-colors shrink-0"
        >
          <Download className="h-4 w-4" />
          Download Excel Template
        </a>
      </div>

      {error && (
        <div className="flex items-start gap-2.5 rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-800">
          <AlertCircle className="h-4 w-4 mt-0.5 shrink-0" />
          <span>{error}</span>
        </div>
      )}

      {/* Upload & Checkpoint */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
        <div className="lg:col-span-2 rounded-xl border border-slate-200 bg-white p-5 space-y-4">
          <div className="flex items-center justify-between">
            <h2 className="text-sm font-semibold text-[#0F2747]">
              Step 1: Upload Spreadsheet
            </h2>
            <span className="text-[11px] text-slate-500">
              .xlsx or .csv · Max 10 MB / 5,000 rows
            </span>
          </div>

          {!file ? (
            <div
              onDragOver={(e) => {
                e.preventDefault();
                setDragging(true);
              }}
              onDragLeave={() => setDragging(false)}
              onDrop={onDrop}
              onClick={() => inputRef.current?.click()}
              className={`cursor-pointer rounded-xl border-2 border-dashed p-8 text-center transition-colors ${
                dragging
                  ? "border-blue-600 bg-blue-50/60"
                  : "border-slate-300 bg-slate-50 hover:border-slate-400"
              }`}
            >
              <UploadCloud className="mx-auto h-9 w-9 text-slate-400" />
              <div className="mt-2 text-sm font-medium text-slate-800">
                Drag and drop your spreadsheet here
              </div>
              <div className="mt-1 text-xs text-slate-500">or click to browse your files</div>
              <input
                ref={inputRef}
                type="file"
                accept=".xlsx,.csv"
                className="hidden"
                onChange={(e) => pickFile(e.target.files?.[0] ?? null)}
              />
            </div>
          ) : (
            <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3 rounded-lg border border-slate-200 bg-slate-50 px-4 py-3.5">
              <div className="flex items-center gap-3 min-w-0">
                <FileSpreadsheet className="h-8 w-8 text-[#1E3A5F] shrink-0" />
                <div className="min-w-0">
                  <div className="truncate text-sm font-medium text-slate-900">{file.name}</div>
                  <div className="text-xs text-slate-500">
                    {formatBytes(file.size)}
                    {validation ? ` · ${validation.total_rows} row(s) detected` : ""}
                  </div>
                </div>
              </div>
              <button
                type="button"
                onClick={() => pickFile(null)}
                className="inline-flex items-center gap-1.5 rounded-md border border-slate-300 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-100"
              >
                <Trash2 className="h-3.5 w-3.5" />
                Replace File
              </button>
            </div>
          )}
        </div>

        <div className="rounded-xl border border-slate-200 bg-white p-5 space-y-4">
          <h2 className="text-sm font-semibold text-[#0F2747]">
            Step 2: Choose Checkpoint & Validate
          </h2>
          <div className="grid grid-cols-2 gap-2">
            {CHECKPOINTS.map((d) => (
              <button
                key={d}
                type="button"
                onClick={() => handleCheckpointChange(d)}
                className={`rounded-lg border px-3 py-2 text-sm font-medium transition-colors ${
                  checkpoint === d
                    ? "border-[#0F2747] bg-[#EEF3F8] text-[#0F2747]"
                    : "border-slate-200 text-slate-600 hover:bg-slate-50"
                }`}
              >
                Day {d}
              </button>
            ))}
          </div>
          <p className="text-[11px] text-slate-500">
            Applies to every student row in this upload.
          </p>
          <button
            type="button"
            disabled={!file || validating}
            onClick={handleValidate}
            className="w-full inline-flex items-center justify-center gap-2 rounded-lg bg-blue-700 px-4 py-2.5 text-sm font-medium text-white hover:bg-blue-800 disabled:opacity-50"
          >
            {validating && <Loader2 className="h-4 w-4 animate-spin" />}
            {validating ? "Checking Spreadsheet..." : "Check File for Errors"}
          </button>
        </div>
      </div>

      {/* Validation Results */}
      {validation && (
        <section className="rounded-xl border border-slate-200 bg-white p-5 space-y-4">
          <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-2">
            <div>
              <h2 className="text-base font-semibold text-[#0F2747]">
                Step 3: File Check Summary
              </h2>
              <p className="text-xs text-slate-500">
                Sheet: {validation.sheet_name} · Checkpoint: Day {validation.checkpoint_day}
              </p>
            </div>
            <a
              href={ouladApi.validationReportUrl(validation.validation_id)}
              download
              className="inline-flex items-center gap-2 rounded-lg border border-slate-300 bg-white px-3.5 py-2 text-xs font-medium text-slate-700 hover:bg-slate-50"
            >
              <Download className="h-3.5 w-3.5" />
              Download Error Report
            </a>
          </div>

          <div className="grid grid-cols-2 lg:grid-cols-4 gap-3">
            <div className="rounded-lg border border-slate-200 bg-slate-50 p-3">
              <div className="text-[11px] text-slate-500">Total Rows</div>
              <div className="text-xl font-semibold tabular-nums text-[#0F2747]">{validation.total_rows}</div>
            </div>
            <div className="rounded-lg border border-emerald-200 bg-emerald-50 p-3">
              <div className="text-[11px] text-emerald-700">Valid Rows</div>
              <div className="text-xl font-semibold tabular-nums text-emerald-800">{validation.valid_rows_count}</div>
            </div>
            <div className="rounded-lg border border-red-200 bg-red-50 p-3">
              <div className="text-[11px] text-red-700">Rows With Errors</div>
              <div className="text-xl font-semibold tabular-nums text-red-800">{validation.invalid_rows_count}</div>
            </div>
            <div className="rounded-lg border border-amber-200 bg-amber-50 p-3">
              <div className="text-[11px] text-amber-800">Warnings</div>
              <div className="text-xl font-semibold tabular-nums text-amber-900">{validation.warnings.length}</div>
            </div>
          </div>

          {validation.warnings.length > 0 && (
            <div className="rounded-lg border border-amber-200 bg-amber-50 p-3.5 text-xs text-amber-900 space-y-1">
              <div className="font-semibold flex items-center gap-1.5">
                <AlertTriangle className="h-4 w-4" />
                Notes & Warnings
              </div>
              <ul className="list-disc pl-5 space-y-0.5">
                {validation.warnings.map((w, idx) => (
                  <li key={idx}>{w}</li>
                ))}
              </ul>
            </div>
          )}

          {validation.errors.length > 0 && (
            <div className="rounded-lg border border-red-200 overflow-hidden">
              <div className="bg-red-50 px-4 py-2 text-xs font-semibold text-red-800 border-b border-red-200">
                Row Errors ({validation.errors.length}) — rows with errors will not be predicted
              </div>
              <div className="max-h-64 overflow-y-auto overflow-x-auto">
                <table className="w-full text-xs">
                  <thead className="bg-slate-50 text-left text-slate-500 sticky top-0">
                    <tr>
                      <th className="px-4 py-2">Excel Row</th>
                      <th className="px-4 py-2">Student ID</th>
                      <th className="px-4 py-2">Column</th>
                      <th className="px-4 py-2">Problem</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {validation.errors.map((err, i) => (
                      <tr key={i}>
                        <td className="px-4 py-2 tabular-nums font-medium">{err.excel_row}</td>
                        <td className="px-4 py-2 font-mono">{err.student_reference || "—"}</td>
                        <td className="px-4 py-2 font-medium text-slate-700">{err.column}</td>
                        <td className="px-4 py-2 text-red-700">{err.error}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          )}

          {validation.valid_rows_count > 0 && !batchResult && (
            <div className="rounded-lg border border-blue-200 bg-[#EEF3F8] p-4 flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
              <div className="space-y-1 text-xs text-[#0F2747]">
                <div className="font-semibold text-sm">Step 4: Confirm Predictions</div>
                <div>
                  File: <strong>{validation.filename}</strong> · Valid students: <strong>{validation.valid_rows_count}</strong> · Skipped with errors: <strong>{validation.invalid_rows_count}</strong> · Checkpoint: <strong>Day {validation.checkpoint_day}</strong>
                </div>
                <label className="inline-flex items-center gap-2 pt-1 cursor-pointer">
                  <input
                    type="checkbox"
                    checked={confirmed}
                    onChange={(e) => setConfirmed(e.target.checked)}
                    className="rounded border-slate-400 text-[#0F2747]"
                  />
                  <span>I have reviewed the summary and want to predict the valid student records.</span>
                </label>
              </div>
              <button
                type="button"
                disabled={!confirmed || predicting}
                onClick={handleRunBulkPrediction}
                className="inline-flex items-center justify-center gap-2 rounded-lg bg-[#0F2747] px-5 py-2.5 text-sm font-medium text-white hover:bg-[#1E3A5F] disabled:opacity-50 shrink-0"
              >
                {predicting && <Loader2 className="h-4 w-4 animate-spin" />}
                {predicting ? "Generating Results..." : "Generate Predictions"}
              </button>
            </div>
          )}
        </section>
      )}

      {/* Results Dashboard */}
      {batchResult && (
        <section className="space-y-5">
          <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3 rounded-xl border border-emerald-200 bg-emerald-50 px-5 py-4">
            <div className="flex items-start gap-2.5 text-sm text-emerald-900">
              <CheckCircle2 className="h-5 w-5 text-emerald-700 mt-0.5 shrink-0" />
              <div>
                <div className="font-semibold">
                  Predictions ready · Batch {batchResult.batch_id}
                </div>
                <div className="text-xs text-emerald-800">
                  {batchResult.valid_rows_count} student(s) assessed at Day {batchResult.checkpoint_day}. Risk scores are uncalibrated estimates, not guaranteed outcomes.
                </div>
              </div>
            </div>
            <a
              href={ouladApi.exportBatchUrl(batchResult.batch_id)}
              download
              className="inline-flex items-center justify-center gap-2 rounded-lg bg-[#0F2747] px-4 py-2.5 text-sm font-medium text-white hover:bg-[#1E3A5F] shrink-0"
            >
              <Download className="h-4 w-4" />
              Download Results (.xlsx)
            </a>
          </div>

          <div className="grid grid-cols-2 lg:grid-cols-5 gap-3">
            <div className="rounded-xl border border-slate-200 bg-white p-4">
              <div className="text-xs text-slate-500">Total Uploaded</div>
              <div className="mt-1 text-2xl font-semibold tabular-nums text-[#0F2747]">{batchResult.total_rows}</div>
            </div>
            <div className="rounded-xl border border-slate-200 bg-white p-4">
              <div className="text-xs text-slate-500">Assessed</div>
              <div className="mt-1 text-2xl font-semibold tabular-nums text-blue-700">{batchResult.valid_rows_count}</div>
            </div>
            <div className="rounded-xl border border-slate-200 bg-white p-4">
              <div className="text-xs text-slate-500">Skipped Errors</div>
              <div className="mt-1 text-2xl font-semibold tabular-nums text-slate-700">{batchResult.invalid_rows_count}</div>
            </div>
            <div className="rounded-xl border border-slate-200 bg-white p-4">
              <div className="text-xs text-slate-500">At Risk</div>
              <div className="mt-1 text-2xl font-semibold tabular-nums text-red-700">{batchResult.at_risk_count}</div>
            </div>
            <div className="rounded-xl border border-slate-200 bg-white p-4">
              <div className="text-xs text-slate-500">Not At Risk</div>
              <div className="mt-1 text-2xl font-semibold tabular-nums text-emerald-700">{batchResult.not_at_risk_count}</div>
            </div>
          </div>

          <div className="rounded-xl border border-slate-200 bg-white p-5">
            <h3 className="text-sm font-semibold text-[#0F2747] mb-3">
              Predicted Academic Outcome Distribution
            </h3>
            <div className="h-56 w-full">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={outcomeChart} margin={{ top: 8, right: 16, left: -10, bottom: 0 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" />
                  <XAxis dataKey="name" tick={{ fontSize: 12, fill: "#334155" }} />
                  <YAxis allowDecimals={false} tick={{ fontSize: 12, fill: "#64748B" }} />
                  <Tooltip />
                  <Bar dataKey="count" radius={[4, 4, 0, 0]}>
                    {outcomeChart.map((entry) => (
                      <Cell key={entry.name} fill={OUTCOME_COLORS[entry.name]} />
                    ))}
                  </Bar>
                </BarChart>
              </ResponsiveContainer>
            </div>
          </div>

          <div className="rounded-xl border border-slate-200 bg-white overflow-hidden">
            <div className="flex flex-col gap-3 border-b border-slate-200 px-5 py-4 md:flex-row md:items-center md:justify-between">
              <div className="relative flex-1 max-w-xs">
                <Search className="h-4 w-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
                <input
                  type="text"
                  value={search}
                  onChange={(e) => {
                    setSearch(e.target.value);
                    setPage(1);
                  }}
                  placeholder="Search Student ID..."
                  className="w-full rounded-lg border border-slate-300 pl-9 pr-3 py-1.5 text-sm focus:border-blue-600 focus:outline-none"
                />
              </div>
              <div className="flex flex-wrap items-center gap-2">
                <select
                  value={riskFilter}
                  onChange={(e) => {
                    setRiskFilter(e.target.value);
                    setPage(1);
                  }}
                  className="rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs text-slate-700"
                >
                  <option value="all">All Risk Statuses</option>
                  <option value="At Risk">At Risk</option>
                  <option value="Not At Risk">Not At Risk</option>
                </select>
                <select
                  value={outcomeFilter}
                  onChange={(e) => {
                    setOutcomeFilter(e.target.value);
                    setPage(1);
                  }}
                  className="rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs text-slate-700"
                >
                  <option value="all">All Outcomes</option>
                  <option value="Distinction">Distinction</option>
                  <option value="Pass">Pass</option>
                  <option value="Fail">Fail</option>
                  <option value="Withdrawn">Withdrawn</option>
                </select>
              </div>
            </div>

            <div className="overflow-x-auto">
              <table className="w-full text-sm">
                <thead className="bg-slate-50 text-left text-xs font-medium uppercase tracking-wide text-slate-500">
                  <tr>
                    <th className="px-4 py-3 cursor-pointer" onClick={() => toggleSort("row")}>
                      <span className="inline-flex items-center gap-1">Row <ArrowUpDown className="h-3 w-3" /></span>
                    </th>
                    <th className="px-4 py-3 cursor-pointer" onClick={() => toggleSort("student_reference")}>
                      <span className="inline-flex items-center gap-1">Student ID <ArrowUpDown className="h-3 w-3" /></span>
                    </th>
                    <th className="px-4 py-3">Academic Risk Status</th>
                    <th className="px-4 py-3 cursor-pointer" onClick={() => toggleSort("risk_score")}>
                      <span className="inline-flex items-center gap-1">Risk Score (Uncalibrated) <ArrowUpDown className="h-3 w-3" /></span>
                    </th>
                    <th className="px-4 py-3">Predicted Academic Outcome</th>
                    <th className="px-4 py-3">Data Completeness</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {pagedRows.map((row) => (
                    <tr key={`${row.excel_row}-${row.student_reference}`} className="hover:bg-slate-50">
                      <td className="px-4 py-2.5 text-xs tabular-nums text-slate-500">{row.excel_row ?? "—"}</td>
                      <td className="px-4 py-2.5 text-xs font-mono font-semibold text-slate-900">{row.student_reference}</td>
                      <td className="px-4 py-2.5">
                        <span
                          className={`inline-flex rounded-full px-2.5 py-0.5 text-xs font-medium ${
                            row.risk_status === "At Risk"
                              ? "bg-red-50 text-red-700 border border-red-200"
                              : "bg-emerald-50 text-emerald-700 border border-emerald-200"
                          }`}
                        >
                          {row.risk_status}
                        </span>
                      </td>
                      <td className="px-4 py-2.5 text-xs tabular-nums font-medium text-slate-800">
                        {(row.risk_score * 100).toFixed(1)}%
                      </td>
                      <td className="px-4 py-2.5 text-xs font-medium text-slate-800">{row.predicted_outcome}</td>
                      <td className="px-4 py-2.5 text-xs text-slate-600">
                        {completenessLabel(row.data_completeness)}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>

            <div className="flex items-center justify-between border-t border-slate-200 px-5 py-3 text-xs text-slate-600">
              <span>
                Showing {pagedRows.length} of {filteredRows.length} student(s)
              </span>
              <div className="flex items-center gap-2">
                <button
                  type="button"
                  disabled={page <= 1}
                  onClick={() => setPage((p) => p - 1)}
                  className="rounded border border-slate-300 px-2.5 py-1 hover:bg-slate-50 disabled:opacity-40"
                >
                  Previous
                </button>
                <span className="tabular-nums">
                  Page {page} / {totalPages}
                </span>
                <button
                  type="button"
                  disabled={page >= totalPages}
                  onClick={() => setPage((p) => p + 1)}
                  className="rounded border border-slate-300 px-2.5 py-1 hover:bg-slate-50 disabled:opacity-40"
                >
                  Next
                </button>
              </div>
            </div>
          </div>

          <div className="rounded-lg border border-amber-200 bg-amber-50 px-4 py-3 text-xs text-amber-900">
            {batchResult.calibration_warning}
          </div>
        </section>
      )}
    </div>
  );
}
