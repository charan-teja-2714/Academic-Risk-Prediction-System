import { ArrowDown, ArrowUp, ArrowUpDown, ChevronLeft, ChevronRight, Search } from "lucide-react";
import type { PaginatedStudentsResponse, RiskCategory } from "../../types/api";
import { RiskBadge } from "../common/RiskBadge";

interface StudentResultsTableProps {
  data: PaginatedStudentsResponse | null;
  loading: boolean;
  search: string;
  risk: "All" | RiskCategory;
  program: string;
  section: string;
  sortBy: string;
  sortDir: "asc" | "desc";
  onSearchChange: (v: string) => void;
  onRiskChange: (v: "All" | RiskCategory) => void;
  onProgramChange: (v: string) => void;
  onSectionChange: (v: string) => void;
  onSort: (col: string) => void;
  onPageChange: (page: number) => void;
  onRowClick: (recordId: number) => void;
}

export function StudentResultsTable({
  data,
  loading,
  search,
  risk,
  program,
  section,
  sortBy,
  sortDir,
  onSearchChange,
  onRiskChange,
  onProgramChange,
  onSectionChange,
  onSort,
  onPageChange,
  onRowClick,
}: StudentResultsTableProps) {
  const renderSortIcon = (col: string) => {
    if (sortBy !== col) return <ArrowUpDown className="h-3.5 w-3.5 text-slate-400" />;
    return sortDir === "asc" ? (
      <ArrowUp className="h-3.5 w-3.5 text-indigo-600" />
    ) : (
      <ArrowDown className="h-3.5 w-3.5 text-indigo-600" />
    );
  };

  const totalPages = data ? Math.max(1, Math.ceil(data.total / data.page_size)) : 1;

  return (
    <div className="rounded-xl border border-slate-200 bg-white shadow-[0_1px_2px_rgba(15,23,42,0.03)] overflow-hidden">
      {/* Toolbar */}
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-200 px-5 py-4">
        <div>
          <h3 className="text-sm font-semibold text-slate-900">Student-Wise Risk Predictions</h3>
          <p className="text-xs text-slate-500">
            Click any student row to inspect individual SHAP explanations and contributing factors.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <div className="relative">
            <Search className="pointer-events-none absolute left-2.5 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-slate-400" />
            <input
              type="text"
              value={search}
              onChange={(e) => onSearchChange(e.target.value)}
              placeholder="Search ID, name, program..."
              className="w-52 rounded-lg border border-slate-300 bg-white py-1.5 pl-8 pr-3 text-xs text-slate-800 placeholder:text-slate-400 focus:border-indigo-500 focus:outline-none focus:ring-1 focus:ring-indigo-500"
            />
          </div>

          <select
            value={risk}
            onChange={(e) => onRiskChange(e.target.value as "All" | RiskCategory)}
            className="rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs text-slate-800 focus:border-indigo-500 focus:outline-none"
          >
            <option value="All">All Risk Levels</option>
            <option value="High">High Risk</option>
            <option value="Moderate">Moderate Risk</option>
            <option value="Low">Low Risk</option>
          </select>

          {data && data.available_programs.length > 0 && (
            <select
              value={program}
              onChange={(e) => onProgramChange(e.target.value)}
              className="rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs text-slate-800 focus:border-indigo-500 focus:outline-none"
            >
              <option value="All">All Programs</option>
              {data.available_programs.map((p) => (
                <option key={p} value={p}>
                  {p}
                </option>
              ))}
            </select>
          )}

          {data && data.available_sections.length > 0 && (
            <select
              value={section}
              onChange={(e) => onSectionChange(e.target.value)}
              className="rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs text-slate-800 focus:border-indigo-500 focus:outline-none"
            >
              <option value="All">All Sections</option>
              {data.available_sections.map((s) => (
                <option key={s} value={s}>
                  Section {s}
                </option>
              ))}
            </select>
          )}
        </div>
      </div>

      {/* Table */}
      <div className="overflow-x-auto">
        <table className="w-full text-left text-xs">
          <thead className="bg-slate-50/90 text-slate-600 border-b border-slate-200">
            <tr>
              {[
                { key: "student_id", label: "Student ID" },
                { key: "student_name", label: "Student Name" },
                { key: "predicted_risk_category", label: "Risk Category" },
                { key: "predicted_final_score", label: "Pred. Score" },
                { key: "prob_high", label: "P(High Risk)" },
                { key: "attendance_pct", label: "Attendance" },
                { key: "previous_gpa", label: "Prev GPA" },
                { key: "prior_backlogs", label: "Backlogs" },
              ].map((col) => (
                <th key={col.key} className="whitespace-nowrap px-4 py-3 font-semibold">
                  <button
                    type="button"
                    onClick={() => onSort(col.key)}
                    className="inline-flex items-center gap-1 hover:text-slate-900"
                  >
                    {col.label}
                    {renderSortIcon(col.key)}
                  </button>
                </th>
              ))}
              <th className="whitespace-nowrap px-4 py-3 font-semibold">Top Risk Driver (SHAP)</th>
            </tr>
          </thead>
          <tbody className={`divide-y divide-slate-100 ${loading ? "opacity-60" : ""}`}>
            {!data || data.items.length === 0 ? (
              <tr>
                <td colSpan={9} className="px-4 py-12 text-center text-xs text-slate-500">
                  {loading ? "Loading student predictions..." : "No students match your current filters."}
                </td>
              </tr>
            ) : (
              data.items.map((st) => (
                <tr
                  key={st.record_id}
                  onClick={() => onRowClick(st.record_id)}
                  className="cursor-pointer transition-colors hover:bg-indigo-50/50"
                >
                  <td className="whitespace-nowrap px-4 py-3 font-mono text-[11px] font-medium text-indigo-700">
                    {st.student_id}
                  </td>
                  <td className="whitespace-nowrap px-4 py-3">
                    <div className="font-medium text-slate-900 flex items-center gap-1.5">
                      {st.student_name}
                      {st.has_imputed_values && (
                        <span
                          className="rounded bg-amber-100 px-1.5 py-0.5 text-[10px] font-medium text-amber-800"
                          title="One or more missing features were imputed using training medians"
                        >
                          imputed
                        </span>
                      )}
                    </div>
                    <div className="text-[11px] text-slate-500">
                      {[st.program, st.semester, st.section ? `Sec ${st.section}` : null].filter(Boolean).join(" · ") || "—"}
                    </div>
                  </td>
                  <td className="whitespace-nowrap px-4 py-3">
                    <RiskBadge category={st.predicted_risk_category} />
                  </td>
                  <td className="whitespace-nowrap px-4 py-3 font-semibold tabular-nums text-slate-900">
                    {st.predicted_final_score.toFixed(1)}
                  </td>
                  <td className="whitespace-nowrap px-4 py-3 tabular-nums">
                    <div className="flex items-center gap-2">
                      <div className="h-1.5 w-16 overflow-hidden rounded-full bg-slate-200">
                        <div
                          className={`h-full rounded-full ${
                            st.prob_high >= 0.5
                              ? "bg-red-500"
                              : st.prob_high >= 0.2
                              ? "bg-amber-500"
                              : "bg-emerald-500"
                          }`}
                          style={{ width: `${Math.min(100, st.prob_high * 100)}%` }}
                        />
                      </div>
                      <span className="font-medium text-slate-700">{(st.prob_high * 100).toFixed(1)}%</span>
                    </div>
                  </td>
                  <td className="whitespace-nowrap px-4 py-3 tabular-nums text-slate-700">
                    {st.attendance_pct !== null ? `${st.attendance_pct.toFixed(1)}%` : "—"}
                  </td>
                  <td className="whitespace-nowrap px-4 py-3 tabular-nums text-slate-700">
                    {st.previous_gpa !== null ? st.previous_gpa.toFixed(2) : "—"}
                  </td>
                  <td className="whitespace-nowrap px-4 py-3 tabular-nums text-slate-700">
                    {st.prior_backlogs !== null ? st.prior_backlogs : "—"}
                  </td>
                  <td className="whitespace-nowrap px-4 py-3 text-slate-600">
                    {st.top_risk_driver || <span className="text-slate-400">None dominant</span>}
                  </td>
                </tr>
              ))
            )}
          </tbody>
        </table>
      </div>

      {/* Pagination Footer */}
      {data && data.total > 0 && (
        <div className="flex flex-wrap items-center justify-between gap-3 border-t border-slate-200 bg-slate-50/50 px-5 py-3 text-xs text-slate-600">
          <span className="tabular-nums">
            Showing {(data.page - 1) * data.page_size + 1}–{Math.min(data.page * data.page_size, data.total)} of{" "}
            {data.total} students
          </span>
          <div className="flex items-center gap-2">
            <button
              type="button"
              disabled={data.page <= 1}
              onClick={() => onPageChange(data.page - 1)}
              className="inline-flex items-center gap-1 rounded-lg border border-slate-300 bg-white px-2.5 py-1 text-xs font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-40"
            >
              <ChevronLeft className="h-3.5 w-3.5" />
              Prev
            </button>
            <span className="tabular-nums font-medium text-slate-700">
              Page {data.page} / {totalPages}
            </span>
            <button
              type="button"
              disabled={data.page >= totalPages}
              onClick={() => onPageChange(data.page + 1)}
              className="inline-flex items-center gap-1 rounded-lg border border-slate-300 bg-white px-2.5 py-1 text-xs font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-40"
            >
              Next
              <ChevronRight className="h-3.5 w-3.5" />
            </button>
          </div>
        </div>
      )}
    </div>
  );
}

