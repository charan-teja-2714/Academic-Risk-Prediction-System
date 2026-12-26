import { useEffect, useMemo, useState } from "react";
import { AlertCircle, CheckCircle2, Download, Info } from "lucide-react";
import { useDemo } from "../../demo/DemoContext";
import type { AlertLevel } from "../../demo/demoCalculations";
import {
  buildAcademicOverviewReport,
  buildAttendanceSummaryReport,
  buildCsvString,
  buildReportFilename,
  buildSemesterPerformanceReport,
  buildStudentRiskSummaryReport,
  buildSubjectPerformanceReport,
  triggerBrowserCsvDownload,
  type ReportType,
} from "../../demo/demoReports";

const REPORT_OPTIONS: Array<{ value: ReportType; label: string }> = [
  { value: "academic_overview", label: "Academic Overview Report" },
  { value: "subject_performance", label: "Subject Performance Report" },
  { value: "semester_performance", label: "Semester Performance Report" },
  { value: "student_risk_summary", label: "Student Risk Summary" },
  { value: "attendance_summary", label: "Attendance Summary" },
];

export function EngineeringReportsPage() {
  const { config, dataset } = useDemo();

  const [reportType, setReportType] = useState<ReportType>("academic_overview");
  const [semesterFilter, setSemesterFilter] = useState<string>(
    () => dataset.semesters[dataset.semesters.length - 1]?.semesterId ?? "all"
  );
  const [offeringFilter, setOfferingFilter] = useState<string>(
    () => dataset.offerings[dataset.offerings.length - 1]?.offeringCode ?? "all"
  );
  const [riskFilter, setRiskFilter] = useState<"all" | AlertLevel>("all");
  const [exportStatus, setExportStatus] = useState<{ kind: "success" | "error"; text: string } | null>(null);

  const offeringsForSemester = useMemo(() => {
    if (reportType === "attendance_summary" && semesterFilter === "all") {
      return dataset.offerings;
    }
    return dataset.offerings.filter((o) => semesterFilter === "all" || o.semesterId === semesterFilter);
  }, [dataset.offerings, semesterFilter, reportType]);

  // Keep selected offering coherent with report mode & semester filter
  useEffect(() => {
    setExportStatus(null);
    if (reportType === "subject_performance") {
      if (semesterFilter === "all" && dataset.semesters.length > 0) {
        setSemesterFilter(dataset.semesters[dataset.semesters.length - 1].semesterId);
      }
      if (
        offeringsForSemester.length > 0 &&
        !offeringsForSemester.some((o) => o.offeringCode === offeringFilter)
      ) {
        setOfferingFilter(offeringsForSemester[0].offeringCode);
      } else if (offeringsForSemester.length === 0) {
        setOfferingFilter("");
      }
    } else if (reportType === "semester_performance") {
      if (semesterFilter === "all" && dataset.semesters.length > 0) {
        setSemesterFilter(dataset.semesters[dataset.semesters.length - 1].semesterId);
      }
    } else if (reportType === "attendance_summary") {
      if (offeringFilter !== "all" && !offeringsForSemester.some((o) => o.offeringCode === offeringFilter)) {
        setOfferingFilter("all");
      }
    }
  }, [reportType, semesterFilter, offeringsForSemester, offeringFilter, dataset.semesters]);

  const report = useMemo(() => {
    switch (reportType) {
      case "academic_overview":
        return buildAcademicOverviewReport(dataset, config);
      case "subject_performance":
        return buildSubjectPerformanceReport(dataset, config, offeringFilter);
      case "semester_performance":
        return buildSemesterPerformanceReport(dataset, config, semesterFilter);
      case "student_risk_summary":
        return buildStudentRiskSummaryReport(dataset, config, riskFilter);
      case "attendance_summary":
        return buildAttendanceSummaryReport(dataset, semesterFilter, offeringFilter);
    }
  }, [reportType, dataset, config, offeringFilter, semesterFilter, riskFilter]);

  const handleExportCsv = () => {
    setExportStatus(null);
    if (report.rows.length === 0) {
      setExportStatus({ kind: "error", text: "No rows available to export for the current report selection." });
      return;
    }
    const filename = buildReportFilename(report.filenameSlug);
    const csv = buildCsvString(report.columns, report.rows);
    const triggered = triggerBrowserCsvDownload(filename, csv);
    if (triggered) {
      setExportStatus({
        kind: "success",
        text: `Browser CSV download triggered for '${filename}' (${report.rows.length} rows). Check your downloads folder to confirm saving.`,
      });
    } else {
      setExportStatus({
        kind: "error",
        text: "Unable to trigger CSV download in this browser environment.",
      });
    }
  };

  return (
    <div className="space-y-5">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-start sm:justify-between gap-3">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-[#0F2747]">Reports</h1>
          <p className="text-sm text-slate-600 mt-0.5">
            Generate structured academic summaries from demonstration records and export the exact filtered table as CSV.
          </p>
        </div>
        <button
          type="button"
          onClick={handleExportCsv}
          disabled={report.rows.length === 0}
          className="inline-flex items-center justify-center gap-1.5 rounded-lg bg-[#0F2747] px-3.5 py-2 text-xs font-medium text-white hover:bg-[#1E3A5F] disabled:opacity-45 disabled:cursor-not-allowed shrink-0"
        >
          <Download className="h-3.5 w-3.5" />
          Export CSV
        </button>
      </div>

      {/* Disclosure */}
      <div className="rounded-lg border border-blue-200 bg-blue-50/60 px-4 py-2.5 flex items-start gap-2.5 text-xs text-blue-900">
        <Info className="h-4 w-4 text-blue-700 shrink-0 mt-0.5" />
        <p>
          <strong>Demonstration Data Only:</strong> Reports contain pseudonymous student IDs only (zero PII) and reflect live local demo state. No machine-learning predictions or verified institutional records are included.
        </p>
      </div>

      {/* Export feedback */}
      {exportStatus && (
        <div
          className={`flex items-center gap-2 rounded-lg border px-4 py-2.5 text-xs ${
            exportStatus.kind === "success"
              ? "border-emerald-200 bg-emerald-50 text-emerald-900"
              : "border-red-200 bg-red-50 text-red-900"
          }`}
        >
          {exportStatus.kind === "success" ? (
            <CheckCircle2 className="h-4 w-4 text-emerald-700 shrink-0" />
          ) : (
            <AlertCircle className="h-4 w-4 text-red-700 shrink-0" />
          )}
          <span>{exportStatus.text}</span>
        </div>
      )}

      {/* Report Selector & Contextual Filters */}
      <div className="rounded-lg border border-slate-200 bg-white p-4 grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3 text-xs">
        <label className="space-y-1">
          <span className="font-medium text-slate-700">Report Type</span>
          <select
            aria-label="Select report type"
            value={reportType}
            onChange={(e) => {
              setReportType(e.target.value as ReportType);
              setExportStatus(null);
            }}
            className="w-full rounded-md border border-slate-200 bg-white px-3 py-2 text-sm text-slate-800 focus:border-blue-500 focus:outline-none"
          >
            {REPORT_OPTIONS.map((opt) => (
              <option key={opt.value} value={opt.value}>
                {opt.label}
              </option>
            ))}
          </select>
        </label>

        {(reportType === "subject_performance" ||
          reportType === "semester_performance" ||
          reportType === "attendance_summary") && (
          <label className="space-y-1">
            <span className="font-medium text-slate-700">Academic Semester</span>
            <select
              aria-label="Filter report by semester"
              value={semesterFilter}
              onChange={(e) => {
                setSemesterFilter(e.target.value);
                setExportStatus(null);
              }}
              className="w-full rounded-md border border-slate-200 bg-white px-3 py-2 text-sm text-slate-800 focus:border-blue-500 focus:outline-none"
            >
              {reportType === "attendance_summary" && (
                <option value="all">All Semesters</option>
              )}
              {dataset.semesters.map((s) => (
                <option key={s.semesterId} value={s.semesterId}>
                  {s.label}
                </option>
              ))}
            </select>
          </label>
        )}

        {(reportType === "subject_performance" || reportType === "attendance_summary") && (
          <label className="space-y-1">
            <span className="font-medium text-slate-700">Subject Offering</span>
            <select
              aria-label="Filter report by offering"
              value={offeringFilter}
              onChange={(e) => {
                setOfferingFilter(e.target.value);
                setExportStatus(null);
              }}
              disabled={offeringsForSemester.length === 0 && reportType === "subject_performance"}
              className="w-full rounded-md border border-slate-200 bg-white px-3 py-2 text-sm text-slate-800 focus:border-blue-500 focus:outline-none disabled:bg-slate-50"
            >
              {reportType === "attendance_summary" && (
                <option value="all">All Offerings</option>
              )}
              {offeringsForSemester.length === 0 && reportType === "subject_performance" ? (
                <option value="">No offerings available</option>
              ) : (
                offeringsForSemester.map((o) => {
                  const subj = dataset.subjects.find((s) => s.subjectCode === o.subjectCode);
                  return (
                    <option key={o.offeringCode} value={o.offeringCode}>
                      {o.offeringCode} — {subj?.subjectName ?? o.subjectCode}
                    </option>
                  );
                })
              )}
            </select>
          </label>
        )}

        {reportType === "student_risk_summary" && (
          <label className="space-y-1">
            <span className="font-medium text-slate-700">Risk Category</span>
            <select
              aria-label="Filter report by risk category"
              value={riskFilter}
              onChange={(e) => {
                setRiskFilter(e.target.value as "all" | AlertLevel);
                setExportStatus(null);
              }}
              className="w-full rounded-md border border-slate-200 bg-white px-3 py-2 text-sm text-slate-800 focus:border-blue-500 focus:outline-none"
            >
              <option value="all">All Categories</option>
              <option value="Attention">Attention</option>
              <option value="Watch">Watch</option>
              <option value="Insufficient Data">Insufficient Data</option>
              <option value="Normal">Normal</option>
            </select>
          </label>
        )}
      </div>

      {/* Report Content Card */}
      <div className="rounded-lg border border-slate-200 bg-white overflow-hidden">
        <div className="px-5 py-4 border-b border-slate-200">
          <h2 className="text-base font-semibold text-[#0F2747]">{report.title}</h2>
          <p className="text-xs text-slate-500 mt-0.5">{report.subtitle}</p>
        </div>

        {/* Summary Metrics Strip */}
        <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 divide-x divide-y sm:divide-y-0 divide-slate-200 border-b border-slate-200 bg-slate-50/40 text-xs">
          {report.summaryMetrics.map((m) => (
            <div key={m.label} className="px-4 py-3">
              <div className="text-[11px] text-slate-500">{m.label}</div>
              <div className="text-base font-semibold tabular-nums text-[#0F2747] mt-0.5">
                {m.value}
              </div>
            </div>
          ))}
        </div>

        {/* Data Table */}
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="bg-slate-50 border-b border-slate-200 text-slate-600">
              <tr>
                {report.columns.map((c) => (
                  <th key={c.key} className="px-3 py-2.5 font-medium whitespace-nowrap">
                    {c.label}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {report.rows.length === 0 ? (
                <tr>
                  <td colSpan={report.columns.length} className="px-5 py-8 text-center text-slate-500">
                    No records available for the selected report and filters.
                  </td>
                </tr>
              ) : (
                report.rows.map((row, idx) => (
                  <tr key={idx} className="hover:bg-slate-50/60">
                    {report.columns.map((c) => {
                      const v = row[c.key];
                      return (
                        <td key={c.key} className="px-3 py-2.5 tabular-nums whitespace-nowrap text-slate-700">
                          {v === null || v === undefined ? (
                            <span className="italic text-slate-400">blank</span>
                          ) : (
                            String(v)
                          )}
                        </td>
                      );
                    })}
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>

        {/* Footnotes */}
        <div className="px-5 py-3 bg-slate-50 border-t border-slate-200 space-y-1 text-[11px] text-slate-600">
          {report.notes.map((n, idx) => (
            <div key={idx}>• {n}</div>
          ))}
        </div>
      </div>
    </div>
  );
}

