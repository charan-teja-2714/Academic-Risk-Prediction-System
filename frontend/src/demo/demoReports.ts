/**
 * Pure report builders and RFC-4180 CSV export utilities (FD-8).
 *
 * - Reuses existing FD-2/FD-6/FD-7 calculation helpers with ZERO duplicated logic.
 * - Preserves explicit `0` vs blank/`null` (`""` in CSV, never fabricating `0`).
 * - Exports strictly pseudonymous IDs and academic fields (zero PII).
 */

import {
  analyzeCohortOverview,
  analyzeOfferingPerformance,
  analyzeSemesterPerformance,
  assessCohortRisk,
  calculateAttendancePercentage,
  selectLatestAttendanceSnapshots,
  type AlertLevel,
} from "./demoCalculations";
import type { DemoAcademicConfig } from "./demoConfig";
import type { DemoDataset } from "./demoData";

export type ReportType =
  | "academic_overview"
  | "subject_performance"
  | "semester_performance"
  | "student_risk_summary"
  | "attendance_summary";

export type CsvPrimitive = string | number | boolean | null | undefined;

export interface ReportColumn {
  key: string;
  label: string;
}

export interface GeneratedReport {
  reportType: ReportType;
  title: string;
  subtitle: string;
  filenameSlug: string;
  columns: ReportColumn[];
  rows: Array<Record<string, CsvPrimitive>>;
  summaryMetrics: Array<{ label: string; value: string }>;
  notes: string[];
}

