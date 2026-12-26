import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import {
  AlertCircle,
  ArrowRight,
  CheckCircle2,
  FileSpreadsheet,
  Plus,
  ShieldAlert,
  UserCheck,
  Users,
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
import { ouladApi } from "../api/ouladClient";
import type { HistoryResponse } from "../types/oulad";

const OUTCOME_COLORS: Record<string, string> = {
  Distinction: "#15803D",
  Pass: "#1D4ED8",
  Fail: "#B45309",
  Withdrawn: "#B91C1C",
};

function formatDate(iso: string): string {
  const d = new Date(iso);
  return Number.isNaN(d.getTime())
    ? iso
    : d.toLocaleString(undefined, {
        month: "short",
        day: "numeric",
        hour: "2-digit",
        minute: "2-digit",
      });
}

export function DashboardPage() {
  const [data, setData] = useState<HistoryResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    ouladApi
      .getHistory()
      .then(setData)
      .catch((err) => setError(err instanceof Error ? err.message : "Could not load dashboard summary."))
      .finally(() => setLoading(false));
  }, []);

  const summary = data?.summary ?? {
    total_students_evaluated: 0,
    at_risk_predictions: 0,
    not_at_risk_predictions: 0,
    total_bulk_uploads: 0,
    outcome_distribution: { Distinction: 0, Pass: 0, Fail: 0, Withdrawn: 0 },
  };

  const outcomeDist = summary.outcome_distribution ?? {
    Distinction: 0,
    Pass: 0,
    Fail: 0,
    Withdrawn: 0,
  };
  const outcomeChart = (["Distinction", "Pass", "Fail", "Withdrawn"] as const).map((name) => ({
    name,
    count: outcomeDist[name] ?? 0,
  }));
  const hasOutcomes = outcomeChart.some((x) => x.count > 0);

  return (
    <div className="space-y-6">
      {/* Clean Header */}
      <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-[#0F2747]">
            Academic Performance Dashboard
          </h1>
          <p className="mt-1 text-sm text-slate-600">
            Identify students who may benefit from early academic support, individually or from a class spreadsheet.
          </p>
        </div>

        <div className="flex items-center gap-2.5">
          <Link
            to="/research/oulad/bulk"
            className="inline-flex items-center gap-2 rounded-lg border border-slate-300 bg-white px-3.5 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50 transition-colors"
          >
            <FileSpreadsheet className="h-4 w-4" />
            Upload Excel
          </Link>
          <Link
            to="/research/oulad/predict"
            className="inline-flex items-center gap-2 rounded-lg bg-[#0F2747] px-4 py-2 text-sm font-medium text-white hover:bg-[#1E3A5F] transition-colors"
          >
            <Plus className="h-4 w-4" />
            New Prediction
          </Link>
        </div>
      </div>

      {error && (
        <div className="flex items-start gap-2.5 rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-800">
          <AlertCircle className="h-4 w-4 mt-0.5 shrink-0" />
          <span>{error}</span>
        </div>
      )}

      {/* Primary Summary Cards */}
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
        <div className="rounded-xl border border-slate-200 bg-white p-5">
          <div className="flex items-center justify-between text-xs font-medium text-slate-500">
            <span>Total Students Assessed</span>
            <Users className="h-4 w-4 text-[#1E3A5F]" />
          </div>
          <div className="mt-2 text-3xl font-semibold tabular-nums text-[#0F2747]">
            {loading ? "—" : summary.total_students_evaluated.toLocaleString()}
          </div>
          <p className="mt-1 text-xs text-slate-500">Individual and bulk checks combined</p>
        </div>

        <div className="rounded-xl border border-slate-200 bg-white p-5">
          <div className="flex items-center justify-between text-xs font-medium text-slate-500">
            <span>Students Identified as At Risk</span>
            <ShieldAlert className="h-4 w-4 text-red-600" />
          </div>
          <div className="mt-2 text-3xl font-semibold tabular-nums text-red-700">
            {loading ? "—" : summary.at_risk_predictions.toLocaleString()}
          </div>
          <p className="mt-1 text-xs text-slate-500">May benefit from a supportive check-in</p>
        </div>

        <div className="rounded-xl border border-slate-200 bg-white p-5">
          <div className="flex items-center justify-between text-xs font-medium text-slate-500">
            <span>Students Not Identified as At Risk</span>
            <CheckCircle2 className="h-4 w-4 text-emerald-600" />
          </div>
          <div className="mt-2 text-3xl font-semibold tabular-nums text-emerald-700">
            {loading ? "—" : summary.not_at_risk_predictions.toLocaleString()}
          </div>
          <p className="mt-1 text-xs text-slate-500">Currently showing steady progress</p>
        </div>
      </div>

      {/* Outcome Distribution + Recent Batches */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-5">
        {/* Outcome Distribution Chart */}
        <div className="lg:col-span-2 rounded-xl border border-slate-200 bg-white p-5 space-y-3">
          <div>
            <h2 className="text-base font-semibold text-[#0F2747]">
              Predicted Academic Outcome Distribution
            </h2>
            <p className="text-xs text-slate-500 mt-0.5">
              Totals across all saved student assessments
            </p>
          </div>
          {loading ? (
            <div className="h-56 flex items-center justify-center text-sm text-slate-500">
              Loading chart...
            </div>
          ) : !hasOutcomes ? (
            <div className="h-56 flex flex-col items-center justify-center rounded-lg border border-dashed border-slate-200 bg-slate-50 p-4 text-center text-xs text-slate-500">
              <p>Outcomes will appear here once you evaluate one or more students.</p>
            </div>
          ) : (
            <div className="h-56 w-full">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={outcomeChart} margin={{ top: 8, right: 12, left: -16, bottom: 0 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" />
                  <XAxis dataKey="name" tick={{ fontSize: 12, fill: "#334155" }} />
                  <YAxis allowDecimals={false} tick={{ fontSize: 11, fill: "#64748B" }} />
                  <Tooltip />
                  <Bar dataKey="count" radius={[4, 4, 0, 0]}>
                    {outcomeChart.map((entry) => (
                      <Cell key={entry.name} fill={OUTCOME_COLORS[entry.name]} />
                    ))}
                  </Bar>
                </BarChart>
              </ResponsiveContainer>
            </div>
          )}
        </div>

        {/* Recent Prediction Batches */}
        <div className="lg:col-span-3 rounded-xl border border-slate-200 bg-white overflow-hidden">
          <div className="flex items-center justify-between border-b border-slate-200 px-5 py-4">
            <h2 className="text-base font-semibold text-[#0F2747]">Recent Prediction Batches</h2>
            <Link
              to="/research/oulad/history"
              className="inline-flex items-center gap-1 text-xs font-medium text-blue-700 hover:text-blue-900"
            >
              View all
              <ArrowRight className="h-3.5 w-3.5" />
            </Link>
          </div>

          {loading ? (
            <div className="p-8 text-center text-sm text-slate-500">Loading recent batches...</div>
          ) : !data || data.batches.length === 0 ? (
            <div className="p-10 text-center space-y-3">
              <div className="mx-auto flex h-12 w-12 items-center justify-center rounded-full bg-slate-100 text-slate-500">
                <UserCheck className="h-6 w-6" />
              </div>
              <div className="text-sm font-medium text-slate-900">No predictions yet</div>
              <p className="mx-auto max-w-md text-xs text-slate-500">
                Assess one student or upload a completed faculty Excel template to see results here.
              </p>
              <div className="pt-1 flex flex-wrap justify-center gap-2.5">
                <Link
                  to="/research/oulad/predict"
                  className="inline-flex items-center gap-2 rounded-lg bg-[#0F2747] px-4 py-2 text-xs font-medium text-white hover:bg-[#1E3A5F]"
                >
                  Start Individual Prediction
                </Link>
                <Link
                  to="/research/oulad/bulk"
                  className="inline-flex items-center gap-2 rounded-lg border border-slate-300 bg-white px-4 py-2 text-xs font-medium text-slate-700 hover:bg-slate-50"
                >
                  Upload Excel File
                </Link>
              </div>
            </div>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-sm">
                <thead className="bg-slate-50 text-left text-xs font-medium uppercase tracking-wide text-slate-500">
                  <tr>
                    <th className="px-5 py-3">Batch</th>
                    <th className="px-4 py-3">Type</th>
                    <th className="px-4 py-3">Date</th>
                    <th className="px-4 py-3">Students</th>
                    <th className="px-5 py-3">Risk Summary</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {data.batches.slice(0, 8).map((b) => (
                    <tr key={b.batch_id} className="hover:bg-slate-50/70">
                      <td className="px-5 py-3">
                        <div className="font-mono text-xs font-semibold text-slate-900">{b.batch_id}</div>
                        {b.filename && (
                          <div className="text-[11px] text-slate-500 truncate max-w-[180px]">{b.filename}</div>
                        )}
                      </td>
                      <td className="px-4 py-3 text-xs capitalize text-slate-700">{b.batch_type}</td>
                      <td className="px-4 py-3 text-xs text-slate-600 whitespace-nowrap">
                        {formatDate(b.created_at)}
                      </td>
                      <td className="px-4 py-3 text-xs tabular-nums text-slate-700">
                        {b.valid_rows_count} (Day {b.checkpoint_day})
                      </td>
                      <td className="px-5 py-3 text-xs whitespace-nowrap">
                        <span className="font-medium text-red-700">{b.at_risk_count} At Risk</span>
                        <span className="mx-1.5 text-slate-300">/</span>
                        <span className="font-medium text-emerald-700">{b.not_at_risk_count} Not At Risk</span>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      </div>

      <p className="text-xs text-slate-500">
        Note: Results are supportive estimates based on historical online-learning patterns and should never be used as final academic judgments.{" "}
        <Link to="/research/oulad/about" className="text-blue-700 hover:underline">
          Learn how this system works
        </Link>
        .
      </p>
    </div>
  );
}
