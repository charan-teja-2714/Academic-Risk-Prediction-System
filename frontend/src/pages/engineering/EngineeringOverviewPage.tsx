import { useMemo } from "react";
import { Link } from "react-router-dom";
import {
  ArrowRight,
  BarChart3,
  BookOpen,
  ClipboardEdit,
  FileSpreadsheet,
  Lock,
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
import { useDemo } from "../../demo/DemoContext";
import {
  calculateAttendancePercentage,
  summarizeCohortStudents,
  type AlertLevel,
} from "../../demo/demoCalculations";

const QUICK_LINKS = [
  { to: "/engineering/students", label: "Students", icon: Users },
  { to: "/engineering/subjects", label: "Subjects", icon: BookOpen },
  { to: "/engineering/entry", label: "Marks & Attendance", icon: ClipboardEdit },
  { to: "/engineering/upload", label: "Excel Data Upload", icon: FileSpreadsheet },
  { to: "/engineering/analysis", label: "Performance Analysis", icon: BarChart3 },
];

const STATUS_STYLE: Record<AlertLevel, { badge: string; bar: string; description: string }> = {
  Normal: {
    badge: "border-emerald-200 bg-emerald-50 text-emerald-800",
    bar: "#059669",
    description: "Meets configured attendance, internal, and backlog thresholds",
  },
  Watch: {
    badge: "border-amber-200 bg-amber-50 text-amber-800",
    bar: "#D97706",
    description: "Approaching one or more configured thresholds",
  },
  Attention: {
    badge: "border-red-200 bg-red-50 text-red-800",
    bar: "#DC2626",
    description: "Below configured threshold(s)",
  },
  "Insufficient Data": {
    badge: "border-slate-200 bg-slate-100 text-slate-700",
    bar: "#64748B",
    description: "Missing attendance and internal marks",
  },
};

interface RecentActivityRow {
  id: string;
  date: string;
  type: "Assessment" | "Attendance";
  studentId: string;
  context: string;
  valueLabel: string;
  statusLabel: string;
}

export function EngineeringOverviewPage() {
  const { config, dataset } = useDemo();

  const studentSummaries = useMemo(
    () => summarizeCohortStudents(dataset, config),
    [dataset, config]
  );

  // Average attendance across valid non-null student summaries only (never fabricates 0%).
  const averageAttendance = useMemo(() => {
    const valid = studentSummaries
      .map((s) => s.attendancePct)
      .filter((v): v is number => v !== null);
    if (valid.length === 0) return null;
    return Number((valid.reduce((acc, v) => acc + v, 0) / valid.length).toFixed(1));
  }, [studentSummaries]);

  const distributionData = useMemo(() => {
    const levels: AlertLevel[] = ["Normal", "Watch", "Attention", "Insufficient Data"];
    return levels.map((level) => ({
      level,
      count: studentSummaries.filter((s) => s.alert.level === level).length,
      color: STATUS_STYLE[level].bar,
      description: STATUS_STYLE[level].description,
    }));
  }, [studentSummaries]);

  // Show Attention, Watch, and Insufficient Data separately so missing data is never masked as Normal.
  const attentionRows = useMemo(
    () =>
      studentSummaries
        .filter((s) => s.alert.level !== "Normal")
        .sort((a, b) => {
          const rank: Record<AlertLevel, number> = {
            Attention: 0,
            Watch: 1,
            "Insufficient Data": 2,
            Normal: 3,
          };
          return rank[a.alert.level] - rank[b.alert.level];
        }),
    [studentSummaries]
  );

  // Derived strictly from real demonstration records (no invented activity log).
  const recentActivity = useMemo<RecentActivityRow[]>(() => {
    const items: RecentActivityRow[] = [];

    for (const r of dataset.assessmentRecords) {
      const sortDate = r.gradedDate ?? r.retakeDate;
      if (!sortDate) continue;
      const attemptTag = r.attemptSeq > 1 ? ` (Attempt ${r.attemptSeq})` : "";
      items.push({
        id: `ar-${r.recordId}`,
        date: sortDate,
        type: "Assessment",
        studentId: r.anonymousStudentId,
        context: `${r.offeringCode} · ${r.componentCode}${attemptTag}`,
        valueLabel: r.rawScore !== null ? `${r.rawScore} / ${r.maxScoreAtEntry}` : "—",
        statusLabel: r.attemptStatus.replace(/_/g, " "),
      });
    }

    for (const a of dataset.attendanceRecords) {
      const pct = calculateAttendancePercentage(a);
      items.push({
        id: `att-${a.recordId}`,
        date: a.asOfDate,
        type: "Attendance",
        studentId: a.anonymousStudentId,
        context: `${a.offeringCode} · ${a.scope.replace(/_/g, " ")}`,
        valueLabel:
          a.classesConducted !== null && a.classesAttended !== null
            ? `${a.classesAttended}/${a.classesConducted}${pct !== null ? ` (${pct}%)` : ""}`
            : "—",
        statusLabel: a.classesConducted === 0 ? "no classes held" : a.condonationStatus.replace(/_/g, " "),
      });
    }

    return items.sort((a, b) => b.date.localeCompare(a.date)).slice(0, 8);
  }, [dataset.assessmentRecords, dataset.attendanceRecords]);

  const overviewStats = [
    { label: "Total Students", value: String(dataset.students.length), sub: "Pseudonymous cohort" },
    { label: "Total Subjects", value: String(dataset.subjects.length), sub: `${dataset.offerings.length} offerings` },
    { label: "Academic Semesters", value: String(dataset.semesters.length), sub: "Configured terms" },
    {
      label: "Average Attendance",
      value: averageAttendance !== null ? `${averageAttendance}%` : "Unavailable",
      sub: `Threshold: ${config.attendanceEligibilityPct}%`,
    },
  ];

  return (
    <div className="space-y-6">
      {/* Page Header */}
      <div className="flex flex-col sm:flex-row sm:items-end sm:justify-between gap-2">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-[#0F2747]">
            Faculty Dashboard
          </h1>
          <p className="text-sm text-slate-600 mt-1">
            Academic overview using configured rules ({config.profileLabel}).
          </p>
        </div>
        <span className="inline-flex items-center gap-1.5 rounded-md border border-slate-200 bg-white px-2.5 py-1 text-xs text-slate-600">
          <Lock className="h-3.5 w-3.5 text-slate-500" />
          Model predictions disabled pending institutional validation
        </span>
      </div>

      {/* 1. Academic Overview */}
      <section aria-label="Academic Overview" className="grid grid-cols-2 lg:grid-cols-4 gap-4">
        {overviewStats.map((stat) => (
          <div
            key={stat.label}
            className="rounded-lg border border-slate-200 bg-white p-4 space-y-1"
          >
            <div className="text-xs font-medium text-slate-500">{stat.label}</div>
            <div className="text-2xl font-semibold tracking-tight text-[#0F2747] tabular-nums">
              {stat.value}
            </div>
            <div className="text-[11px] text-slate-500">{stat.sub}</div>
          </div>
        ))}
      </section>

      {/* 2. Academic Performance Distribution + Quick Navigation */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <section className="lg:col-span-2 rounded-lg border border-slate-200 bg-white p-5 space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <h2 className="text-sm font-semibold text-[#0F2747]">Academic Performance Status</h2>
              <p className="text-xs text-slate-500 mt-0.5">
                Current-term distribution from rule-based threshold checks (no fabricated statistics).
              </p>
            </div>
            <Link
              to="/engineering/analysis"
              className="inline-flex items-center gap-1 text-xs font-medium text-blue-700 hover:text-blue-800"
            >
              Open analysis
              <ArrowRight className="h-3.5 w-3.5" />
            </Link>
          </div>

          <div className="h-52 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart
                data={distributionData}
                layout="vertical"
                margin={{ top: 4, right: 20, left: 10, bottom: 4 }}
              >
                <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" horizontal={false} />
                <XAxis type="number" allowDecimals={false} tick={{ fontSize: 12, fill: "#64748B" }} />
                <YAxis
                  type="category"
                  dataKey="level"
                  width={118}
                  tick={{ fontSize: 12, fill: "#334155" }}
                />
                <Tooltip
                  formatter={(value: number) => [`${value} student(s)`, "Count"]}
                  contentStyle={{
                    borderRadius: "8px",
                    borderColor: "#E2E8F0",
                    fontSize: "12px",
                  }}
                />
                <Bar dataKey="count" radius={[0, 4, 4, 0]} barSize={22}>
                  {distributionData.map((entry) => (
                    <Cell key={entry.level} fill={entry.color} />
                  ))}
                </Bar>
              </BarChart>
            </ResponsiveContainer>
          </div>

          <div className="grid grid-cols-2 sm:grid-cols-4 gap-2 pt-2 border-t border-slate-100">
            {distributionData.map((row) => (
              <div key={row.level} className="text-xs">
                <div className="flex items-center gap-1.5 font-medium text-slate-700">
                  <span
                    className="h-2 w-2 rounded-full shrink-0"
                    style={{ backgroundColor: row.color }}
                  />
                  {row.level}
                </div>
                <div className="text-slate-500 tabular-nums pl-3.5">{row.count} student(s)</div>
              </div>
            ))}
          </div>
        </section>

        {/* 5. Quick Navigation */}
        <section className="rounded-lg border border-slate-200 bg-white p-5 space-y-3">
          <div>
            <h2 className="text-sm font-semibold text-[#0F2747]">Quick Navigation</h2>
            <p className="text-xs text-slate-500 mt-0.5">Common faculty workflows.</p>
          </div>
          <nav className="divide-y divide-slate-100">
            {QUICK_LINKS.map((item) => (
              <Link
                key={item.to}
                to={item.to}
                className="flex items-center justify-between gap-3 py-2.5 text-sm font-medium text-slate-700 hover:text-[#0F2747] transition-colors"
              >
                <span className="flex items-center gap-2.5">
                  <item.icon className="h-4 w-4 text-slate-500" />
                  {item.label}
                </span>
                <ArrowRight className="h-3.5 w-3.5 text-slate-400" />
              </Link>
            ))}
          </nav>
        </section>
      </div>

      {/* 3. Academic Attention */}
      <section className="rounded-lg border border-slate-200 bg-white overflow-hidden">
        <div className="px-5 py-4 border-b border-slate-200 flex flex-wrap items-center justify-between gap-2">
          <div>
            <h2 className="text-sm font-semibold text-[#0F2747]">Academic Attention</h2>
            <p className="text-xs text-slate-500 mt-0.5">
              Students meeting configurable rule-based alert thresholds (or lacking required data).
            </p>
          </div>
          <Link
            to="/engineering/risk"
            className="inline-flex items-center gap-1 text-xs font-medium text-blue-700 hover:text-blue-800"
          >
            Review details
            <ArrowRight className="h-3.5 w-3.5" />
          </Link>
        </div>

        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="bg-slate-50 text-slate-600 border-b border-slate-200">
              <tr>
                <th className="px-5 py-2.5 font-medium">Student ID</th>
                <th className="px-4 py-2.5 font-medium">Attendance</th>
                <th className="px-4 py-2.5 font-medium">Internal Avg</th>
                <th className="px-4 py-2.5 font-medium">Backlogs</th>
                <th className="px-4 py-2.5 font-medium">Status</th>
                <th className="px-5 py-2.5 font-medium">Reason</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {attentionRows.length === 0 ? (
                <tr>
                  <td colSpan={6} className="px-5 py-6 text-center text-slate-500">
                    All students currently meet configured thresholds.
                  </td>
                </tr>
              ) : (
                attentionRows.map((row) => {
                  const style = STATUS_STYLE[row.alert.level];
                  const reasonText =
                    row.alert.level === "Insufficient Data"
                      ? "Insufficient attendance and internal assessment records to evaluate thresholds."
                      : row.alert.reasons.join(" ");
                  return (
                    <tr key={row.student.anonymousStudentId} className="hover:bg-slate-50/70">
                      <td className="px-5 py-3 font-mono text-[11px] font-medium text-slate-800 whitespace-nowrap">
                        {row.student.anonymousStudentId}
                      </td>
                      <td className="px-4 py-3 tabular-nums text-slate-700 whitespace-nowrap">
                        {row.attendancePct !== null ? `${row.attendancePct}%` : "Unavailable"}
                      </td>
                      <td className="px-4 py-3 tabular-nums text-slate-700 whitespace-nowrap">
                        {row.internalPct !== null ? `${row.internalPct}%` : "Unavailable"}
                      </td>
                      <td className="px-4 py-3 tabular-nums text-slate-700 whitespace-nowrap">
                        {row.activeBacklogs}
                      </td>
                      <td className="px-4 py-3 whitespace-nowrap">
                        <span
                          className={`inline-flex items-center rounded-full border px-2 py-0.5 text-[11px] font-medium ${style.badge}`}
                        >
                          {row.alert.level}
                        </span>
                      </td>
                      <td className="px-5 py-3 text-slate-600 max-w-md">{reasonText}</td>
                    </tr>
                  );
                })
              )}
            </tbody>
          </table>
        </div>
      </section>

      {/* 4. Recent Activity */}
      <section className="rounded-lg border border-slate-200 bg-white overflow-hidden">
        <div className="px-5 py-4 border-b border-slate-200">
          <h2 className="text-sm font-semibold text-[#0F2747]">Recent Record Updates</h2>
          <p className="text-xs text-slate-500 mt-0.5">
            Latest dated assessment and attendance records from the current dataset.
          </p>
        </div>

        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="bg-slate-50 text-slate-600 border-b border-slate-200">
              <tr>
                <th className="px-5 py-2.5 font-medium">Date</th>
                <th className="px-4 py-2.5 font-medium">Type</th>
                <th className="px-4 py-2.5 font-medium">Student ID</th>
                <th className="px-4 py-2.5 font-medium">Offering / Item</th>
                <th className="px-4 py-2.5 font-medium">Value</th>
                <th className="px-5 py-2.5 font-medium">Status</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {recentActivity.length === 0 ? (
                <tr>
                  <td colSpan={6} className="px-5 py-6 text-center text-slate-500">
                    No dated assessment or attendance records available.
                  </td>
                </tr>
              ) : (
                recentActivity.map((item) => (
                  <tr key={item.id} className="hover:bg-slate-50/70">
                    <td className="px-5 py-2.5 font-mono text-[11px] text-slate-600 whitespace-nowrap">
                      {item.date}
                    </td>
                    <td className="px-4 py-2.5 text-slate-700 whitespace-nowrap">{item.type}</td>
                    <td className="px-4 py-2.5 font-mono text-[11px] text-slate-800 whitespace-nowrap">
                      {item.studentId}
                    </td>
                    <td className="px-4 py-2.5 text-slate-700 whitespace-nowrap">{item.context}</td>
                    <td className="px-4 py-2.5 tabular-nums font-medium text-slate-800 whitespace-nowrap">
                      {item.valueLabel}
                    </td>
                    <td className="px-5 py-2.5 text-slate-600 capitalize whitespace-nowrap">
                      {item.statusLabel}
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </section>
    </div>
  );
}
