import { useEffect, useMemo, useState } from "react";
import { Info } from "lucide-react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Legend,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { useDemo } from "../../demo/DemoContext";
import {
  analyzeCohortOverview,
  analyzeOfferingPerformance,
  analyzeSemesterPerformance,
} from "../../demo/demoCalculations";

type AnalysisTab = "overview" | "subject" | "semester";

function fmtPct(v: number | null): string {
  return v === null ? "Unavailable" : `${v}%`;
}

function fmtNum(v: number | null): string {
  return v === null ? "Unavailable" : String(v);
}

const OUTCOME_BADGE: Record<string, string> = {
  pass: "border-emerald-200 bg-emerald-50 text-emerald-800",
  fail: "border-red-200 bg-red-50 text-red-800",
  absent: "border-amber-200 bg-amber-50 text-amber-800",
  incomplete: "border-slate-200 bg-slate-100 text-slate-700",
};

export function EngineeringAnalysisPage() {
  const { config, dataset } = useDemo();
  const [activeTab, setActiveTab] = useState<AnalysisTab>("overview");

  // Subject-level filters
  const [subjSemesterFilter, setSubjSemesterFilter] = useState<string>("all");
  const [selectedSubjectCode, setSelectedSubjectCode] = useState<string>("all");
  const [selectedOfferingCode, setSelectedOfferingCode] = useState<string>(
    () => dataset.offerings[dataset.offerings.length - 1]?.offeringCode ?? ""
  );

  // Semester-level filter
  const [selectedSemesterId, setSelectedSemesterId] = useState<string>(
    () => dataset.semesters[dataset.semesters.length - 1]?.semesterId ?? ""
  );

  const overview = useMemo(
    () => analyzeCohortOverview(dataset, config),
    [dataset, config]
  );

  const filteredSubjects = useMemo(() => {
    if (subjSemesterFilter === "all") return dataset.subjects;
    const codes = new Set(
      dataset.offerings
        .filter((o) => o.semesterId === subjSemesterFilter)
        .map((o) => o.subjectCode)
    );
    return dataset.subjects.filter((s) => codes.has(s.subjectCode));
  }, [dataset.subjects, dataset.offerings, subjSemesterFilter]);

  const filteredOfferings = useMemo(() => {
    return dataset.offerings.filter((o) => {
      if (subjSemesterFilter !== "all" && o.semesterId !== subjSemesterFilter) return false;
      if (selectedSubjectCode !== "all" && o.subjectCode !== selectedSubjectCode) return false;
      return true;
    });
  }, [dataset.offerings, subjSemesterFilter, selectedSubjectCode]);

  useEffect(() => {
    if (selectedSubjectCode !== "all" && !filteredSubjects.some((s) => s.subjectCode === selectedSubjectCode)) {
      setSelectedSubjectCode("all");
    }
  }, [filteredSubjects, selectedSubjectCode]);

  useEffect(() => {
    if (filteredOfferings.length === 0) {
      setSelectedOfferingCode("");
      return;
    }
    if (!filteredOfferings.some((o) => o.offeringCode === selectedOfferingCode)) {
      setSelectedOfferingCode(filteredOfferings[0].offeringCode);
    }
  }, [filteredOfferings, selectedOfferingCode]);

  const offeringAnalysis = useMemo(
    () =>
      selectedOfferingCode
        ? analyzeOfferingPerformance(dataset, config, selectedOfferingCode)
        : null,
    [dataset, config, selectedOfferingCode]
  );

  const semesterAnalysis = useMemo(
    () =>
      selectedSemesterId
        ? analyzeSemesterPerformance(dataset, config, selectedSemesterId)
        : null,
    [dataset, config, selectedSemesterId]
  );

  const componentChartData = useMemo(() => {
    if (!offeringAnalysis) return [];
    return offeringAnalysis.componentRows
      .filter((c) => c.meanPct !== null)
      .map((c) => ({
        name: c.component.componentCode,
        label: c.component.label,
        meanPct: c.meanPct,
        scored: c.scoredCount,
      }));
  }, [offeringAnalysis]);

  const semesterComparisonChartData = useMemo(() => {
    return overview.semesterComparison
      .filter((s) => s.meanInternalPct !== null || s.meanAttendancePct !== null)
      .map((s) => ({
        label: s.label.replace(/\s*\(.*\)$/, ""),
        meanInternalPct: s.meanInternalPct,
        meanAttendancePct: s.meanAttendancePct,
      }));
  }, [overview.semesterComparison]);

  return (
    <div className="space-y-5">
      {/* Page Header */}
      <div>
        <h1 className="text-2xl font-semibold tracking-tight text-[#0F2747]">
          Performance Analysis
        </h1>
        <p className="text-sm text-slate-600 mt-0.5">
          Cohort, subject-offering, and semester analytics derived from live demonstration records. Missing values are excluded from averages rather than treated as zero.
        </p>
      </div>

      {/* Tabs */}
      <div className="border-b border-slate-200 flex gap-6">
        {(
          [
            { id: "overview", label: "Overview" },
            { id: "subject", label: "Subject-Level Analysis" },
            { id: "semester", label: "Semester-Level Analysis" },
          ] as const
        ).map((t) => (
          <button
            key={t.id}
            type="button"
            onClick={() => setActiveTab(t.id)}
            className={`pb-2.5 text-sm font-medium border-b-2 transition-colors whitespace-nowrap ${
              activeTab === t.id
                ? "border-[#0F2747] text-[#0F2747]"
                : "border-transparent text-slate-500 hover:text-slate-700"
            }`}
          >
            {t.label}
          </button>
        ))}
      </div>

      {/* ==================== TAB 1: OVERVIEW ==================== */}
      {activeTab === "overview" && (
        <div className="space-y-5">
          {/* Summary Strip */}
          <div className="grid grid-cols-2 lg:grid-cols-5 gap-3">
            <div className="rounded-lg border border-slate-200 bg-white px-4 py-3.5">
              <div className="text-xs text-slate-500">Students with Records</div>
              <div className="text-xl font-semibold tabular-nums text-[#0F2747] mt-1">
                {overview.studentsWithAcademicRecords}{" "}
                <span className="text-xs font-normal text-slate-500">/ {overview.totalStudents}</span>
              </div>
            </div>
            <div className="rounded-lg border border-slate-200 bg-white px-4 py-3.5">
              <div className="text-xs text-slate-500">Avg Internal Performance</div>
              <div className="text-xl font-semibold tabular-nums text-[#0F2747] mt-1">
                {fmtPct(overview.internalStats.mean)}
              </div>
              <div className="text-[11px] text-slate-500 mt-0.5">
                {overview.internalStats.count} student{overview.internalStats.count === 1 ? "" : "s"} with scored marks
              </div>
            </div>
            <div className="rounded-lg border border-slate-200 bg-white px-4 py-3.5">
              <div className="text-xs text-slate-500">Avg Attendance</div>
              <div className="text-xl font-semibold tabular-nums text-[#0F2747] mt-1">
                {fmtPct(overview.attendanceStats.mean)}
              </div>
              <div className="text-[11px] text-slate-500 mt-0.5">
                Latest snapshot per offering
              </div>
            </div>
            <div className="rounded-lg border border-slate-200 bg-white px-4 py-3.5">
              <div className="text-xs text-slate-500">Active Backlog Students</div>
              <div className="text-xl font-semibold tabular-nums text-[#0F2747] mt-1">
                {overview.studentsWithActiveBacklogs}
              </div>
              <div className="text-[11px] text-slate-500 mt-0.5">
                From declared term results
              </div>
            </div>
            <div className="rounded-lg border border-slate-200 bg-white px-4 py-3.5 col-span-2 lg:col-span-1">
              <div className="text-xs text-slate-500">Recorded Subject Outcomes</div>
              <div className="text-xl font-semibold tabular-nums text-[#0F2747] mt-1">
                {overview.subjectOutcomeCounts.totalRecorded > 0 ? (
                  <>
                    <span className="text-emerald-700">{overview.subjectOutcomeCounts.pass}P</span>
                    {" / "}
                    <span className="text-red-700">{overview.subjectOutcomeCounts.fail}F</span>
                  </>
                ) : (
                  "Unavailable"
                )}
              </div>
              <div className="text-[11px] text-slate-500 mt-0.5">
                {overview.subjectOutcomeCounts.totalRecorded} recorded outcome{overview.subjectOutcomeCounts.totalRecorded === 1 ? "" : "s"}
              </div>
            </div>
          </div>

          {/* Charts Row */}
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
            <div className="rounded-lg border border-slate-200 bg-white p-5">
              <h2 className="text-sm font-semibold text-[#0F2747]">
                Cohort Rule-Based Performance Distribution
              </h2>
              <p className="text-xs text-slate-500 mt-0.5 mb-4">
                Matches the Faculty Dashboard using the same shared calculation helper.
              </p>
              <div className="h-56">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart
                    data={overview.performanceDistribution}
                    layout="vertical"
                    margin={{ top: 4, right: 20, left: 10, bottom: 4 }}
                  >
                    <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" horizontal={false} />
                    <XAxis type="number" allowDecimals={false} tick={{ fontSize: 11, fill: "#64748B" }} />
                    <YAxis
                      type="category"
                      dataKey="level"
                      width={110}
                      tick={{ fontSize: 11, fill: "#334155" }}
                    />
                    <Tooltip
                      formatter={(val: number) => [`${val} student${val === 1 ? "" : "s"}`, "Count"]}
                      contentStyle={{ fontSize: 12, borderRadius: 8, borderColor: "#E2E8F0" }}
                    />
                    <Bar dataKey="count" radius={[0, 4, 4, 0]} barSize={22}>
                      {overview.performanceDistribution.map((entry) => (
                        <Cell key={entry.level} fill={entry.color} />
                      ))}
                    </Bar>
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </div>

            <div className="rounded-lg border border-slate-200 bg-white p-5">
              <h2 className="text-sm font-semibold text-[#0F2747]">
                Subject Offering Comparison
              </h2>
              <p className="text-xs text-slate-500 mt-0.5 mb-4">
                Mean internal performance (%) and latest attendance (%) for offerings with valid data.
              </p>
              {overview.subjectComparison.length === 0 ? (
                <div className="h-56 flex items-center justify-center text-xs text-slate-500 border border-dashed border-slate-200 rounded-md">
                  Insufficient recorded data for subject comparison.
                </div>
              ) : (
                <div className="h-56">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart
                      data={overview.subjectComparison}
                      margin={{ top: 4, right: 16, left: 0, bottom: 4 }}
                    >
                      <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" vertical={false} />
                      <XAxis dataKey="offeringCode" tick={{ fontSize: 10, fill: "#334155" }} />
                      <YAxis domain={[0, 100]} tick={{ fontSize: 11, fill: "#64748B" }} unit="%" />
                      <Tooltip
                        formatter={(val: number | string) =>
                          val === null || val === undefined ? ["Unavailable", ""] : [`${val}%`]
                        }
                        contentStyle={{ fontSize: 12, borderRadius: 8, borderColor: "#E2E8F0" }}
                      />
                      <Legend wrapperStyle={{ fontSize: 11 }} />
                      <Bar dataKey="meanInternalPct" name="Avg Internal %" fill="#0F2747" radius={[4, 4, 0, 0]} />
                      <Bar dataKey="meanAttendancePct" name="Avg Attendance %" fill="#2563EB" radius={[4, 4, 0, 0]} />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              )}
            </div>
          </div>

          {/* Semester Comparison (only shown when comparable) */}
          <div className="rounded-lg border border-slate-200 bg-white p-5 space-y-3">
            <div>
              <h2 className="text-sm font-semibold text-[#0F2747]">Semester Comparison</h2>
              <p className="text-xs text-slate-500 mt-0.5">
                Shown only when two or more semesters contain comparable calculated or declared metrics.
              </p>
            </div>
            {overview.hasComparableSemesters && semesterComparisonChartData.length >= 2 ? (
              <div className="grid grid-cols-1 lg:grid-cols-2 gap-4 items-center">
                <div className="h-52">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={semesterComparisonChartData} margin={{ top: 4, right: 16, left: 0, bottom: 4 }}>
                      <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" vertical={false} />
                      <XAxis dataKey="label" tick={{ fontSize: 11, fill: "#334155" }} />
                      <YAxis domain={[0, 100]} tick={{ fontSize: 11, fill: "#64748B" }} unit="%" />
                      <Tooltip contentStyle={{ fontSize: 12, borderRadius: 8, borderColor: "#E2E8F0" }} />
                      <Legend wrapperStyle={{ fontSize: 11 }} />
                      <Bar dataKey="meanInternalPct" name="Mean Internal %" fill="#0F2747" radius={[4, 4, 0, 0]} />
                      <Bar dataKey="meanAttendancePct" name="Mean Attendance %" fill="#059669" radius={[4, 4, 0, 0]} />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
                <div className="overflow-x-auto rounded-md border border-slate-200">
                  <table className="w-full text-left text-xs">
                    <thead className="bg-slate-50 border-b border-slate-200 text-slate-600">
                      <tr>
                        <th className="px-3 py-2 font-medium">Semester</th>
                        <th className="px-3 py-2 font-medium">Mean Internal</th>
                        <th className="px-3 py-2 font-medium">Mean Attendance</th>
                        <th className="px-3 py-2 font-medium">Declared Mean SGPA</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100">
                      {overview.semesterComparison.map((s) => (
                        <tr key={s.semesterId}>
                          <td className="px-3 py-2 font-medium text-slate-800">{s.label}</td>
                          <td className="px-3 py-2 tabular-nums text-slate-700">{fmtPct(s.meanInternalPct)}</td>
                          <td className="px-3 py-2 tabular-nums text-slate-700">{fmtPct(s.meanAttendancePct)}</td>
                          <td className="px-3 py-2 tabular-nums text-slate-700">
                            {s.meanSgpa !== null ? `${s.meanSgpa} (${s.declaredResultCount} decl.)` : "Unavailable"}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>
            ) : (
              <div className="rounded-md border border-dashed border-slate-200 px-4 py-6 text-center text-xs text-slate-500">
                Insufficient comparable data across multiple semesters to display a semester comparison.
              </div>
            )}
          </div>

          <div className="rounded-lg border border-blue-200 bg-blue-50/60 px-4 py-2.5 flex items-start gap-2.5 text-xs text-blue-900">
            <Info className="h-4 w-4 text-blue-700 shrink-0 mt-0.5" />
            <p>
              <strong>Provisional vs. Recorded:</strong> Internal percentages and alert categories are calculated from entered assessment and attendance records. Pass/fail counts come strictly from recorded outcome rows — missing outcomes are never treated as failures.
            </p>
          </div>
        </div>
      )}

      {/* ==================== TAB 2: SUBJECT-LEVEL ANALYSIS ==================== */}
      {activeTab === "subject" && (
        <div className="space-y-5">
          {/* Filters */}
          <div className="rounded-lg border border-slate-200 bg-white p-4 grid grid-cols-1 md:grid-cols-3 gap-3 text-xs">
            <label className="space-y-1">
              <span className="font-medium text-slate-700">Academic Semester</span>
              <select
                aria-label="Filter subject analysis by semester"
                value={subjSemesterFilter}
                onChange={(e) => setSubjSemesterFilter(e.target.value)}
                className="w-full rounded-md border border-slate-200 bg-white px-3 py-2 text-sm text-slate-800 focus:border-blue-500 focus:outline-none"
              >
                <option value="all">All Semesters</option>
                {dataset.semesters.map((s) => (
                  <option key={s.semesterId} value={s.semesterId}>
                    {s.label}
                  </option>
                ))}
              </select>
            </label>
            <label className="space-y-1">
              <span className="font-medium text-slate-700">Subject</span>
              <select
                aria-label="Filter subject analysis by subject"
                value={selectedSubjectCode}
                onChange={(e) => setSelectedSubjectCode(e.target.value)}
                className="w-full rounded-md border border-slate-200 bg-white px-3 py-2 text-sm text-slate-800 focus:border-blue-500 focus:outline-none"
              >
                <option value="all">All Subjects</option>
                {filteredSubjects.map((s) => (
                  <option key={s.subjectCode} value={s.subjectCode}>
                    {s.subjectCode} — {s.subjectName}
                  </option>
                ))}
              </select>
            </label>
            <label className="space-y-1">
              <span className="font-medium text-slate-700">Offering</span>
              <select
                aria-label="Select course offering"
                value={selectedOfferingCode}
                onChange={(e) => setSelectedOfferingCode(e.target.value)}
                disabled={filteredOfferings.length === 0}
                className="w-full rounded-md border border-slate-200 bg-white px-3 py-2 text-sm text-slate-800 focus:border-blue-500 focus:outline-none disabled:bg-slate-50"
              >
                {filteredOfferings.length === 0 ? (
                  <option value="">No offerings match filter</option>
                ) : (
                  filteredOfferings.map((o) => {
                    const subj = dataset.subjects.find((s) => s.subjectCode === o.subjectCode);
                    return (
                      <option key={o.offeringCode} value={o.offeringCode}>
                        {o.offeringCode} — {subj?.subjectName ?? o.subjectCode} (Sec {o.sectionCode})
                      </option>
                    );
                  })
                )}
              </select>
            </label>
          </div>

          {!offeringAnalysis ? (
            <div className="rounded-lg border border-slate-200 bg-white px-6 py-10 text-center text-sm text-slate-500">
              No course offering matches the selected filters.
            </div>
          ) : (
            <>
              {/* Stats Strip */}
              <div className="grid grid-cols-2 lg:grid-cols-4 gap-3">
                <div className="rounded-lg border border-slate-200 bg-white px-4 py-3.5">
                  <div className="text-xs text-slate-500">Internal % (Mean / Median)</div>
                  <div className="text-lg font-semibold tabular-nums text-[#0F2747] mt-1">
                    {offeringAnalysis.internalStats.count > 0
                      ? `${offeringAnalysis.internalStats.mean}% / ${offeringAnalysis.internalStats.median}%`
                      : "Unavailable"}
                  </div>
                  <div className="text-[11px] text-slate-500 mt-0.5">
                    {offeringAnalysis.internalStats.count} of {offeringAnalysis.studentRows.length} scored
                  </div>
                </div>
                <div className="rounded-lg border border-slate-200 bg-white px-4 py-3.5">
                  <div className="text-xs text-slate-500">Attendance (Mean / Median)</div>
                  <div className="text-lg font-semibold tabular-nums text-[#0F2747] mt-1">
                    {offeringAnalysis.attendanceStats.count > 0
                      ? `${offeringAnalysis.attendanceStats.mean}% / ${offeringAnalysis.attendanceStats.median}%`
                      : "Unavailable"}
                  </div>
                  <div className="text-[11px] text-slate-500 mt-0.5">
                    Excludes zero conducted classes
                  </div>
                </div>
                <div className="rounded-lg border border-slate-200 bg-white px-4 py-3.5">
                  <div className="text-xs text-slate-500">External % (Mean / Median)</div>
                  <div className="text-lg font-semibold tabular-nums text-[#0F2747] mt-1">
                    {offeringAnalysis.externalStats.count > 0
                      ? `${offeringAnalysis.externalStats.mean}% / ${offeringAnalysis.externalStats.median}%`
                      : "Not recorded"}
                  </div>
                  <div className="text-[11px] text-slate-500 mt-0.5">
                    Weights: {offeringAnalysis.offering.internalWeightPct ?? config.internalWeightPct}% int / {offeringAnalysis.offering.externalWeightPct ?? config.externalWeightPct}% ext
                  </div>
                </div>
                <div className="rounded-lg border border-slate-200 bg-white px-4 py-3.5">
                  <div className="text-xs text-slate-500">Recorded Outcomes</div>
                  <div className="text-sm font-semibold tabular-nums text-slate-800 mt-1.5">
                    <span className="text-emerald-700">{offeringAnalysis.outcomeCounts.pass} Pass</span>
                    {" · "}
                    <span className="text-red-700">{offeringAnalysis.outcomeCounts.fail} Fail</span>
                    {" · "}
                    <span className="text-slate-500">{offeringAnalysis.outcomeCounts.notRecorded} Pending</span>
                  </div>
                  <div className="text-[11px] text-slate-500 mt-0.5">
                    Missing outcomes not counted as fail
                  </div>
                </div>
              </div>

              {/* Charts Row */}
              <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
                <div className="rounded-lg border border-slate-200 bg-white p-5">
                  <h2 className="text-sm font-semibold text-[#0F2747]">
                    Assessment Component Comparison
                  </h2>
                  <p className="text-xs text-slate-500 mt-0.5 mb-4">
                    Mean percentage per component (uses latest attempt per student; retakes not double-counted).
                  </p>
                  {componentChartData.length === 0 ? (
                    <div className="h-52 flex items-center justify-center text-xs text-slate-500 border border-dashed border-slate-200 rounded-md">
                      No scored component attempts recorded for this offering yet.
                    </div>
                  ) : (
                    <div className="h-52">
                      <ResponsiveContainer width="100%" height="100%">
                        <BarChart data={componentChartData} margin={{ top: 4, right: 16, left: 0, bottom: 4 }}>
                          <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" vertical={false} />
                          <XAxis dataKey="name" tick={{ fontSize: 11, fill: "#334155" }} />
                          <YAxis domain={[0, 100]} tick={{ fontSize: 11, fill: "#64748B" }} unit="%" />
                          <Tooltip
                            formatter={(val: number) => [`${val}%`, "Mean %"]}
                            contentStyle={{ fontSize: 12, borderRadius: 8, borderColor: "#E2E8F0" }}
                          />
                          <Bar dataKey="meanPct" fill="#0F2747" radius={[4, 4, 0, 0]} barSize={32} />
                        </BarChart>
                      </ResponsiveContainer>
                    </div>
                  )}
                </div>

                <div className="rounded-lg border border-slate-200 bg-white p-5">
                  <h2 className="text-sm font-semibold text-[#0F2747]">
                    Internal Performance Distribution
                  </h2>
                  <p className="text-xs text-slate-500 mt-0.5 mb-4">
                    Distribution across students with scored internal assessments ({offeringAnalysis.internalStats.count} students).
                  </p>
                  {offeringAnalysis.internalStats.count === 0 ? (
                    <div className="h-52 flex items-center justify-center text-xs text-slate-500 border border-dashed border-slate-200 rounded-md">
                      No internal scores available to plot.
                    </div>
                  ) : (
                    <div className="h-52">
                      <ResponsiveContainer width="100%" height="100%">
                        <BarChart data={offeringAnalysis.internalDistribution} margin={{ top: 4, right: 16, left: 0, bottom: 4 }}>
                          <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" vertical={false} />
                          <XAxis dataKey="label" tick={{ fontSize: 11, fill: "#334155" }} />
                          <YAxis allowDecimals={false} tick={{ fontSize: 11, fill: "#64748B" }} />
                          <Tooltip
                            formatter={(val: number) => [`${val} student${val === 1 ? "" : "s"}`, "Count"]}
                            contentStyle={{ fontSize: 12, borderRadius: 8, borderColor: "#E2E8F0" }}
                          />
                          <Bar dataKey="count" radius={[4, 4, 0, 0]} barSize={34}>
                            {offeringAnalysis.internalDistribution.map((b) => (
                              <Cell key={b.label} fill={b.color} />
                            ))}
                          </Bar>
                        </BarChart>
                      </ResponsiveContainer>
                    </div>
                  )}
                </div>
              </div>

              {/* Component Stats Table */}
              <div className="rounded-lg border border-slate-200 bg-white overflow-hidden">
                <div className="px-4 py-3 border-b border-slate-200">
                  <h2 className="text-sm font-semibold text-[#0F2747]">Component Statistics</h2>
                </div>
                <div className="overflow-x-auto">
                  <table className="w-full text-left text-xs">
                    <thead className="bg-slate-50 border-b border-slate-200 text-slate-600">
                      <tr>
                        <th className="px-4 py-2 font-medium">Component</th>
                        <th className="px-3 py-2 font-medium">Max</th>
                        <th className="px-3 py-2 font-medium">Scored / Non-Scored</th>
                        <th className="px-3 py-2 font-medium">Mean Score</th>
                        <th className="px-3 py-2 font-medium">Median Score</th>
                        <th className="px-4 py-2 font-medium">Mean %</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100">
                      {offeringAnalysis.componentRows.length === 0 ? (
                        <tr>
                          <td colSpan={6} className="px-4 py-6 text-center text-slate-500">
                            No components configured for this offering.
                          </td>
                        </tr>
                      ) : (
                        offeringAnalysis.componentRows.map((c) => (
                          <tr key={c.component.componentCode}>
                            <td className="px-4 py-2.5 text-slate-800">
                              <span className="font-mono font-medium">{c.component.componentCode}</span>
                              {" — "}
                              {c.component.label}
                            </td>
                            <td className="px-3 py-2.5 tabular-nums text-slate-700">{c.component.maxScore}</td>
                            <td className="px-3 py-2.5 tabular-nums text-slate-700">
                              {c.scoredCount} / {c.nonScoredOrMissingCount}
                            </td>
                            <td className="px-3 py-2.5 tabular-nums text-slate-700">{fmtNum(c.scoreStats.mean)}</td>
                            <td className="px-3 py-2.5 tabular-nums text-slate-700">{fmtNum(c.scoreStats.median)}</td>
                            <td className="px-4 py-2.5 tabular-nums text-slate-700">{fmtPct(c.meanPct)}</td>
                          </tr>
                        ))
                      )}
                    </tbody>
                  </table>
                </div>
              </div>

              {/* Student-wise Table */}
              <div className="rounded-lg border border-slate-200 bg-white overflow-hidden">
                <div className="px-4 py-3 border-b border-slate-200">
                  <h2 className="text-sm font-semibold text-[#0F2747]">
                    Student-Wise Performance ({offeringAnalysis.offering.offeringCode})
                  </h2>
                  <p className="text-[11px] text-slate-500">
                    Combined % and grade are calculated provisionally only when both internal and external marks exist.
                  </p>
                </div>
                <div className="overflow-x-auto">
                  <table className="w-full text-left text-xs">
                    <thead className="bg-slate-50 border-b border-slate-200 text-slate-600">
                      <tr>
                        <th className="px-4 py-2.5 font-medium">Student ID</th>
                        <th className="px-3 py-2.5 font-medium">Internal %</th>
                        <th className="px-3 py-2.5 font-medium">Attendance</th>
                        <th className="px-3 py-2.5 font-medium">External</th>
                        <th className="px-3 py-2.5 font-medium">Provisional Combined</th>
                        <th className="px-4 py-2.5 font-medium">Recorded Outcome</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100">
                      {offeringAnalysis.studentRows.length === 0 ? (
                        <tr>
                          <td colSpan={6} className="px-4 py-6 text-center text-slate-500">
                            No enrolled or recorded students found for this offering.
                          </td>
                        </tr>
                      ) : (
                        offeringAnalysis.studentRows.map((row) => (
                          <tr key={row.student.anonymousStudentId} className="hover:bg-slate-50/60">
                            <td className="px-4 py-2.5 font-mono text-[11px] font-medium text-slate-900">
                              {row.student.anonymousStudentId}
                            </td>
                            <td className="px-3 py-2.5 tabular-nums text-slate-700">
                              {row.internalPct !== null
                                ? `${row.internalPct}% (${row.scoredComponentsCount}/${row.totalInternalComponentsCount})`
                                : `Unavailable (0/${row.totalInternalComponentsCount})`}
                            </td>
                            <td className="px-3 py-2.5 tabular-nums text-slate-700">
                              {row.attendancePct !== null
                                ? `${row.attendancePct}%`
                                : row.hasAttendanceSnapshot && row.classesConducted === 0
                                ? "N/A (0 conducted)"
                                : "No snapshot"}
                            </td>
                            <td className="px-3 py-2.5 tabular-nums text-slate-700">
                              {row.externalScore !== null && row.externalMax !== null
                                ? `${row.externalScore}/${row.externalMax} (${row.externalPct}%)`
                                : "Not recorded"}
                            </td>
                            <td className="px-3 py-2.5 tabular-nums text-slate-700">
                              {row.provisionalCombinedPct !== null
                                ? `${row.provisionalCombinedPct}% (${row.gradeLabel ?? "—"})`
                                : "Incomplete inputs"}
                            </td>
                            <td className="px-4 py-2.5 whitespace-nowrap">
                              {row.recordedOutcome ? (
                                <span
                                  className={`inline-flex rounded-full border px-2 py-0.5 text-[10px] font-medium capitalize ${
                                    OUTCOME_BADGE[row.recordedOutcome.resultStatus] ??
                                    "border-slate-200 bg-slate-100 text-slate-700"
                                  }`}
                                >
                                  {row.recordedOutcome.resultStatus}
                                </span>
                              ) : (
                                <span className="text-[11px] text-slate-400">Not recorded</span>
                              )}
                            </td>
                          </tr>
                        ))
                      )}
                    </tbody>
                  </table>
                </div>
              </div>
            </>
          )}
        </div>
      )}

      {/* ==================== TAB 3: SEMESTER-LEVEL ANALYSIS ==================== */}
      {activeTab === "semester" && (
        <div className="space-y-5">
          <div className="rounded-lg border border-slate-200 bg-white p-4 max-w-sm text-xs">
            <label className="space-y-1 block">
              <span className="font-medium text-slate-700">Academic Semester</span>
              <select
                aria-label="Select semester for analysis"
                value={selectedSemesterId}
                onChange={(e) => setSelectedSemesterId(e.target.value)}
                className="w-full rounded-md border border-slate-200 bg-white px-3 py-2 text-sm text-slate-800 focus:border-blue-500 focus:outline-none"
              >
                {dataset.semesters.map((s) => (
                  <option key={s.semesterId} value={s.semesterId}>
                    {s.label}
                  </option>
                ))}
              </select>
            </label>
          </div>

          {!semesterAnalysis ? (
            <div className="rounded-lg border border-slate-200 bg-white px-6 py-10 text-center text-sm text-slate-500">
              Select a valid academic semester.
            </div>
          ) : (
            <>
              <div className="grid grid-cols-2 lg:grid-cols-5 gap-3">
                <div className="rounded-lg border border-slate-200 bg-white px-4 py-3.5">
                  <div className="text-xs text-slate-500">Declared Results</div>
                  <div className="text-lg font-semibold tabular-nums text-[#0F2747] mt-1">
                    {semesterAnalysis.declaredResultCount}{" "}
                    <span className="text-xs font-normal text-slate-500">
                      / {semesterAnalysis.studentRows.length}
                    </span>
                  </div>
                  <div className="text-[11px] text-slate-500 mt-0.5">
                    {semesterAnalysis.undeclaredResultCount} pending/undeclared
                  </div>
                </div>
                <div className="rounded-lg border border-slate-200 bg-white px-4 py-3.5">
                  <div className="text-xs text-slate-500">SGPA (Mean / Median)</div>
                  <div className="text-lg font-semibold tabular-nums text-[#0F2747] mt-1">
                    {semesterAnalysis.sgpaStats.count > 0
                      ? `${semesterAnalysis.sgpaStats.mean} / ${semesterAnalysis.sgpaStats.median}`
                      : "Unavailable"}
                  </div>
                  <div className="text-[11px] text-slate-500 mt-0.5">
                    Declared results only
                  </div>
                </div>
                <div className="rounded-lg border border-slate-200 bg-white px-4 py-3.5">
                  <div className="text-xs text-slate-500">Credits Earned / Reg</div>
                  <div className="text-lg font-semibold tabular-nums text-[#0F2747] mt-1">
                    {semesterAnalysis.totalCreditsRegistered !== null
                      ? `${semesterAnalysis.totalCreditsEarned} / ${semesterAnalysis.totalCreditsRegistered}`
                      : "Unavailable"}
                  </div>
                  <div className="text-[11px] text-slate-500 mt-0.5">
                    Across declared records
                  </div>
                </div>
                <div className="rounded-lg border border-slate-200 bg-white px-4 py-3.5">
                  <div className="text-xs text-slate-500">Recorded Subjects</div>
                  <div className="text-lg font-semibold tabular-nums text-[#0F2747] mt-1">
                    {semesterAnalysis.totalSubjectsPassed + semesterAnalysis.totalSubjectsFailed > 0 ? (
                      <>
                        <span className="text-emerald-700">{semesterAnalysis.totalSubjectsPassed}P</span>
                        {" / "}
                        <span className="text-red-700">{semesterAnalysis.totalSubjectsFailed}F</span>
                      </>
                    ) : (
                      "Not recorded"
                    )}
                  </div>
                  <div className="text-[11px] text-slate-500 mt-0.5">
                    From subject outcome rows
                  </div>
                </div>
                <div className="rounded-lg border border-slate-200 bg-white px-4 py-3.5 col-span-2 lg:col-span-1">
                  <div className="text-xs text-slate-500">Backlog Students</div>
                  <div className="text-lg font-semibold tabular-nums text-[#0F2747] mt-1">
                    {semesterAnalysis.studentsWithBacklogsCount !== null
                      ? semesterAnalysis.studentsWithBacklogsCount
                      : "Unavailable"}
                  </div>
                  <div className="text-[11px] text-slate-500 mt-0.5">
                    CGPA not computed (policy required)
                  </div>
                </div>
              </div>

              {/* Distribution */}
              <div className="rounded-lg border border-slate-200 bg-white p-5">
                <h2 className="text-sm font-semibold text-[#0F2747]">
                  Semester Provisional Internal Distribution
                </h2>
                <p className="text-xs text-slate-500 mt-0.5 mb-4">
                  Students grouped by mean internal % across offerings in {semesterAnalysis.semester.label} ({semesterAnalysis.internalStats.count} student{semesterAnalysis.internalStats.count === 1 ? "" : "s"} with marks).
                </p>
                {semesterAnalysis.internalStats.count === 0 ? (
                  <div className="h-52 flex items-center justify-center text-xs text-slate-500 border border-dashed border-slate-200 rounded-md">
                    No internal scores recorded for this semester yet.
                  </div>
                ) : (
                  <div className="h-52">
                    <ResponsiveContainer width="100%" height="100%">
                      <BarChart data={semesterAnalysis.internalDistribution} margin={{ top: 4, right: 16, left: 0, bottom: 4 }}>
                        <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" vertical={false} />
                        <XAxis dataKey="label" tick={{ fontSize: 11, fill: "#334155" }} />
                        <YAxis allowDecimals={false} tick={{ fontSize: 11, fill: "#64748B" }} />
                        <Tooltip
                          formatter={(val: number) => [`${val} student${val === 1 ? "" : "s"}`, "Count"]}
                          contentStyle={{ fontSize: 12, borderRadius: 8, borderColor: "#E2E8F0" }}
                        />
                        <Bar dataKey="count" radius={[4, 4, 0, 0]} barSize={38}>
                          {semesterAnalysis.internalDistribution.map((b) => (
                            <Cell key={b.label} fill={b.color} />
                          ))}
                        </Bar>
                      </BarChart>
                    </ResponsiveContainer>
                  </div>
                )}
              </div>

              {/* Student-wise Semester Table */}
              <div className="rounded-lg border border-slate-200 bg-white overflow-hidden">
                <div className="px-4 py-3 border-b border-slate-200">
                  <h2 className="text-sm font-semibold text-[#0F2747]">
                    Student-Wise Semester Performance
                  </h2>
                </div>
                <div className="overflow-x-auto">
                  <table className="w-full text-left text-xs">
                    <thead className="bg-slate-50 border-b border-slate-200 text-slate-600">
                      <tr>
                        <th className="px-4 py-2.5 font-medium">Student ID</th>
                        <th className="px-3 py-2.5 font-medium">Provisional Internal</th>
                        <th className="px-3 py-2.5 font-medium">Attendance</th>
                        <th className="px-3 py-2.5 font-medium">Declared SGPA</th>
                        <th className="px-3 py-2.5 font-medium">Credits (E/R)</th>
                        <th className="px-3 py-2.5 font-medium">Subjects (P/F/NR)</th>
                        <th className="px-3 py-2.5 font-medium">Active Backlogs</th>
                        <th className="px-4 py-2.5 font-medium">Result Status</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100">
                      {semesterAnalysis.studentRows.length === 0 ? (
                        <tr>
                          <td colSpan={8} className="px-4 py-6 text-center text-slate-500">
                            No students have records for this semester.
                          </td>
                        </tr>
                      ) : (
                        semesterAnalysis.studentRows.map((r) => (
                          <tr key={r.student.anonymousStudentId} className="hover:bg-slate-50/60">
                            <td className="px-4 py-2.5 font-mono text-[11px] font-medium text-slate-900">
                              {r.student.anonymousStudentId}
                            </td>
                            <td className="px-3 py-2.5 tabular-nums text-slate-700">
                              {fmtPct(r.provisionalInternalPct)}
                            </td>
                            <td className="px-3 py-2.5 tabular-nums text-slate-700">
                              {fmtPct(r.attendancePct)}
                            </td>
                            <td className="px-3 py-2.5 tabular-nums text-slate-700">
                              {r.sgpa !== null ? r.sgpa : "Not declared"}
                            </td>
                            <td className="px-3 py-2.5 tabular-nums text-slate-700">
                              {r.creditsRegistered !== null
                                ? `${r.creditsEarned} / ${r.creditsRegistered}`
                                : "—"}
                            </td>
                            <td className="px-3 py-2.5 tabular-nums text-slate-700">
                              {r.subjectsPassed} / {r.subjectsFailed} / {r.subjectsNotRecorded}
                            </td>
                            <td className="px-3 py-2.5 tabular-nums text-slate-700">
                              {r.activeBacklogs !== null ? r.activeBacklogs : "—"}
                            </td>
                            <td className="px-4 py-2.5 text-[11px] whitespace-nowrap">
                              {r.declaredResult ? (
                                <span className="inline-flex rounded-full border border-emerald-200 bg-emerald-50 px-2 py-0.5 font-medium text-emerald-800">
                                  Declared (Rev #{r.declaredResult.revisionSeq})
                                </span>
                              ) : (
                                <span className="text-slate-400">Pending / Undeclared</span>
                              )}
                            </td>
                          </tr>
                        ))
                      )}
                    </tbody>
                  </table>
                </div>
              </div>

              <div className="rounded-lg border border-slate-200 bg-slate-50 px-4 py-2.5 text-xs text-slate-600">
                <strong>CGPA Note:</strong> Cumulative GPA (CGPA) is intentionally not computed here because complete multi-semester declared results and an approved institutional aggregation policy are required.
              </div>
            </>
          )}
        </div>
      )}
    </div>
  );
}

