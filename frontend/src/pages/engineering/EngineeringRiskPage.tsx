import { useMemo, useState } from "react";
import { Info, Search, X } from "lucide-react";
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
import { useDemo } from "../../demo/DemoContext";
import {
  assessCohortRisk,
  type AlertLevel,
  type RiskDataSourceType,
  type RiskIndicatorStatus,
  type StudentRiskAssessment,
} from "../../demo/demoCalculations";

const LEVEL_BADGE: Record<AlertLevel, string> = {
  Normal: "border-emerald-200 bg-emerald-50 text-emerald-800",
  Watch: "border-amber-200 bg-amber-50 text-amber-800",
  Attention: "border-red-200 bg-red-50 text-red-800",
  "Insufficient Data": "border-slate-200 bg-slate-100 text-slate-700",
};

const INDICATOR_BADGE: Record<RiskIndicatorStatus, { label: string; className: string }> = {
  within_limit: {
    label: "Within Limit",
    className: "border-emerald-200 bg-emerald-50 text-emerald-800",
  },
  watch: {
    label: "Watch",
    className: "border-amber-200 bg-amber-50 text-amber-800",
  },
  attention: {
    label: "Triggered",
    className: "border-red-200 bg-red-50 text-red-800",
  },
  missing: {
    label: "Missing Data",
    className: "border-slate-200 bg-slate-100 text-slate-700",
  },
  config_unavailable: {
    label: "Not Configured",
    className: "border-slate-200 bg-slate-100 text-slate-600",
  },
};

const SOURCE_LABEL: Record<RiskDataSourceType, { label: string; className: string }> = {
  recorded_outcome: {
    label: "Recorded Outcome",
    className: "bg-indigo-50 text-indigo-800 border-indigo-200",
  },
  calculated_provisional: {
    label: "Provisional Calculation",
    className: "bg-blue-50 text-blue-800 border-blue-200",
  },
  missing_info: {
    label: "Missing / Unavailable",
    className: "bg-slate-100 text-slate-700 border-slate-200",
  },
};

const LEVEL_RANK: Record<AlertLevel, number> = {
  Attention: 0,
  Watch: 1,
  "Insufficient Data": 2,
  Normal: 3,
};

function fmtLatestSummary(a: StudentRiskAssessment): string {
  const parts: string[] = [];
  if (a.attendancePct !== null) parts.push(`Att ${a.attendancePct}%`);
  else parts.push("Att N/A");
  if (a.internalPct !== null) parts.push(`Int ${a.internalPct}%`);
  else parts.push("Int N/A");
  if (a.activeBacklogs !== null && a.activeBacklogs > 0) {
    parts.push(`${a.activeBacklogs} backlog${a.activeBacklogs === 1 ? "" : "s"}`);
  }
  return parts.join(" · ");
}

