import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { AlertCircle, Download, Eye, History, Trash2, X } from "lucide-react";
import { ouladApi } from "../api/ouladClient";
import type { HistoryBatchDetail, HistoryResponse } from "../types/oulad";

function formatDate(iso: string): string {
  const d = new Date(iso);
  return Number.isNaN(d.getTime())
    ? iso
    : d.toLocaleString(undefined, {
        year: "numeric",
        month: "short",
        day: "numeric",
        hour: "2-digit",
        minute: "2-digit",
      });
}

function completenessLabel(code: string): string {
  if (code === "complete_oulad") return "Complete";
  if (code === "partial_core_oulad") return "Partial";
  return "Incomplete";
}

export function HistoryPage() {
  const [data, setData] = useState<HistoryResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [detail, setDetail] = useState<HistoryBatchDetail | null>(null);

  const load = () => {
    setLoading(true);
    setError(null);
    ouladApi
      .getHistory()
      .then(setData)
      .catch((err) => setError(err instanceof Error ? err.message : "Failed to load history."))
      .finally(() => setLoading(false));
  };

  useEffect(() => {
    load();
  }, []);

  const handleView = async (batchId: string) => {
    try {
      const d = await ouladApi.getHistoryDetail(batchId);
      setDetail(d);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not load batch details.");
    }
  };

  const handleDelete = async (batchId: string) => {
    try {
      await ouladApi.deleteHistoryBatch(batchId);
      if (detail?.batch_id === batchId) setDetail(null);
      load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not delete batch.");
    }
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight text-[#0F2747]">
          Prediction History
        </h1>
        <p className="mt-1 text-sm text-slate-600">
          Review previous individual and bulk assessments and download Excel reports anytime.
        </p>
      </div>

      {error && (
        <div className="flex items-start gap-2.5 rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-800">
          <AlertCircle className="h-4 w-4 mt-0.5 shrink-0" />
          <span>{error}</span>
        </div>
      )}

      <div className="rounded-xl border border-slate-200 bg-white overflow-hidden">
        {loading ? (
          <div className="p-8 text-center text-sm text-slate-500">Loading history...</div>
        ) : !data || data.batches.length === 0 ? (
          <div className="p-10 text-center space-y-3">
            <div className="mx-auto flex h-12 w-12 items-center justify-center rounded-full bg-slate-100 text-slate-500">
              <History className="h-6 w-6" />
            </div>
            <div className="text-sm font-medium text-slate-900">No assessments recorded yet</div>
            <p className="text-xs text-slate-500">
              Run an individual check or upload a class spreadsheet to see it listed here.
            </p>
            <div className="flex justify-center gap-2">
              <Link
                to="/research/oulad/predict"
                className="rounded-lg bg-[#0F2747] px-4 py-2 text-xs font-medium text-white hover:bg-[#1E3A5F]"
              >
                New Individual Prediction
              </Link>
              <Link
                to="/research/oulad/bulk"
                className="rounded-lg border border-slate-300 bg-white px-4 py-2 text-xs font-medium text-slate-700 hover:bg-slate-50"
              >
                Bulk Excel Upload
              </Link>
            </div>
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead className="bg-slate-50 text-left text-xs font-medium uppercase tracking-wide text-slate-500">
                <tr>
                  <th className="px-5 py-3">Batch Reference</th>
                  <th className="px-4 py-3">Date</th>
                  <th className="px-4 py-3">Type</th>
                  <th className="px-4 py-3">Students</th>
                  <th className="px-4 py-3">Checkpoint</th>
                  <th className="px-4 py-3">Risk Summary</th>
                  <th className="px-5 py-3 text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {data.batches.map((b) => (
                  <tr key={b.batch_id} className="hover:bg-slate-50">
                    <td className="px-5 py-3">
                      <div className="font-mono text-xs font-semibold text-slate-900">{b.batch_id}</div>
                      {b.filename && (
                        <div className="text-[11px] text-slate-500 truncate max-w-[200px]">{b.filename}</div>
                      )}
                    </td>
                    <td className="px-4 py-3 text-xs text-slate-600 whitespace-nowrap">{formatDate(b.created_at)}</td>
                    <td className="px-4 py-3">
                      <span className="rounded-md bg-slate-100 px-2 py-0.5 text-xs font-medium capitalize text-slate-700">
                        {b.batch_type}
                      </span>
                    </td>
                    <td className="px-4 py-3 text-xs tabular-nums text-slate-700">
                      {b.valid_rows_count} assessed
                      {b.invalid_rows_count > 0 ? ` / ${b.invalid_rows_count} skipped` : ""}
                    </td>
                    <td className="px-4 py-3 text-xs text-slate-700">Day {b.checkpoint_day}</td>
                    <td className="px-4 py-3 text-xs whitespace-nowrap">
                      <span className="text-red-700 font-medium">{b.at_risk_count} At Risk</span>
                      <span className="mx-1.5 text-slate-300">|</span>
                      <span className="text-emerald-700 font-medium">{b.not_at_risk_count} Not At Risk</span>
                    </td>
                    <td className="px-5 py-3 text-right whitespace-nowrap space-x-1.5">
                      <button
                        type="button"
                        onClick={() => handleView(b.batch_id)}
                        className="inline-flex items-center gap-1 rounded border border-slate-300 bg-white px-2.5 py-1 text-xs font-medium text-slate-700 hover:bg-slate-50"
                      >
                        <Eye className="h-3.5 w-3.5" />
                        View
                      </button>
                      <a
                        href={ouladApi.exportBatchUrl(b.batch_id)}
                        download
                        className="inline-flex items-center gap-1 rounded border border-slate-300 bg-white px-2.5 py-1 text-xs font-medium text-slate-700 hover:bg-slate-50"
                      >
                        <Download className="h-3.5 w-3.5" />
                        Excel
                      </a>
                      <button
                        type="button"
                        onClick={() => handleDelete(b.batch_id)}
                        className="inline-flex items-center rounded border border-red-200 bg-white p-1.5 text-red-600 hover:bg-red-50"
                        aria-label="Delete batch"
                      >
                        <Trash2 className="h-3.5 w-3.5" />
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {/* Batch Detail Modal */}
      {detail && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/50 p-4">
          <div className="max-h-[85vh] w-full max-w-4xl overflow-hidden rounded-xl bg-white shadow-xl flex flex-col">
            <div className="flex items-center justify-between border-b border-slate-200 px-5 py-4">
              <div>
                <h2 className="text-base font-semibold text-[#0F2747]">
                  Batch {detail.batch_id} · Day {detail.checkpoint_day}
                </h2>
                <p className="text-xs text-slate-500">{formatDate(detail.created_at)}</p>
              </div>
              <div className="flex items-center gap-2">
                <a
                  href={ouladApi.exportBatchUrl(detail.batch_id)}
                  download
                  className="inline-flex items-center gap-1.5 rounded-lg bg-[#0F2747] px-3 py-1.5 text-xs font-medium text-white hover:bg-[#1E3A5F]"
                >
                  <Download className="h-3.5 w-3.5" />
                  Export .xlsx
                </a>
                <button
                  type="button"
                  onClick={() => setDetail(null)}
                  className="rounded-md p-1.5 text-slate-500 hover:bg-slate-100"
                >
                  <X className="h-5 w-5" />
                </button>
              </div>
            </div>
            <div className="flex-1 overflow-y-auto p-5 space-y-4">
              <div className="overflow-x-auto rounded-lg border border-slate-200">
                <table className="w-full text-xs">
                  <thead className="bg-slate-50 text-left text-slate-500">
                    <tr>
                      <th className="px-3 py-2">Row</th>
                      <th className="px-3 py-2">Student ID</th>
                      <th className="px-3 py-2">Risk Status</th>
                      <th className="px-3 py-2">Risk Score (Uncalibrated)</th>
                      <th className="px-3 py-2">Predicted Outcome</th>
                      <th className="px-3 py-2">Data Completeness</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {detail.results.map((r, i) => (
                      <tr key={i}>
                        <td className="px-3 py-2 tabular-nums">{r.excel_row ?? "—"}</td>
                        <td className="px-3 py-2 font-mono font-medium">{r.student_reference}</td>
                        <td className="px-3 py-2">
                          <span
                            className={`rounded-full px-2 py-0.5 font-medium ${
                              r.risk_status === "At Risk"
                                ? "bg-red-50 text-red-700"
                                : "bg-emerald-50 text-emerald-700"
                            }`}
                          >
                            {r.risk_status}
                          </span>
                        </td>
                        <td className="px-3 py-2 tabular-nums">{(r.risk_score * 100).toFixed(1)}%</td>
                        <td className="px-3 py-2 font-medium">{r.predicted_outcome}</td>
                        <td className="px-3 py-2 text-slate-600">{completenessLabel(r.data_completeness)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              <p className="text-[11px] text-slate-500">{detail.calibration_warning}</p>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
