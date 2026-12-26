import { Fragment, useMemo, useState, type FormEvent } from "react";
import { ChevronDown, ChevronRight, Pencil, Plus, Search, X } from "lucide-react";
import { useDemo } from "../../demo/DemoContext";
import { summarizeCohortStudents, type AlertLevel } from "../../demo/demoCalculations";
import type { DemoStudent, EnrollmentStatus } from "../../demo/demoData";

const ENROLLMENT_STATUSES: EnrollmentStatus[] = ["active", "withdrawn", "detained", "completed"];

const ALERT_BADGE: Record<AlertLevel, string> = {
  Normal: "border-emerald-200 bg-emerald-50 text-emerald-800",
  Watch: "border-amber-200 bg-amber-50 text-amber-800",
  Attention: "border-red-200 bg-red-50 text-red-800",
  "Insufficient Data": "border-slate-200 bg-slate-100 text-slate-700",
};

interface StudentFormState {
  anonymousStudentId: string;
  programmeCode: string;
  departmentCode: string;
  cohortCode: string;
  currentSemesterId: string;
  entryType: "regular" | "lateral";
  enrollmentStatus: EnrollmentStatus;
}

export function EngineeringStudentsPage() {
  const { config, dataset, addStudent, updateStudent } = useDemo();
  const [search, setSearch] = useState("");
  const [semesterFilter, setSemesterFilter] = useState("all");
  const [statusFilter, setStatusFilter] = useState("all");
  const [expandedId, setExpandedId] = useState<string | null>(null);

  const [modalOpen, setModalOpen] = useState(false);
  const [editingId, setEditingId] = useState<string | null>(null);
  const [formError, setFormError] = useState<string | null>(null);
  const [form, setForm] = useState<StudentFormState>({
    anonymousStudentId: "",
    programmeCode: "BTECH_ENG",
    departmentCode: "DEPT_A",
    cohortCode: "COH_2025",
    currentSemesterId: dataset.semesters[dataset.semesters.length - 1]?.semesterId ?? "SEM_1",
    entryType: "regular",
    enrollmentStatus: "active",
  });

  const summaries = useMemo(() => summarizeCohortStudents(dataset, config), [dataset, config]);
  const semesterLabelMap = useMemo(
    () => new Map(dataset.semesters.map((s) => [s.semesterId, s.label])),
    [dataset.semesters]
  );

  const filtered = useMemo(() => {
    const q = search.trim().toLowerCase();
    return summaries.filter((row) => {
      const st = row.student;
      const enrollStatus = st.enrollmentStatus ?? "active";
      if (q && !st.anonymousStudentId.toLowerCase().includes(q)) return false;
      if (semesterFilter !== "all" && st.currentSemesterId !== semesterFilter) return false;
      if (statusFilter !== "all" && enrollStatus !== statusFilter) return false;
      return true;
    });
  }, [summaries, search, semesterFilter, statusFilter]);

  const openAdd = () => {
    setEditingId(null);
    setFormError(null);
    setForm({
      anonymousStudentId: "",
      programmeCode: "BTECH_ENG",
      departmentCode: "DEPT_A",
      cohortCode: "COH_2025",
      currentSemesterId: dataset.semesters[dataset.semesters.length - 1]?.semesterId ?? "SEM_1",
      entryType: "regular",
      enrollmentStatus: "active",
    });
    setModalOpen(true);
  };

  const openEdit = (student: DemoStudent) => {
    setEditingId(student.anonymousStudentId);
    setFormError(null);
    setForm({
      anonymousStudentId: student.anonymousStudentId,
      programmeCode: student.programmeCode,
      departmentCode: student.departmentCode,
      cohortCode: student.cohortCode,
      currentSemesterId: student.currentSemesterId,
      entryType: student.entryType,
      enrollmentStatus: student.enrollmentStatus ?? "active",
    });
    setModalOpen(true);
  };

  const handleSubmit = (e: FormEvent) => {
    e.preventDefault();
    setFormError(null);
    const payload: DemoStudent = {
      anonymousStudentId: form.anonymousStudentId.trim(),
      programmeCode: form.programmeCode.trim().toUpperCase(),
      departmentCode: form.departmentCode.trim().toUpperCase(),
      cohortCode: form.cohortCode.trim().toUpperCase(),
      currentSemesterId: form.currentSemesterId,
      entryType: form.entryType,
      enrollmentStatus: form.enrollmentStatus,
    };
    if (!payload.programmeCode || !payload.departmentCode || !payload.cohortCode) {
      setFormError("Programme, department, and cohort codes are required.");
      return;
    }
    const res = editingId
      ? updateStudent(editingId, {
          programmeCode: payload.programmeCode,
          departmentCode: payload.departmentCode,
          cohortCode: payload.cohortCode,
          currentSemesterId: payload.currentSemesterId,
          entryType: payload.entryType,
          enrollmentStatus: payload.enrollmentStatus,
        })
      : addStudent(payload);

    if (!res.ok) {
      setFormError(res.error ?? "Unable to save student record.");
      return;
    }
    setModalOpen(false);
  };

  return (
    <div className="space-y-5">
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-[#0F2747]">Students</h1>
          <p className="text-sm text-slate-600 mt-0.5">
            Pseudonymous student roster. Do not enter names, emails, phone numbers, or Aadhaar IDs.
          </p>
        </div>
        <button
          type="button"
          onClick={openAdd}
          className="inline-flex items-center justify-center gap-1.5 rounded-lg bg-[#0F2747] px-3.5 py-2 text-xs font-medium text-white hover:bg-[#1E3A5F] transition-colors shrink-0"
        >
          <Plus className="h-3.5 w-3.5" />
          Add Student
        </button>
      </div>

      {/* Filters */}
      <div className="rounded-lg border border-slate-200 bg-white p-3.5 flex flex-col sm:flex-row gap-3">
        <div className="relative flex-1">
          <Search className="h-4 w-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
          <input
            type="text"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Search by anonymous student ID..."
            className="w-full rounded-md border border-slate-200 pl-9 pr-3 py-1.5 text-sm text-slate-800 placeholder:text-slate-400 focus:border-blue-500 focus:outline-none"
          />
        </div>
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
          aria-label="Filter by enrollment status"
          value={statusFilter}
          onChange={(e) => setStatusFilter(e.target.value)}
          className="rounded-md border border-slate-200 bg-white px-3 py-1.5 text-sm text-slate-700 focus:border-blue-500 focus:outline-none"
        >
          <option value="all">All Statuses</option>
          {ENROLLMENT_STATUSES.map((st) => (
            <option key={st} value={st}>
              {st.charAt(0).toUpperCase() + st.slice(1)}
            </option>
          ))}
        </select>
      </div>

      {/* Table */}
      <div className="rounded-lg border border-slate-200 bg-white overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="bg-slate-50 border-b border-slate-200 text-slate-600">
              <tr>
                <th className="w-9 px-3 py-2.5" />
                <th className="px-4 py-2.5 font-medium">Student ID</th>
                <th className="px-4 py-2.5 font-medium">Programme / Dept</th>
                <th className="px-4 py-2.5 font-medium">Semester</th>
                <th className="px-4 py-2.5 font-medium">Enrollment</th>
                <th className="px-4 py-2.5 font-medium">Attendance</th>
                <th className="px-4 py-2.5 font-medium">Internal Avg</th>
                <th className="px-4 py-2.5 font-medium">Alert Status</th>
                <th className="px-4 py-2.5 font-medium text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {filtered.length === 0 ? (
                <tr>
                  <td colSpan={9} className="px-5 py-8 text-center text-slate-500">
                    No students match the current search and filter criteria.
                  </td>
                </tr>
              ) : (
                filtered.map((row) => {
                  const st = row.student;
                  const isOpen = expandedId === st.anonymousStudentId;
                  const enrollStatus = st.enrollmentStatus ?? "active";
                  return (
                    <Fragment key={st.anonymousStudentId}>
                      <tr className="hover:bg-slate-50/70">
                        <td className="px-3 py-3">
                          <button
                            type="button"
                            aria-label={isOpen ? "Collapse details" : "Expand details"}
                            onClick={() => setExpandedId(isOpen ? null : st.anonymousStudentId)}
                            className="text-slate-400 hover:text-slate-700"
                          >
                            {isOpen ? <ChevronDown className="h-4 w-4" /> : <ChevronRight className="h-4 w-4" />}
                          </button>
                        </td>
                        <td className="px-4 py-3 font-mono text-[11px] font-medium text-slate-900 whitespace-nowrap">
                          {st.anonymousStudentId}
                        </td>
                        <td className="px-4 py-3 text-slate-700 whitespace-nowrap">
                          {st.programmeCode} · {st.departmentCode}
                        </td>
                        <td className="px-4 py-3 text-slate-700 whitespace-nowrap">
                          {semesterLabelMap.get(st.currentSemesterId) ?? st.currentSemesterId}
                        </td>
                        <td className="px-4 py-3 capitalize text-slate-700 whitespace-nowrap">
                          {enrollStatus}
                        </td>
                        <td className="px-4 py-3 tabular-nums text-slate-700 whitespace-nowrap">
                          {row.attendancePct !== null ? `${row.attendancePct}%` : "Unavailable"}
                        </td>
                        <td className="px-4 py-3 tabular-nums text-slate-700 whitespace-nowrap">
                          {row.internalPct !== null ? `${row.internalPct}%` : "Unavailable"}
                        </td>
                        <td className="px-4 py-3 whitespace-nowrap">
                          <span className={`inline-flex rounded-full border px-2 py-0.5 text-[11px] font-medium ${ALERT_BADGE[row.alert.level]}`}>
                            {row.alert.level}
                          </span>
                        </td>
                        <td className="px-4 py-3 text-right whitespace-nowrap">
                          <button
                            type="button"
                            onClick={() => openEdit(st)}
                            className="inline-flex items-center gap-1 rounded border border-slate-200 bg-white px-2.5 py-1 text-[11px] font-medium text-slate-700 hover:bg-slate-50"
                          >
                            <Pencil className="h-3 w-3" />
                            Edit
                          </button>
                        </td>
                      </tr>
                      {isOpen && (
                        <tr className="bg-slate-50/80">
                          <td colSpan={9} className="px-6 py-4">
                            <div className="grid grid-cols-1 md:grid-cols-3 gap-4 text-xs">
                              <div className="space-y-1">
                                <div className="font-semibold text-[#0F2747]">Profile Metadata</div>
                                <div className="text-slate-600">Cohort: <span className="font-mono">{st.cohortCode}</span></div>
                                <div className="text-slate-600 capitalize">Entry type: {st.entryType}</div>
                                <div className="text-slate-600">Active backlogs: {row.activeBacklogs}</div>
                              </div>
                              <div className="space-y-1">
                                <div className="font-semibold text-[#0F2747]">Current Term Summary</div>
                                <div className="text-slate-600">
                                  Scored components: {row.scoredComponentsCount} / {row.totalInternalComponentsCount}
                                </div>
                                <div className="text-slate-600">
                                  Attendance avg: {row.attendancePct !== null ? `${row.attendancePct}%` : "Unavailable"}
                                </div>
                                <div className="text-slate-600">
                                  Internal avg: {row.internalPct !== null ? `${row.internalPct}%` : "Unavailable"}
                                </div>
                              </div>
                              <div className="space-y-1">
                                <div className="font-semibold text-[#0F2747]">Rule-Based Factors</div>
                                {row.alert.factors.map((f) => (
                                  <div key={f.metric} className="text-slate-600">
                                    <span className="font-medium text-slate-700">{f.metric}:</span> {f.observed} (rule {f.threshold})
                                  </div>
                                ))}
                              </div>
                            </div>
                          </td>
                        </tr>
                      )}
                    </Fragment>
                  );
                })
              )}
            </tbody>
          </table>
        </div>
      </div>

      {/* Add / Edit Modal */}
      {modalOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/40 p-4">
          <form
            onSubmit={handleSubmit}
            className="w-full max-w-md rounded-lg border border-slate-200 bg-white p-5 space-y-4"
          >
            <div className="flex items-center justify-between border-b border-slate-100 pb-3">
              <h2 className="text-sm font-semibold text-[#0F2747]">
                {editingId ? `Edit Student (${editingId})` : "Add Demonstration Student"}
              </h2>
              <button type="button" onClick={() => setModalOpen(false)} className="text-slate-400 hover:text-slate-700">
                <X className="h-4 w-4" />
              </button>
            </div>

            {formError && (
              <div className="rounded-md border border-red-200 bg-red-50 px-3 py-2 text-xs text-red-800">
                {formError}
              </div>
            )}

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 text-xs">
              <label className="sm:col-span-2 space-y-1">
                <span className="font-medium text-slate-700">Anonymous Student ID *</span>
                <input
                  type="text"
                  required
                  disabled={Boolean(editingId)}
                  value={form.anonymousStudentId}
                  onChange={(e) => setForm((f) => ({ ...f, anonymousStudentId: e.target.value }))}
                  placeholder="ANON_DEMO_0007"
                  className="w-full rounded-md border border-slate-200 px-3 py-1.5 font-mono text-xs disabled:bg-slate-50 disabled:text-slate-500"
                />
              </label>
              <label className="space-y-1">
                <span className="font-medium text-slate-700">Programme Code *</span>
                <input
                  type="text"
                  required
                  value={form.programmeCode}
                  onChange={(e) => setForm((f) => ({ ...f, programmeCode: e.target.value }))}
                  className="w-full rounded-md border border-slate-200 px-3 py-1.5 text-xs"
                />
              </label>
              <label className="space-y-1">
                <span className="font-medium text-slate-700">Department Code *</span>
                <input
                  type="text"
                  required
                  value={form.departmentCode}
                  onChange={(e) => setForm((f) => ({ ...f, departmentCode: e.target.value }))}
                  className="w-full rounded-md border border-slate-200 px-3 py-1.5 text-xs"
                />
              </label>
              <label className="space-y-1">
                <span className="font-medium text-slate-700">Cohort Code *</span>
                <input
                  type="text"
                  required
                  value={form.cohortCode}
                  onChange={(e) => setForm((f) => ({ ...f, cohortCode: e.target.value }))}
                  className="w-full rounded-md border border-slate-200 px-3 py-1.5 text-xs"
                />
              </label>
              <label className="space-y-1">
                <span className="font-medium text-slate-700">Current Semester</span>
                <select
                  value={form.currentSemesterId}
                  onChange={(e) => setForm((f) => ({ ...f, currentSemesterId: e.target.value }))}
                  className="w-full rounded-md border border-slate-200 bg-white px-2.5 py-1.5 text-xs"
                >
                  {dataset.semesters.map((s) => (
                    <option key={s.semesterId} value={s.semesterId}>
                      {s.label}
                    </option>
                  ))}
                </select>
              </label>
              <label className="space-y-1">
                <span className="font-medium text-slate-700">Entry Type</span>
                <select
                  value={form.entryType}
                  onChange={(e) => setForm((f) => ({ ...f, entryType: e.target.value as "regular" | "lateral" }))}
                  className="w-full rounded-md border border-slate-200 bg-white px-2.5 py-1.5 text-xs"
                >
                  <option value="regular">Regular</option>
                  <option value="lateral">Lateral</option>
                </select>
              </label>
              <label className="space-y-1">
                <span className="font-medium text-slate-700">Enrollment Status</span>
                <select
                  value={form.enrollmentStatus}
                  onChange={(e) => setForm((f) => ({ ...f, enrollmentStatus: e.target.value as EnrollmentStatus }))}
                  className="w-full rounded-md border border-slate-200 bg-white px-2.5 py-1.5 text-xs"
                >
                  {ENROLLMENT_STATUSES.map((st) => (
                    <option key={st} value={st}>
                      {st.charAt(0).toUpperCase() + st.slice(1)}
                    </option>
                  ))}
                </select>
              </label>
            </div>

            <div className="flex justify-end gap-2 pt-2 border-t border-slate-100">
              <button
                type="button"
                onClick={() => setModalOpen(false)}
                className="rounded-md border border-slate-200 px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
              >
                Cancel
              </button>
              <button
                type="submit"
                className="rounded-md bg-[#0F2747] px-3.5 py-1.5 text-xs font-medium text-white hover:bg-[#1E3A5F]"
              >
                {editingId ? "Save Changes" : "Add Student"}
              </button>
            </div>
          </form>
        </div>
      )}
    </div>
  );
}