export function EngineeringRiskPage() {
  const { config, dataset } = useDemo();

  const [search, setSearch] = useState("");
  const [categoryFilter, setCategoryFilter] = useState<"all" | AlertLevel>("all");
  const [semesterFilter, setSemesterFilter] = useState<string>("all");
  const [subjectFilter, setSubjectFilter] = useState<string>("all");
  const [selectedStudentId, setSelectedStudentId] = useState<string | null>(null);

  const cohort = useMemo(() => assessCohortRisk(dataset, config), [dataset, config]);

  const filteredAssessments = useMemo(() => {
    const q = search.trim().toLowerCase();
    return cohort.assessments
      .filter((a) => {
        if (q && !a.student.anonymousStudentId.toLowerCase().includes(q)) return false;
        if (categoryFilter !== "all" && a.level !== categoryFilter) return false;
        if (semesterFilter !== "all" && a.student.currentSemesterId !== semesterFilter) return false;
        if (subjectFilter !== "all" && !a.enrolledSubjectCodes.includes(subjectFilter)) return false;
        return true;
      })
      .sort((a, b) => {
        const rankDiff = LEVEL_RANK[a.level] - LEVEL_RANK[b.level];
        if (rankDiff !== 0) return rankDiff;
        if (b.triggeredCount !== a.triggeredCount) return b.triggeredCount - a.triggeredCount;
        return a.student.anonymousStudentId.localeCompare(b.student.anonymousStudentId);
      });
  }, [cohort.assessments, search, categoryFilter, semesterFilter, subjectFilter]);

  const selectedAssessment = useMemo(() => {
    if (!selectedStudentId) return null;
    return cohort.assessments.find((a) => a.student.anonymousStudentId === selectedStudentId) ?? null;
  }, [cohort.assessments, selectedStudentId]);

  const hasActiveFilters =
    search.trim() !== "" ||
    categoryFilter !== "all" ||
    semesterFilter !== "all" ||
    subjectFilter !== "all";

  return (
    <div className="space-y-5">
      {/* Header */}
      <div>
        <h1 className="text-2xl font-semibold tracking-tight text-[#0F2747]">
          Risk Assessment
        </h1>
        <p className="text-sm text-slate-600 mt-0.5">
          Transparent rule-based academic indicators computed from live demonstration records and configured thresholds ({config.profileLabel}).
        </p>
      </div>

      {/* Methodology Disclosure */}
      <div className="rounded-lg border border-blue-200 bg-blue-50/60 px-4 py-3 flex items-start gap-2.5 text-xs text-blue-900">
        <Info className="h-4 w-4 text-blue-700 shrink-0 mt-0.5" />
        <p>
          Risk categories in this demonstration are generated using configurable academic rules and illustrative records. They are not validated machine-learning predictions. Actual institutional deployment requires approved academic policies, real institutional data, and model validation.
        </p>
      </div>

      {/* Summary Strip */}
      <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-5 gap-3">
        <div className="rounded-lg border border-slate-200 bg-white px-4 py-3.5">
          <div className="text-xs text-slate-500">Total Students Assessed</div>
          <div className="text-xl font-semibold tabular-nums text-[#0F2747] mt-1">
            {cohort.totalStudents}
          </div>
        </div>
        <div className="rounded-lg border border-slate-200 bg-white px-4 py-3.5">
          <div className="text-xs text-slate-500">Normal</div>
          <div className="text-xl font-semibold tabular-nums text-emerald-700 mt-1">
            {cohort.normalCount}
          </div>
        </div>
        <div className="rounded-lg border border-slate-200 bg-white px-4 py-3.5">
          <div className="text-xs text-slate-500">Watch</div>
          <div className="text-xl font-semibold tabular-nums text-amber-700 mt-1">
            {cohort.watchCount}
          </div>
        </div>
        <div className="rounded-lg border border-slate-200 bg-white px-4 py-3.5">
          <div className="text-xs text-slate-500">Attention</div>
          <div className="text-xl font-semibold tabular-nums text-red-700 mt-1">
            {cohort.attentionCount}
          </div>
        </div>
        <div className="rounded-lg border border-slate-200 bg-white px-4 py-3.5 col-span-2 sm:col-span-1">
          <div className="text-xs text-slate-500">Insufficient Data</div>
          <div className="text-xl font-semibold tabular-nums text-slate-700 mt-1">
            {cohort.insufficientDataCount}
          </div>
        </div>
      </div>

      {/* Distribution Chart + Active Threshold Reference */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
        <div className="lg:col-span-2 rounded-lg border border-slate-200 bg-white p-5">
          <h2 className="text-sm font-semibold text-[#0F2747]">Risk Category Distribution</h2>
          <p className="text-xs text-slate-500 mt-0.5 mb-4">
            Exact counts matching the summary strip above.
          </p>
          {cohort.totalStudents === 0 ? (
            <div className="h-52 flex items-center justify-center rounded-md border border-dashed border-slate-200 text-xs text-slate-500">
              No students are currently available to assess.
            </div>
          ) : (
            <div className="h-52">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart
                  data={cohort.distribution}
                  layout="vertical"
                  margin={{ top: 4, right: 20, left: 10, bottom: 4 }}
                >
                  <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" horizontal={false} />
                  <XAxis type="number" allowDecimals={false} tick={{ fontSize: 11, fill: "#64748B" }} />
                  <YAxis
                    type="category"
                    dataKey="level"
                    width={115}
                    tick={{ fontSize: 11, fill: "#334155" }}
                  />
                  <Tooltip
                    formatter={(val: number) => [`${val} student${val === 1 ? "" : "s"}`, "Count"]}
                    contentStyle={{ fontSize: 12, borderRadius: 8, borderColor: "#E2E8F0" }}
                  />
                  <Bar dataKey="count" radius={[0, 4, 4, 0]} barSize={22}>
                    {cohort.distribution.map((entry) => (
                      <Cell key={entry.level} fill={entry.color} />
                    ))}
                  </Bar>
                </BarChart>
              </ResponsiveContainer>
            </div>
          )}
        </div>

        <div className="rounded-lg border border-slate-200 bg-white p-5 space-y-3 text-xs">
          <h2 className="text-sm font-semibold text-[#0F2747]">Configured Thresholds</h2>
          <p className="text-slate-500">
            Active illustrative rule settings driving category evaluation:
          </p>
          <dl className="space-y-2 pt-1">
            <div className="flex justify-between gap-2 border-b border-slate-100 pb-1.5">
              <dt className="text-slate-600">Attendance Watch / Attention</dt>
              <dd className="font-mono text-slate-900">
                {config.alertThresholds?.attendanceWatchPct ?? "—"}% / {config.alertThresholds?.attendanceAttentionPct ?? "—"}%
              </dd>
            </div>
            <div className="flex justify-between gap-2 border-b border-slate-100 pb-1.5">
              <dt className="text-slate-600">Internal Watch / Attention</dt>
              <dd className="font-mono text-slate-900">
                {config.alertThresholds?.internalWatchPct ?? "—"}% / {config.alertThresholds?.internalAttentionPct ?? "—"}%
              </dd>
            </div>
            <div className="flex justify-between gap-2 border-b border-slate-100 pb-1.5">
              <dt className="text-slate-600">Active Backlog Attention</dt>
              <dd className="font-mono text-slate-900">
                &gt;= {config.alertThresholds?.backlogAttentionCount ?? "—"}
              </dd>
            </div>
            <div className="flex justify-between gap-2">
              <dt className="text-slate-600">Multi-Subject Flag</dt>
              <dd className="font-mono text-slate-900">&gt;= 2 offerings</dd>
            </div>
          </dl>
          <p className="text-[11px] text-slate-500 pt-1">
            Missing final outcomes are never treated as failures. Pending assessments are never treated as zero.
          </p>
        </div>
      </div>

      {/* Filters */}
      <div className="rounded-lg border border-slate-200 bg-white p-3.5 flex flex-col lg:flex-row gap-3">
        <div className="relative flex-1">
          <Search className="h-4 w-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
          <input
            type="text"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Search by pseudonymous student ID..."
            className="w-full rounded-md border border-slate-200 pl-9 pr-3 py-1.5 text-sm text-slate-800 placeholder:text-slate-400 focus:border-blue-500 focus:outline-none"
          />
        </div>
        <select
          aria-label="Filter by risk category"
          value={categoryFilter}
          onChange={(e) => setCategoryFilter(e.target.value as "all" | AlertLevel)}
          className="rounded-md border border-slate-200 bg-white px-3 py-1.5 text-sm text-slate-700 focus:border-blue-500 focus:outline-none"
        >
          <option value="all">All Categories</option>
          <option value="Attention">Attention</option>
          <option value="Watch">Watch</option>
          <option value="Insufficient Data">Insufficient Data</option>
          <option value="Normal">Normal</option>
        </select>
        <select
          aria-label="Filter by semester"
          value={semesterFilter}
          onChange={(e) => setSemesterFilter(e.target.value)}
          className="rounded-md border border-slate-200 bg-white px-3 py-1.5 text-sm text-slate-700 focus:border-blue-500 focus:outline-none"
        >
          <option value="all">All Semesters</option>
          {dataset.semesters.map((s) => (
            <option key={s.semesterId} value={s.semesterId}>
              {s.label}
            </option>
          ))}
        </select>
        <select
          aria-label="Filter by subject"
          value={subjectFilter}
          onChange={(e) => setSubjectFilter(e.target.value)}
          className="rounded-md border border-slate-200 bg-white px-3 py-1.5 text-sm text-slate-700 focus:border-blue-500 focus:outline-none"
        >
          <option value="all">All Subjects</option>
          {dataset.subjects.map((s) => (
            <option key={s.subjectCode} value={s.subjectCode}>
              {s.subjectCode} — {s.subjectName}
            </option>
          ))}
        </select>
        {hasActiveFilters && (
          <button
            type="button"
            onClick={() => {
              setSearch("");
              setCategoryFilter("all");
              setSemesterFilter("all");
              setSubjectFilter("all");
            }}
            className="rounded-md border border-slate-200 px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50 whitespace-nowrap"
          >
            Clear Filters
          </button>
        )}
      </div>

      {/* Student Risk Register */}
      <div className="rounded-lg border border-slate-200 bg-white overflow-hidden">
        <div className="px-4 py-3 border-b border-slate-200 flex items-center justify-between gap-2">
          <h2 className="text-sm font-semibold text-[#0F2747]">Student Risk Register</h2>
          <span className="text-xs text-slate-500">
            Showing {filteredAssessments.length} of {cohort.totalStudents} student{cohort.totalStudents === 1 ? "" : "s"}
          </span>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="bg-slate-50 border-b border-slate-200 text-slate-600">
              <tr>
                <th className="px-4 py-2.5 font-medium">Student ID</th>
                <th className="px-3 py-2.5 font-medium">Current Semester</th>
                <th className="px-3 py-2.5 font-medium">Category</th>
                <th className="px-3 py-2.5 font-medium">Triggered</th>
                <th className="px-3 py-2.5 font-medium">Key Reasons</th>
                <th className="px-3 py-2.5 font-medium">Latest Snapshot</th>
                <th className="px-4 py-2.5 font-medium text-right">Details</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {filteredAssessments.length === 0 ? (
                <tr>
                  <td colSpan={7} className="px-5 py-8 text-center text-slate-500">
                    No students match the selected search and filter criteria.
                  </td>
                </tr>
              ) : (
                filteredAssessments.map((a) => {
                  const isSelected = selectedStudentId === a.student.anonymousStudentId;
                  return (
                    <tr
                      key={a.student.anonymousStudentId}
                      onClick={() => setSelectedStudentId(a.student.anonymousStudentId)}
                      className={`cursor-pointer transition-colors ${
                        isSelected ? "bg-blue-50/60" : "hover:bg-slate-50/70"
                      }`}
                    >
                      <td className="px-4 py-3 font-mono text-[11px] font-medium text-slate-900 whitespace-nowrap">
                        {a.student.anonymousStudentId}
                      </td>
                      <td className="px-3 py-3 text-slate-700 whitespace-nowrap">
                        {a.semesterLabel}
                      </td>
                      <td className="px-3 py-3 whitespace-nowrap">
                        <span className={`inline-flex rounded-full border px-2 py-0.5 text-[11px] font-medium ${LEVEL_BADGE[a.level]}`}>
                          {a.level}
                        </span>
                      </td>
                      <td className="px-3 py-3 tabular-nums text-slate-700 whitespace-nowrap">
                        {a.triggeredCount}
                      </td>
                      <td className="px-3 py-3 text-slate-700 max-w-[300px]">
                        <div className="truncate" title={a.keyReasons.join("; ")}>
                          {a.keyReasons.join("; ")}
                        </div>
                      </td>
                      <td className="px-3 py-3 tabular-nums text-slate-600 whitespace-nowrap">
                        {fmtLatestSummary(a)}
                      </td>
                      <td className="px-4 py-3 text-right whitespace-nowrap">
                        <button
                          type="button"
                          onClick={(e) => {
                            e.stopPropagation();
                            setSelectedStudentId(a.student.anonymousStudentId);
                          }}
                          className="rounded border border-slate-200 bg-white px-2.5 py-1 text-[11px] font-medium text-[#0F2747] hover:bg-slate-50"
                        >
                          View Details
                        </button>
                      </td>
                    </tr>
                  );
                })
              )}
            </tbody>
          </table>
        </div>
      </div>

      {/* Selected Student Detail Panel */}
      {selectedAssessment && (
        <div className="rounded-lg border border-slate-300 bg-white overflow-hidden">
          <div className="px-5 py-4 border-b border-slate-200 bg-slate-50 flex flex-wrap items-start justify-between gap-3">
            <div className="space-y-1">
              <div className="flex flex-wrap items-center gap-2">
                <h2 className="text-base font-semibold text-[#0F2747] font-mono">
                  {selectedAssessment.student.anonymousStudentId}
                </h2>
                <span className={`inline-flex rounded-full border px-2.5 py-0.5 text-xs font-medium ${LEVEL_BADGE[selectedAssessment.level]}`}>
                  {selectedAssessment.level}
                </span>
              </div>
              <p className="text-xs text-slate-600">
                {selectedAssessment.semesterLabel} · {selectedAssessment.student.programmeCode} · {selectedAssessment.student.departmentCode} · Triggered indicators: {selectedAssessment.triggeredCount}
              </p>
            </div>
            <button
              type="button"
              aria-label="Close student details"
              onClick={() => setSelectedStudentId(null)}
              className="rounded-md border border-slate-200 bg-white p-1.5 text-slate-500 hover:text-slate-800"
            >
              <X className="h-4 w-4" />
            </button>
          </div>

          <div className="p-5 space-y-5">
            {/* Evaluated Indicators Table */}
            <div>
              <h3 className="text-xs font-semibold uppercase tracking-wide text-slate-500 mb-2">
                Evaluated Indicators
              </h3>
              <div className="overflow-x-auto rounded-md border border-slate-200">
                <table className="w-full text-left text-xs">
                  <thead className="bg-slate-50 border-b border-slate-200 text-slate-600">
                    <tr>
                      <th className="px-3 py-2 font-medium">Indicator</th>
                      <th className="px-3 py-2 font-medium">Source Type</th>
                      <th className="px-3 py-2 font-medium">Observed</th>
                      <th className="px-3 py-2 font-medium">Configured Rule</th>
                      <th className="px-3 py-2 font-medium">Status</th>
                      <th className="px-3 py-2 font-medium">Explanation</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {selectedAssessment.indicators.map((ind) => {
                      const st = INDICATOR_BADGE[ind.status];
                      const src = SOURCE_LABEL[ind.sourceType];
                      return (
                        <tr key={ind.key} className="align-top">
                          <td className="px-3 py-2.5 font-medium text-slate-900 whitespace-nowrap">
                            {ind.name}
                          </td>
                          <td className="px-3 py-2.5 whitespace-nowrap">
                            <span className={`inline-flex rounded border px-1.5 py-0.5 text-[10px] font-medium ${src.className}`}>
                              {src.label}
                            </span>
                          </td>
                          <td className="px-3 py-2.5 font-mono text-[11px] text-slate-800 whitespace-nowrap">
                            {ind.observed}
                          </td>
                          <td className="px-3 py-2.5 font-mono text-[11px] text-slate-600 whitespace-nowrap">
                            {ind.threshold}
                          </td>
                          <td className="px-3 py-2.5 whitespace-nowrap">
                            <span className={`inline-flex rounded-full border px-2 py-0.5 text-[10px] font-medium ${st.className}`}>
                              {st.label}
                            </span>
                          </td>
                          <td className="px-3 py-2.5 text-slate-700">{ind.explanation}</td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            </div>

            {/* Provisional Subject Performance & Recorded Outcomes */}
            <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
              <div className="space-y-2">
                <h3 className="text-xs font-semibold uppercase tracking-wide text-slate-500">
                  Provisional Current-Term Subject Performance
                </h3>
                <div className="rounded-md border border-slate-200 overflow-x-auto">
                  <table className="w-full text-left text-xs">
                    <thead className="bg-slate-50 border-b border-slate-200 text-slate-600">
                      <tr>
                        <th className="px-3 py-2 font-medium">Offering</th>
                        <th className="px-3 py-2 font-medium">Internal %</th>
                        <th className="px-3 py-2 font-medium">Attendance</th>
                        <th className="px-3 py-2 font-medium">Status</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100">
                      {selectedAssessment.provisionalSubjects.length === 0 ? (
                        <tr>
                          <td colSpan={4} className="px-3 py-4 text-center text-slate-500">
                            No current-term offerings available.
                          </td>
                        </tr>
                      ) : (
                        selectedAssessment.provisionalSubjects.map((ps) => (
                          <tr key={ps.offeringCode}>
                            <td className="px-3 py-2 text-slate-800">
                              <span className="font-mono font-medium">{ps.subjectCode}</span>
                              <div className="text-[10px] text-slate-500">{ps.subjectName}</div>
                            </td>
                            <td className="px-3 py-2 tabular-nums text-slate-700">
                              {ps.internalPct !== null
                                ? `${ps.internalPct}% (${ps.scoredCount}/${ps.totalInternalCount})`
                                : "Unavailable"}
                            </td>
                            <td className="px-3 py-2 tabular-nums text-slate-700">
                              {ps.attendancePct !== null
                                ? `${ps.attendancePct}%`
                                : ps.hasZeroConducted
                                ? "N/A (0 conducted)"
                                : "Unavailable"}
                            </td>
                            <td className="px-3 py-2 whitespace-nowrap">
                              {ps.requiresAttention ? (
                                <span className="text-red-700 font-medium">Below threshold</span>
                              ) : ps.internalPct === null && ps.attendancePct === null ? (
                                <span className="text-slate-400">No data</span>
                              ) : (
                                <span className="text-emerald-700">Within limits</span>
                              )}
                            </td>
                          </tr>
                        ))
                      )}
                    </tbody>
                  </table>
                </div>
              </div>

              <div className="space-y-2">
                <h3 className="text-xs font-semibold uppercase tracking-wide text-slate-500">
                  Recorded Subject Outcomes (Historical)
                </h3>
                <div className="rounded-md border border-slate-200 overflow-x-auto">
                  <table className="w-full text-left text-xs">
                    <thead className="bg-slate-50 border-b border-slate-200 text-slate-600">
                      <tr>
                        <th className="px-3 py-2 font-medium">Subject</th>
                        <th className="px-3 py-2 font-medium">Result</th>
                        <th className="px-3 py-2 font-medium">Type / Seq</th>
                        <th className="px-3 py-2 font-medium">Recorded</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100">
                      {selectedAssessment.recordedOutcomes.length === 0 ? (
                        <tr>
                          <td colSpan={4} className="px-3 py-4 text-center text-slate-500">
                            No final subject outcomes recorded yet (not treated as failure).
                          </td>
                        </tr>
                      ) : (
                        selectedAssessment.recordedOutcomes.map((o) => (
                          <tr key={`${o.offeringCode}-${o.outcomeAttemptSeq}`}>
                            <td className="px-3 py-2 text-slate-800">
                              <span className="font-mono font-medium">{o.subjectCode}</span>
                              <div className="text-[10px] text-slate-500">{o.subjectName}</div>
                            </td>
                            <td className="px-3 py-2 capitalize">
                              <span
                                className={
                                  o.resultStatus === "fail"
                                    ? "font-semibold text-red-700"
                                    : o.resultStatus === "pass"
                                    ? "font-medium text-emerald-700"
                                    : "text-slate-700"
                                }
                              >
                                {o.resultStatus}
                              </span>
                            </td>
                            <td className="px-3 py-2 text-slate-600 capitalize">
                              {o.outcomeType.replace(/_/g, " ")} (#{o.outcomeAttemptSeq})
                            </td>
                            <td className="px-3 py-2 font-mono text-[11px] text-slate-600">
                              {o.outcomeRecordedDate}
                            </td>
                          </tr>
                        ))
                      )}
                    </tbody>
                  </table>
                </div>
              </div>
            </div>

            {/* Limitations & Follow-Up Actions */}
            <div className="grid grid-cols-1 lg:grid-cols-2 gap-4 text-xs">
              <div className="rounded-md border border-slate-200 bg-slate-50 p-4 space-y-1.5">
                <h3 className="font-semibold text-[#0F2747]">Missing Data &amp; Limitations</h3>
                {selectedAssessment.missingDataNotes.length === 0 ? (
                  <p className="text-slate-600">All configured current-term primary indicators have valid records.</p>
                ) : (
                  <ul className="list-disc pl-4 space-y-1 text-slate-600">
                    {selectedAssessment.missingDataNotes.map((note, idx) => (
                      <li key={idx}>{note}</li>
                    ))}
                  </ul>
                )}
              </div>

              <div className="rounded-md border border-slate-200 bg-white p-4 space-y-1.5">
                <h3 className="font-semibold text-[#0F2747]">Suggested Academic Follow-Up Actions</h3>
                <ul className="list-disc pl-4 space-y-1 text-slate-700">
                  {selectedAssessment.followUpActions.map((action, idx) => (
                    <li key={idx}>{action}</li>
                  ))}
                </ul>
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}