export function escapeCsvCell(value: CsvPrimitive): string {
  if (value === null || value === undefined) return "";
  const str = typeof value === "boolean" ? (value ? "TRUE" : "FALSE") : String(value);
  if (/[",\r\n]/.test(str)) {
    return `"${str.replace(/"/g, '""')}"`;
  }
  return str;
}

export function buildCsvString(
  columns: ReportColumn[],
  rows: Array<Record<string, CsvPrimitive>>
): string {
  const headerLine = columns.map((c) => escapeCsvCell(c.label)).join(",");
  const dataLines = rows.map((row) =>
    columns.map((c) => escapeCsvCell(row[c.key])).join(",")
  );
  return [headerLine, ...dataLines].join("\r\n");
}

export function buildReportFilename(slug: string): string {
  const clean = slug
    .trim()
    .replace(/[^a-zA-Z0-9_-]+/g, "_")
    .replace(/^_+|_+$/g, "")
    .toLowerCase();
  return `${clean || "academic_report"}_demo.csv`;
}

export function triggerBrowserCsvDownload(filename: string, csvContent: string): boolean {
  if (typeof document === "undefined" || typeof URL === "undefined" || typeof URL.createObjectURL !== "function") {
    return false;
  }
  const blob = new Blob([csvContent], { type: "text/csv;charset=utf-8;" });
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  try {
    link.href = url;
    link.setAttribute("download", filename);
    link.style.display = "none";
    document.body.appendChild(link);
    link.click();
    return true;
  } finally {
    if (link.parentNode) link.parentNode.removeChild(link);
    URL.revokeObjectURL(url);
  }
}

export function buildAcademicOverviewReport(
  dataset: DemoDataset,
  config: DemoAcademicConfig
): GeneratedReport {
  const overview = analyzeCohortOverview(dataset, config);
  const columns: ReportColumn[] = [
    { key: "student_id", label: "Anonymous Student ID" },
    { key: "programme_code", label: "Programme" },
    { key: "department_code", label: "Department" },
    { key: "current_semester", label: "Current Semester" },
    { key: "attendance_pct", label: "Attendance %" },
    { key: "internal_pct", label: "Provisional Internal %" },
    { key: "scored_components", label: "Scored Components" },
    { key: "total_internal_components", label: "Total Internal Components" },
    { key: "active_backlogs", label: "Active Backlogs" },
    { key: "alert_category", label: "Rule-Based Category" },
  ];

  const rows = overview.cohortSummaries.map((s) => ({
    student_id: s.student.anonymousStudentId,
    programme_code: s.student.programmeCode,
    department_code: s.student.departmentCode,
    current_semester: s.student.currentSemesterId,
    attendance_pct: s.attendancePct,
    internal_pct: s.internalPct,
    scored_components: s.scoredComponentsCount,
    total_internal_components: s.totalInternalComponentsCount,
    active_backlogs: s.activeBacklogs,
    alert_category: s.alert.level,
  }));

  const insufficientCount =
    overview.performanceDistribution.find((d) => d.level === "Insufficient Data")?.count ?? 0;

  return {
    reportType: "academic_overview",
    title: "Academic Overview Report",
    subtitle: "Demonstration cohort rollup matching the Faculty Dashboard and Overview analysis tab.",
    filenameSlug: "academic_overview_report",
    columns,
    rows,
    summaryMetrics: [
      { label: "Total Students", value: String(overview.totalStudents) },
      { label: "Total Subjects", value: String(dataset.subjects.length) },
      { label: "Avg Attendance", value: overview.attendanceStats.mean !== null ? `${overview.attendanceStats.mean}%` : "Unavailable" },
      { label: "Avg Internal", value: overview.internalStats.mean !== null ? `${overview.internalStats.mean}%` : "Unavailable" },
      {
        label: "Recorded Outcomes",
        value:
          overview.subjectOutcomeCounts.totalRecorded > 0
            ? `${overview.subjectOutcomeCounts.pass} Pass / ${overview.subjectOutcomeCounts.fail} Fail`
            : "None recorded",
      },
      { label: "Insufficient Data", value: String(insufficientCount) },
    ],
    notes: [
      "Internal % and attendance % are calculated from latest valid records only; blank cells indicate missing/unavailable values (not zero).",
      "Recorded pass/fail counts reflect historical outcome rows only; missing outcomes are never treated as failures.",
    ],
  };
}

export function buildSubjectPerformanceReport(
  dataset: DemoDataset,
  config: DemoAcademicConfig,
  offeringCode: string
): GeneratedReport {
  const analysis = analyzeOfferingPerformance(dataset, config, offeringCode);
  const columns: ReportColumn[] = [
    { key: "student_id", label: "Anonymous Student ID" },
    { key: "offering_code", label: "Offering Code" },
    { key: "internal_pct", label: "Provisional Internal %" },
    { key: "scored_components", label: "Scored Components" },
    { key: "total_internal_components", label: "Total Internal Components" },
    { key: "attendance_pct", label: "Latest Attendance %" },
    { key: "classes_conducted", label: "Classes Conducted" },
    { key: "external_score", label: "Recorded External Score" },
    { key: "external_max", label: "External Max" },
    { key: "provisional_combined_pct", label: "Provisional Combined %" },
    { key: "recorded_outcome", label: "Recorded Final Outcome" },
    { key: "outcome_date", label: "Outcome Recorded Date" },
  ];

  if (!analysis) {
    return {
      reportType: "subject_performance",
      title: "Subject Performance Report",
      subtitle: "No offering selected or available for the chosen filters.",
      filenameSlug: "subject_performance_none",
      columns,
      rows: [],
      summaryMetrics: [{ label: "Enrolled Students", value: "0" }],
      notes: ["Select a valid subject offering to generate this report."],
    };
  }

  const rows = analysis.studentRows.map((r) => ({
    student_id: r.student.anonymousStudentId,
    offering_code: analysis.offering.offeringCode,
    internal_pct: r.internalPct,
    scored_components: r.scoredComponentsCount,
    total_internal_components: r.totalInternalComponentsCount,
    attendance_pct: r.attendancePct,
    classes_conducted: r.classesConducted,
    external_score: r.externalScore,
    external_max: r.externalMax,
    provisional_combined_pct: r.provisionalCombinedPct,
    recorded_outcome: r.recordedOutcome?.resultStatus ?? null,
    outcome_date: r.recordedOutcome?.outcomeRecordedDate ?? null,
  }));

  return {
    reportType: "subject_performance",
    title: `Subject Performance Report — ${analysis.offering.offeringCode}`,
    subtitle: `${analysis.subject?.subjectName ?? analysis.offering.subjectCode} · ${analysis.semester?.label ?? analysis.offering.semesterId} · Section ${analysis.offering.sectionCode}`,
    filenameSlug: `subject_performance_${analysis.offering.offeringCode}`,
    columns,
    rows,
    summaryMetrics: [
      { label: "Students", value: String(analysis.studentRows.length) },
      { label: "Mean Internal", value: analysis.internalStats.mean !== null ? `${analysis.internalStats.mean}%` : "Unavailable" },
      { label: "Mean Attendance", value: analysis.attendanceStats.mean !== null ? `${analysis.attendanceStats.mean}%` : "Unavailable" },
      { label: "Recorded Pass / Fail", value: `${analysis.outcomeCounts.pass} / ${analysis.outcomeCounts.fail}` },
      { label: "Pending / Not Recorded", value: String(analysis.outcomeCounts.notRecorded) },
    ],
    notes: [
      "Provisional combined % is calculated only when both internal and external marks exist, keeping recorded final outcomes separate.",
      "Retake attempts use the latest attempt per component without double-counting.",
    ],
  };
}

export function buildSemesterPerformanceReport(
  dataset: DemoDataset,
  config: DemoAcademicConfig,
  semesterId: string
): GeneratedReport {
  const analysis = analyzeSemesterPerformance(dataset, config, semesterId);
  const columns: ReportColumn[] = [
    { key: "student_id", label: "Anonymous Student ID" },
    { key: "semester_id", label: "Semester" },
    { key: "result_status", label: "Result Declaration Status" },
    { key: "revision_seq", label: "Revision Seq" },
    { key: "declared_sgpa", label: "Declared SGPA" },
    { key: "credits_registered", label: "Credits Registered" },
    { key: "credits_earned", label: "Credits Earned" },
    { key: "active_backlogs", label: "Active Backlogs After Term" },
    { key: "subjects_passed", label: "Recorded Subjects Passed" },
    { key: "subjects_failed", label: "Recorded Subjects Failed" },
    { key: "subjects_not_recorded", label: "Subjects Not Recorded" },
    { key: "provisional_internal_pct", label: "Provisional Internal %" },
    { key: "attendance_pct", label: "Latest Attendance %" },
  ];

  if (!analysis) {
    return {
      reportType: "semester_performance",
      title: "Semester Performance Report",
      subtitle: "No semester selected.",
      filenameSlug: "semester_performance_none",
      columns,
      rows: [],
      summaryMetrics: [{ label: "Students", value: "0" }],
      notes: ["Select a valid academic semester to generate this report."],
    };
  }

  const rows = analysis.studentRows.map((r) => ({
    student_id: r.student.anonymousStudentId,
    semester_id: analysis.semester.semesterId,
    result_status: r.declaredResult ? "Declared" : "Pending / Undeclared",
    revision_seq: r.declaredResult?.revisionSeq ?? null,
    declared_sgpa: r.sgpa,
    credits_registered: r.creditsRegistered,
    credits_earned: r.creditsEarned,
    active_backlogs: r.activeBacklogs,
    subjects_passed: r.subjectsPassed,
    subjects_failed: r.subjectsFailed,
    subjects_not_recorded: r.subjectsNotRecorded,
    provisional_internal_pct: r.provisionalInternalPct,
    attendance_pct: r.attendancePct,
  }));

  return {
    reportType: "semester_performance",
    title: `Semester Performance Report — ${analysis.semester.label}`,
    subtitle: `${analysis.offeringCount} offering(s) · Declared results use latest revision sequence only.`,
    filenameSlug: `semester_performance_${analysis.semester.semesterId}`,
    columns,
    rows,
    summaryMetrics: [
      { label: "Students", value: String(analysis.studentRows.length) },
      { label: "Declared / Pending", value: `${analysis.declaredResultCount} / ${analysis.undeclaredResultCount}` },
      { label: "Mean SGPA", value: analysis.sgpaStats.mean !== null ? String(analysis.sgpaStats.mean) : "Unavailable" },
      {
        label: "Credits Earned / Reg",
        value: analysis.totalCreditsRegistered !== null ? `${analysis.totalCreditsEarned} / ${analysis.totalCreditsRegistered}` : "Unavailable",
      },
      { label: "Backlog Students", value: analysis.studentsWithBacklogsCount !== null ? String(analysis.studentsWithBacklogsCount) : "Unavailable" },
    ],
    notes: [
      "CGPA is intentionally not computed without multi-term declared results and an approved institutional aggregation policy.",
      "Blank SGPA/credit cells represent undeclared results and are never filled with zero.",
    ],
  };
}

export function buildStudentRiskSummaryReport(
  dataset: DemoDataset,
  config: DemoAcademicConfig,
  categoryFilter: "all" | AlertLevel = "all"
): GeneratedReport {
  const cohort = assessCohortRisk(dataset, config);
  const filtered =
    categoryFilter === "all"
      ? cohort.assessments
      : cohort.assessments.filter((a) => a.level === categoryFilter);

  const columns: ReportColumn[] = [
    { key: "student_id", label: "Anonymous Student ID" },
    { key: "current_semester", label: "Current Semester" },
    { key: "risk_category", label: "Rule-Based Category" },
    { key: "triggered_count", label: "Triggered Indicators" },
    { key: "key_reasons", label: "Key Reasons" },
    { key: "attendance_pct", label: "Latest Attendance %" },
    { key: "internal_pct", label: "Provisional Internal %" },
    { key: "active_backlogs", label: "Active Backlogs" },
  ];

  const rows = filtered.map((a) => ({
    student_id: a.student.anonymousStudentId,
    current_semester: a.student.currentSemesterId,
    risk_category: a.level,
    triggered_count: a.triggeredCount,
    key_reasons: a.keyReasons.join("; "),
    attendance_pct: a.attendancePct,
    internal_pct: a.internalPct,
    active_backlogs: a.activeBacklogs,
  }));

  const slugSuffix = categoryFilter === "all" ? "all" : categoryFilter.replace(/\s+/g, "_").toLowerCase();

  return {
    reportType: "student_risk_summary",
    title: "Student Risk Summary",
    subtitle: `Rule-based categories from FD-7${categoryFilter !== "all" ? ` · Filtered: ${categoryFilter}` : ""}.`,
    filenameSlug: `student_risk_summary_${slugSuffix}`,
    columns,
    rows,
    summaryMetrics: [
      { label: "Total Assessed", value: String(cohort.totalStudents) },
      { label: "Normal", value: String(cohort.normalCount) },
      { label: "Watch", value: String(cohort.watchCount) },
      { label: "Attention", value: String(cohort.attentionCount) },
      { label: "Insufficient Data", value: String(cohort.insufficientDataCount) },
    ],
    notes: [
      "Categories reflect configurable illustrative academic rules — NOT validated machine-learning predictions, probabilities, or model metrics.",
      "Filtered rows match the CSV export exactly.",
    ],
  };
}

export function buildAttendanceSummaryReport(
  dataset: DemoDataset,
  semesterFilter: string = "all",
  offeringFilter: string = "all"
): GeneratedReport {
  const columns: ReportColumn[] = [
    { key: "student_id", label: "Anonymous Student ID" },
    { key: "offering_code", label: "Offering Code" },
    { key: "scope", label: "Scope" },
    { key: "as_of_date", label: "Snapshot Date" },
    { key: "classes_conducted", label: "Classes Conducted" },
    { key: "classes_attended", label: "Classes Attended" },
    { key: "approved_leave", label: "Approved Leave" },
    { key: "attendance_pct", label: "Attendance %" },
    { key: "status_note", label: "Data Status" },
  ];

  const relevantOfferings = dataset.offerings.filter((o) => {
    if (semesterFilter !== "all" && o.semesterId !== semesterFilter) return false;
    if (offeringFilter !== "all" && o.offeringCode !== offeringFilter) return false;
    return true;
  });
  const offeringMap = new Map(relevantOfferings.map((o) => [o.offeringCode, o]));
  const latestAll = selectLatestAttendanceSnapshots(
    dataset.attendanceRecords.filter((r) => offeringMap.has(r.offeringCode))
  );

  const rows: Array<Record<string, CsvPrimitive>> = [];
  let validPctCount = 0;
  let validPctSum = 0;
  let excludedZeroConducted = 0;
  let missingCount = 0;

  // Include every latest snapshot for selected offerings
  const coveredStudentOffering = new Set<string>();
  for (const snap of latestAll) {
    coveredStudentOffering.add(`${snap.anonymousStudentId}::${snap.offeringCode}`);
    const pct = calculateAttendancePercentage(snap);
    let note = "Valid snapshot";
    if (snap.classesConducted === 0) {
      excludedZeroConducted += 1;
      note = "Excluded from average (0 classes conducted)";
    } else if (pct !== null) {
      validPctCount += 1;
      validPctSum += pct;
    } else {
      note = "Incomplete counts";
    }
    rows.push({
      student_id: snap.anonymousStudentId,
      offering_code: snap.offeringCode,
      scope: snap.scope,
      as_of_date: snap.asOfDate,
      classes_conducted: snap.classesConducted,
      classes_attended: snap.classesAttended,
      approved_leave: snap.classesApprovedLeave,
      attendance_pct: pct,
      status_note: note,
    });
  }

  // Flag students enrolled in matching semester offerings who have NO snapshot yet
  for (const off of relevantOfferings) {
    for (const st of dataset.students) {
      if (st.currentSemesterId !== off.semesterId) continue;
      if (!coveredStudentOffering.has(`${st.anonymousStudentId}::${off.offeringCode}`)) {
        missingCount += 1;
        rows.push({
          student_id: st.anonymousStudentId,
          offering_code: off.offeringCode,
          scope: null,
          as_of_date: null,
          classes_conducted: null,
          classes_attended: null,
          approved_leave: null,
          attendance_pct: null,
          status_note: "No attendance snapshot recorded",
        });
      }
    }
  }

  rows.sort((a, b) => {
    const offCmp = String(a.offering_code ?? "").localeCompare(String(b.offering_code ?? ""));
    if (offCmp !== 0) return offCmp;
    return String(a.student_id ?? "").localeCompare(String(b.student_id ?? ""));
  });

  const avgPct = validPctCount > 0 ? Number((validPctSum / validPctCount).toFixed(2)) : null;
  const suffix = offeringFilter !== "all" ? offeringFilter : semesterFilter !== "all" ? semesterFilter : "all";

  return {
    reportType: "attendance_summary",
    title: "Attendance Summary Report",
    subtitle: "Latest valid attendance snapshot per student, offering, and scope (historical snapshots preserved separately).",
    filenameSlug: `attendance_summary_${suffix}`,
    columns,
    rows,
    summaryMetrics: [
      { label: "Total Rows", value: String(rows.length) },
      { label: "Mean Attendance", value: avgPct !== null ? `${avgPct}%` : "Unavailable" },
      { label: "Valid Snapshots", value: String(validPctCount) },
      { label: "Excluded (0 Conducted)", value: String(excludedZeroConducted) },
      { label: "Missing Snapshots", value: String(missingCount) },
    ],
    notes: [
      "Records with 0 classes conducted are preserved verbatim with blank Attendance % and excluded from averages.",
      "Historical earlier-date snapshots are not double-counted.",
    ],
  };
}

