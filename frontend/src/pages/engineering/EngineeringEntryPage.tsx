import { useEffect, useMemo, useState, type FormEvent, type KeyboardEvent } from "react";
import { AlertCircle, CheckCircle2, History, Pencil, Plus, Save, X } from "lucide-react";
import { useDemo } from "../../demo/DemoContext";
import {
  calculateAttendancePercentage,
  isValidIsoDate,
  validateAttemptDates,
  validateAttendanceInput,
  validateMarkInput,
} from "../../demo/demoCalculations";
import type {
  AttemptStatus,
  DemoAssessmentRecord,
  DemoAttendanceRecord,
  SubjectType,
} from "../../demo/demoData";

type EntryTab = "marks" | "attendance";
type AttendanceScope = DemoAttendanceRecord["scope"];
type CondonationStatus = DemoAttendanceRecord["condonationStatus"];

const ATTEMPT_STATUS_OPTIONS: Array<{ value: AttemptStatus; label: string }> = [
  { value: "scored", label: "Scored" },
  { value: "absent", label: "Absent" },
  { value: "exempt", label: "Exempt" },
  { value: "pending_grading", label: "Pending Grading" },
  { value: "not_yet_conducted", label: "Not Yet Conducted" },
  { value: "missing_unrecorded", label: "Missing / Unrecorded" },
];

const ATTENDANCE_SCOPES: Array<{ value: AttendanceScope; label: string }> = [
  { value: "classroom_theory", label: "Classroom Theory" },
  { value: "laboratory", label: "Laboratory" },
  { value: "combined", label: "Combined" },
];

const CONDONATION_OPTIONS: Array<{ value: CondonationStatus; label: string }> = [
  { value: "raw_pre_condonation", label: "Raw (Pre-Condonation)" },
  { value: "condoned_adjusted", label: "Condoned / Adjusted" },
  { value: "unknown", label: "Unknown" },
];

interface MarkDraft {
  status: AttemptStatus;
  rawScore: string;
  submittedDate: string;
  gradedDate: string;
  retakeDate: string;
}

interface AttendanceDraft {
  conducted: string;
  attended: string;
  approvedLeave: string;
}

interface FeedbackMessage {
  kind: "success" | "error";
  text: string;
}

function defaultScopeForSubject(subjectType?: SubjectType): AttendanceScope {
  if (subjectType === "laboratory") return "laboratory";
  if (subjectType === "hybrid") return "combined";
  return "classroom_theory";
}

function parseOptionalNumber(raw: string): { valid: boolean; value: number | null } {
  const trimmed = raw.trim();
  if (trimmed === "") return { valid: true, value: null };
  const n = Number(trimmed);
  if (!Number.isFinite(n)) return { valid: false, value: null };
  return { valid: true, value: n };
}

function parseOptionalInteger(raw: string): { valid: boolean; value: number | null } {
  const parsed = parseOptionalNumber(raw);
  if (!parsed.valid) return parsed;
  if (parsed.value !== null && !Number.isInteger(parsed.value)) {
    return { valid: false, value: null };
  }
  return parsed;
}

function formatStatusLabel(status: AttemptStatus): string {
  return ATTEMPT_STATUS_OPTIONS.find((o) => o.value === status)?.label ?? status;
}

function moveGridFocus(e: KeyboardEvent<HTMLInputElement>, prefix: string, rowIdx: number, total: number) {
  if (e.key === "ArrowDown" || e.key === "Enter") {
    e.preventDefault();
    const next = document.getElementById(`${prefix}-${Math.min(total - 1, rowIdx + 1)}`);
    if (next instanceof HTMLInputElement && !next.disabled) next.focus();
  } else if (e.key === "ArrowUp") {
    e.preventDefault();
    const prev = document.getElementById(`${prefix}-${Math.max(0, rowIdx - 1)}`);
    if (prev instanceof HTMLInputElement && !prev.disabled) prev.focus();
  }
}

export function EngineeringEntryPage() {
  const {
    dataset,
    addAssessmentAttempt,
    updateAssessmentAttempt,
    addAttendanceSnapshot,
    updateAttendanceSnapshot,
  } = useDemo();

  const [activeTab, setActiveTab] = useState<EntryTab>("marks");
  const [selectedSemesterId, setSelectedSemesterId] = useState<string>(
    () => dataset.semesters[dataset.semesters.length - 1]?.semesterId ?? ""
  );
  const [selectedOfferingCode, setSelectedOfferingCode] = useState<string>("");
  const [selectedComponentCode, setSelectedComponentCode] = useState<string>("");

  // Attendance selectors
  const [snapshotDate, setSnapshotDate] = useState<string>(() => new Date().toISOString().slice(0, 10));
  const [attendanceScope, setAttendanceScope] = useState<AttendanceScope>("classroom_theory");
  const [condonationStatus, setCondonationStatus] = useState<CondonationStatus>("raw_pre_condonation");
  const [historyFilterStudent, setHistoryFilterStudent] = useState<string>("");
  const [historyFilterDate, setHistoryFilterDate] = useState<string>("");

  // Draft maps
  const [markDrafts, setMarkDrafts] = useState<Record<string, MarkDraft>>({});
  const [attDrafts, setAttDrafts] = useState<Record<string, AttendanceDraft>>({});
  const [feedback, setFeedback] = useState<FeedbackMessage | null>(null);

  // Attempt history / retake modal
  const [attemptModalStudentId, setAttemptModalStudentId] = useState<string | null>(null);
  const [editingAttemptId, setEditingAttemptId] = useState<string | null>(null);
  const [editAttemptDraft, setEditAttemptDraft] = useState<MarkDraft>({
    status: "scored",
    rawScore: "",
    submittedDate: "",
    gradedDate: "",
    retakeDate: "",
  });
  const [editAttemptMaxScore, setEditAttemptMaxScore] = useState<string>("");
  const [editAttemptError, setEditAttemptError] = useState<string | null>(null);
  const [retakeDraft, setRetakeDraft] = useState<MarkDraft>({
    status: "scored",
    rawScore: "",
    submittedDate: "",
    gradedDate: "",
    retakeDate: new Date().toISOString().slice(0, 10),
  });
  const [retakeError, setRetakeError] = useState<string | null>(null);

  // Attendance snapshot edit modal
  const [editingSnapshot, setEditingSnapshot] = useState<DemoAttendanceRecord | null>(null);
  const [editSnapshotDraft, setEditSnapshotDraft] = useState<AttendanceDraft>({
    conducted: "",
    attended: "",
    approvedLeave: "",
  });
  const [editSnapshotError, setEditSnapshotError] = useState<string | null>(null);

  const offeringsInSemester = useMemo(
    () => dataset.offerings.filter((o) => o.semesterId === selectedSemesterId),
    [dataset.offerings, selectedSemesterId]
  );

  // Keep selectedOfferingCode valid for chosen semester
  useEffect(() => {
    if (offeringsInSemester.length === 0) {
      setSelectedOfferingCode("");
      return;
    }
    if (!offeringsInSemester.some((o) => o.offeringCode === selectedOfferingCode)) {
      setSelectedOfferingCode(offeringsInSemester[0].offeringCode);
    }
  }, [offeringsInSemester, selectedOfferingCode]);

  const selectedOffering = useMemo(
    () => dataset.offerings.find((o) => o.offeringCode === selectedOfferingCode) ?? null,
    [dataset.offerings, selectedOfferingCode]
  );

  const selectedSubject = useMemo(
    () =>
      selectedOffering
        ? dataset.subjects.find((s) => s.subjectCode === selectedOffering.subjectCode) ?? null
        : null,
    [dataset.subjects, selectedOffering]
  );

  // Default attendance scope based on subject type when offering changes
  useEffect(() => {
    if (selectedSubject) {
      setAttendanceScope(defaultScopeForSubject(selectedSubject.subjectType));
    }
  }, [selectedOfferingCode, selectedSubject]);

  const componentsInOffering = useMemo(
    () => dataset.components.filter((c) => c.offeringCode === selectedOfferingCode),
    [dataset.components, selectedOfferingCode]
  );

  // Keep selectedComponentCode valid for chosen offering
  useEffect(() => {
    if (componentsInOffering.length === 0) {
      setSelectedComponentCode("");
      return;
    }
    if (!componentsInOffering.some((c) => c.componentCode === selectedComponentCode)) {
      setSelectedComponentCode(componentsInOffering[0].componentCode);
    }
  }, [componentsInOffering, selectedComponentCode]);

  const selectedComponent = useMemo(
    () => componentsInOffering.find((c) => c.componentCode === selectedComponentCode) ?? null,
    [componentsInOffering, selectedComponentCode]
  );

  // Students enrolled in semester OR having historical records in the selected offering
  const enrolledStudents = useMemo(() => {
    const idsWithRecords = new Set<string>();
    if (selectedOfferingCode) {
      for (const r of dataset.assessmentRecords) {
        if (r.offeringCode === selectedOfferingCode) idsWithRecords.add(r.anonymousStudentId);
      }
      for (const a of dataset.attendanceRecords) {
        if (a.offeringCode === selectedOfferingCode) idsWithRecords.add(a.anonymousStudentId);
      }
    }
    return dataset.students.filter(
      (s) => s.currentSemesterId === selectedSemesterId || idsWithRecords.has(s.anonymousStudentId)
    );
  }, [dataset.students, dataset.assessmentRecords, dataset.attendanceRecords, selectedSemesterId, selectedOfferingCode]);

  // Group attempts by student for selected offering & component
  const attemptsByStudent = useMemo(() => {
    const map = new Map<string, DemoAssessmentRecord[]>();
    if (!selectedOfferingCode || !selectedComponentCode) return map;
    for (const r of dataset.assessmentRecords) {
      if (r.offeringCode === selectedOfferingCode && r.componentCode === selectedComponentCode) {
        const list = map.get(r.anonymousStudentId) ?? [];
        list.push(r);
        map.set(r.anonymousStudentId, list);
      }
    }
    for (const list of map.values()) {
      list.sort((a, b) => a.attemptSeq - b.attemptSeq);
    }
    return map;
  }, [dataset.assessmentRecords, selectedOfferingCode, selectedComponentCode]);

  // Reset mark drafts when context selectors change
  useEffect(() => {
    setMarkDrafts({});
    setFeedback(null);
  }, [selectedSemesterId, selectedOfferingCode, selectedComponentCode]);

  // Reset attendance drafts when context selectors change
  useEffect(() => {
    setAttDrafts({});
    setFeedback(null);
  }, [selectedSemesterId, selectedOfferingCode, snapshotDate, attendanceScope, condonationStatus]);

  const getSavedDraftForMark = (latest: DemoAssessmentRecord | null): MarkDraft => {
    if (!latest) {
      return {
        status: "missing_unrecorded",
        rawScore: "",
        submittedDate: "",
        gradedDate: "",
        retakeDate: "",
      };
    }
    return {
      status: latest.attemptStatus,
      rawScore: latest.rawScore === null ? "" : String(latest.rawScore),
      submittedDate: latest.submittedDate ?? "",
      gradedDate: latest.gradedDate ?? "",
      retakeDate: latest.retakeDate ?? "",
    };
  };

  const getEffectiveMarkDraft = (studentId: string, latest: DemoAssessmentRecord | null): MarkDraft => {
    return markDrafts[studentId] ?? getSavedDraftForMark(latest);
  };

  const isMarkDirty = (draft: MarkDraft, latest: DemoAssessmentRecord | null): boolean => {
    const baseline = getSavedDraftForMark(latest);
    return (
      draft.status !== baseline.status ||
      draft.rawScore.trim() !== baseline.rawScore.trim() ||
      draft.submittedDate !== baseline.submittedDate ||
      draft.gradedDate !== baseline.gradedDate ||
      draft.retakeDate !== baseline.retakeDate
    );
  };

  const validateMarkDraft = (
    draft: MarkDraft,
    latest: DemoAssessmentRecord | null,
    maxScore: number
  ): string | null => {
    const parsedScore = parseOptionalNumber(draft.rawScore);
    if (!parsedScore.valid) return "Score must be a valid number.";
    const scoreErr = validateMarkInput(parsedScore.value, maxScore, draft.status);
    if (scoreErr) return scoreErr;
    return validateAttemptDates({
      attemptSeq: latest?.attemptSeq ?? 1,
      isRetake: latest?.isRetake ?? false,
      attemptStatus: draft.status,
      submittedDate: draft.submittedDate || null,
      gradedDate: draft.gradedDate || null,
      retakeDate: draft.retakeDate || null,
    });
  };

  const updateMarkField = (
    studentId: string,
    latest: DemoAssessmentRecord | null,
    patch: Partial<MarkDraft>
  ) => {
    setFeedback(null);
    setMarkDrafts((prev) => {
      const current = prev[studentId] ?? getSavedDraftForMark(latest);
      return { ...prev, [studentId]: { ...current, ...patch } };
    });
  };

  const saveSingleMarkRow = (studentId: string, latest: DemoAssessmentRecord | null): { ok: boolean; error?: string } => {
    if (!selectedOfferingCode || !selectedComponent) {
      return { ok: false, error: "Select an offering and component first." };
    }
    const draft = getEffectiveMarkDraft(studentId, latest);
    const maxScore = latest ? latest.maxScoreAtEntry : selectedComponent.maxScore;
    const err = validateMarkDraft(draft, latest, maxScore);
    if (err) return { ok: false, error: err };

    const parsedScore = parseOptionalNumber(draft.rawScore).value;
    if (latest) {
      return updateAssessmentAttempt(latest.recordId, {
        rawScore: parsedScore,
        maxScoreAtEntry: maxScore,
        attemptStatus: draft.status,
        submittedDate: draft.submittedDate || null,
        gradedDate: draft.gradedDate || null,
        retakeDate: draft.retakeDate || null,
      });
    }
    return addAssessmentAttempt({
      anonymousStudentId: studentId,
      offeringCode: selectedOfferingCode,
      componentCode: selectedComponent.componentCode,
      attemptSeq: 1,
      isInitialAttempt: true,
      isRetake: false,
      retakeDate: null,
      rawScore: parsedScore,
      maxScoreAtEntry: maxScore,
      attemptStatus: draft.status,
      submittedDate: draft.submittedDate || null,
      gradedDate: draft.gradedDate || null,
    });
  };

  const handleSaveAllMarks = () => {
    if (!selectedComponent) return;
    let saved = 0;
    let failed = 0;
    const clearedIds: string[] = [];

    for (const student of enrolledStudents) {
      const attempts = attemptsByStudent.get(student.anonymousStudentId) ?? [];
      const latest = attempts.length > 0 ? attempts[attempts.length - 1] : null;
      const draft = getEffectiveMarkDraft(student.anonymousStudentId, latest);
      if (!isMarkDirty(draft, latest)) continue;

      const res = saveSingleMarkRow(student.anonymousStudentId, latest);
      if (res.ok) {
        saved += 1;
        clearedIds.push(student.anonymousStudentId);
      } else {
        failed += 1;
      }
    }

    if (clearedIds.length > 0) {
      setMarkDrafts((prev) => {
        const next = { ...prev };
        for (const id of clearedIds) delete next[id];
        return next;
      });
    }

    if (saved === 0 && failed === 0) {
      setFeedback({ kind: "error", text: "No modified mark rows to save." });
    } else if (failed > 0) {
      setFeedback({
        kind: "error",
        text: `Saved ${saved} record${saved === 1 ? "" : "s"}. ${failed} row${failed === 1 ? " has" : "s have"} validation errors and were not saved.`,
      });
    } else {
      setFeedback({
        kind: "success",
        text: `Saved ${saved} assessment mark record${saved === 1 ? "" : "s"}. Dashboard metrics updated.`,
      });
    }
  };

  const markStats = useMemo(() => {
    if (!selectedComponent) return { saved: 0, edited: 0, invalid: 0, missing: 0 };
    let saved = 0;
    let edited = 0;
    let invalid = 0;
    let missing = 0;
    for (const st of enrolledStudents) {
      const attempts = attemptsByStudent.get(st.anonymousStudentId) ?? [];
      const latest = attempts.length > 0 ? attempts[attempts.length - 1] : null;
      const draft = getEffectiveMarkDraft(st.anonymousStudentId, latest);
      const dirty = isMarkDirty(draft, latest);
      const maxScore = latest ? latest.maxScoreAtEntry : selectedComponent.maxScore;
      const err = dirty ? validateMarkDraft(draft, latest, maxScore) : null;
      if (err) invalid += 1;
      else if (dirty) edited += 1;
      else if (!latest || latest.attemptStatus === "missing_unrecorded") missing += 1;
      else saved += 1;
    }
    return { saved, edited, invalid, missing };
  }, [enrolledStudents, attemptsByStudent, markDrafts, selectedComponent]);

  // Attempt modal helpers
  const openAttemptModal = (studentId: string) => {
    setAttemptModalStudentId(studentId);
    setEditingAttemptId(null);
    setEditAttemptError(null);
    setRetakeError(null);
    setRetakeDraft({
      status: "scored",
      rawScore: "",
      submittedDate: "",
      gradedDate: "",
      retakeDate: new Date().toISOString().slice(0, 10),
    });
  };

  const startEditAttempt = (rec: DemoAssessmentRecord) => {
    setEditingAttemptId(rec.recordId);
    setEditAttemptError(null);
    setEditAttemptMaxScore(String(rec.maxScoreAtEntry));
    setEditAttemptDraft({
      status: rec.attemptStatus,
      rawScore: rec.rawScore === null ? "" : String(rec.rawScore),
      submittedDate: rec.submittedDate ?? "",
      gradedDate: rec.gradedDate ?? "",
      retakeDate: rec.retakeDate ?? "",
    });
  };

  const handleSaveEditedAttempt = (e: FormEvent) => {
    e.preventDefault();
    if (!editingAttemptId) return;
    setEditAttemptError(null);
    const parsedMax = parseOptionalNumber(editAttemptMaxScore);
    const parsedScore = parseOptionalNumber(editAttemptDraft.rawScore);
    if (!parsedMax.valid || parsedMax.value === null || parsedMax.value <= 0) {
      setEditAttemptError("Maximum score must be greater than 0.");
      return;
    }
    if (!parsedScore.valid) {
      setEditAttemptError("Score must be a valid number.");
      return;
    }
    const res = updateAssessmentAttempt(editingAttemptId, {
      rawScore: parsedScore.value,
      maxScoreAtEntry: parsedMax.value,
      attemptStatus: editAttemptDraft.status,
      submittedDate: editAttemptDraft.submittedDate || null,
      gradedDate: editAttemptDraft.gradedDate || null,
      retakeDate: editAttemptDraft.retakeDate || null,
    });
    if (!res.ok) {
      setEditAttemptError(res.error ?? "Unable to update attempt.");
      return;
    }
    setEditingAttemptId(null);
    setFeedback({ kind: "success", text: `Updated attempt ${editingAttemptId}.` });
  };

  const handleAddRetake = (e: FormEvent, nextSeq: number) => {
    e.preventDefault();
    if (!attemptModalStudentId || !selectedOfferingCode || !selectedComponent) return;
    setRetakeError(null);
    const parsedScore = parseOptionalNumber(retakeDraft.rawScore);
    if (!parsedScore.valid) {
      setRetakeError("Score must be a valid number.");
      return;
    }
    const res = addAssessmentAttempt({
      anonymousStudentId: attemptModalStudentId,
      offeringCode: selectedOfferingCode,
      componentCode: selectedComponent.componentCode,
      attemptSeq: nextSeq,
      isInitialAttempt: nextSeq === 1,
      isRetake: nextSeq > 1,
      retakeDate: nextSeq > 1 ? retakeDraft.retakeDate || null : null,
      rawScore: parsedScore.value,
      maxScoreAtEntry: selectedComponent.maxScore,
      attemptStatus: retakeDraft.status,
      submittedDate: retakeDraft.submittedDate || null,
      gradedDate: retakeDraft.gradedDate || null,
    });
    if (!res.ok) {
      setRetakeError(res.error ?? "Unable to record attempt.");
      return;
    }
    setRetakeDraft({
      status: "scored",
      rawScore: "",
      submittedDate: "",
      gradedDate: "",
      retakeDate: new Date().toISOString().slice(0, 10),
    });
    setFeedback({
      kind: "success",
      text: `Recorded attempt #${nextSeq} for ${attemptModalStudentId}. Prior attempts preserved.`,
    });
  };

  // Attendance lookup for exact natural key on selected date/scope/condonation
  const existingSnapshotByStudent = useMemo(() => {
    const map = new Map<string, DemoAttendanceRecord>();
    for (const r of dataset.attendanceRecords) {
      if (
        r.offeringCode === selectedOfferingCode &&
        r.scope === attendanceScope &&
        r.asOfDate === snapshotDate &&
        r.condonationStatus === condonationStatus
      ) {
        map.set(r.anonymousStudentId, r);
      }
    }
    return map;
  }, [dataset.attendanceRecords, selectedOfferingCode, attendanceScope, snapshotDate, condonationStatus]);

  const offeringSnapshots = useMemo(() => {
    const q = historyFilterStudent.trim().toLowerCase();
    return dataset.attendanceRecords
      .filter((r) => {
        if (r.offeringCode !== selectedOfferingCode) return false;
        if (q && !r.anonymousStudentId.toLowerCase().includes(q)) return false;
        if (historyFilterDate && r.asOfDate !== historyFilterDate) return false;
        return true;
      })
      .sort((a, b) => (a.asOfDate === b.asOfDate ? b.recordId.localeCompare(a.recordId) : b.asOfDate.localeCompare(a.asOfDate)));
  }, [dataset.attendanceRecords, selectedOfferingCode, historyFilterStudent, historyFilterDate]);

  const latestOfferingSnapshotDate = useMemo(() => {
    const dates = dataset.attendanceRecords
      .filter((r) => r.offeringCode === selectedOfferingCode)
      .map((r) => r.asOfDate)
      .sort();
    return dates.length > 0 ? dates[dates.length - 1] : null;
  }, [dataset.attendanceRecords, selectedOfferingCode]);

  const getAttendanceDraft = (studentId: string): AttendanceDraft =>
    attDrafts[studentId] ?? { conducted: "", attended: "", approvedLeave: "" };

  const validateAttendanceDraft = (draft: AttendanceDraft): {
    hasAnyInput: boolean;
    error: string | null;
    conducted: number | null;
    attended: number | null;
    approvedLeave: number | null;
  } => {
    const hasAnyInput =
      draft.conducted.trim() !== "" || draft.attended.trim() !== "" || draft.approvedLeave.trim() !== "";
    if (!hasAnyInput) {
      return { hasAnyInput: false, error: null, conducted: null, attended: null, approvedLeave: null };
    }
    if (!isValidIsoDate(snapshotDate)) {
      return { hasAnyInput: true, error: "Select a valid snapshot date.", conducted: null, attended: null, approvedLeave: null };
    }
    const c = parseOptionalInteger(draft.conducted);
    const a = parseOptionalInteger(draft.attended);
    const l = parseOptionalInteger(draft.approvedLeave);
    if (!c.valid || !a.valid || !l.valid) {
      return { hasAnyInput: true, error: "Class counts must be whole numbers.", conducted: null, attended: null, approvedLeave: null };
    }
    if (c.value === null || a.value === null) {
      return { hasAnyInput: true, error: "Enter both conducted and attended counts (0 is allowed).", conducted: null, attended: null, approvedLeave: null };
    }
    const leaveVal = l.value ?? 0;
    const err = validateAttendanceInput(c.value, a.value, leaveVal);
    return { hasAnyInput: true, error: err, conducted: c.value, attended: a.value, approvedLeave: leaveVal };
  };

  const handleSaveSingleSnapshot = (studentId: string) => {
    const draft = getAttendanceDraft(studentId);
    const check = validateAttendanceDraft(draft);
    if (!check.hasAnyInput) {
      setFeedback({ kind: "error", text: `Enter class counts for ${studentId} before saving.` });
      return;
    }
    if (check.error) {
      setFeedback({ kind: "error", text: `${studentId}: ${check.error}` });
      return;
    }
    const res = addAttendanceSnapshot({
      anonymousStudentId: studentId,
      offeringCode: selectedOfferingCode,
      scope: attendanceScope,
      asOfDate: snapshotDate,
      classesConducted: check.conducted,
      classesAttended: check.attended,
      classesApprovedLeave: check.approvedLeave,
      condonationStatus,
    });
    if (!res.ok) {
      setFeedback({ kind: "error", text: res.error ?? "Unable to save attendance snapshot." });
      return;
    }
    setAttDrafts((prev) => {
      const next = { ...prev };
      delete next[studentId];
      return next;
    });
    setFeedback({
      kind: "success",
      text: `Saved attendance snapshot (${res.recordId}) for ${studentId} on ${snapshotDate}.`,
    });
  };

  const handleSaveAllSnapshots = () => {
    let saved = 0;
    let failed = 0;
    const cleared: string[] = [];

    for (const st of enrolledStudents) {
      if (existingSnapshotByStudent.has(st.anonymousStudentId)) continue;
      const draft = getAttendanceDraft(st.anonymousStudentId);
      const check = validateAttendanceDraft(draft);
      if (!check.hasAnyInput) continue;
      if (check.error) {
        failed += 1;
        continue;
      }
      const res = addAttendanceSnapshot({
        anonymousStudentId: st.anonymousStudentId,
        offeringCode: selectedOfferingCode,
        scope: attendanceScope,
        asOfDate: snapshotDate,
        classesConducted: check.conducted,
        classesAttended: check.attended,
        classesApprovedLeave: check.approvedLeave,
        condonationStatus,
      });
      if (res.ok) {
        saved += 1;
        cleared.push(st.anonymousStudentId);
      } else {
        failed += 1;
      }
    }

    if (cleared.length > 0) {
      setAttDrafts((prev) => {
        const next = { ...prev };
        for (const id of cleared) delete next[id];
        return next;
      });
    }

    if (saved === 0 && failed === 0) {
      setFeedback({ kind: "error", text: "No new attendance entries to save." });
    } else if (failed > 0) {
      setFeedback({
        kind: "error",
        text: `Saved ${saved} snapshot${saved === 1 ? "" : "s"}. ${failed} row${failed === 1 ? " failed" : "s failed"} validation and were not saved.`,
      });
    } else {
      setFeedback({
        kind: "success",
        text: `Saved ${saved} new attendance snapshot${saved === 1 ? "" : "s"} for ${snapshotDate}. Dashboard metrics updated.`,
      });
    }
  };

  const openEditSnapshotModal = (rec: DemoAttendanceRecord) => {
    setEditingSnapshot(rec);
    setEditSnapshotError(null);
    setEditSnapshotDraft({
      conducted: rec.classesConducted === null ? "" : String(rec.classesConducted),
      attended: rec.classesAttended === null ? "" : String(rec.classesAttended),
      approvedLeave: rec.classesApprovedLeave === null ? "" : String(rec.classesApprovedLeave),
    });
  };

  const handleSaveEditedSnapshot = (e: FormEvent) => {
    e.preventDefault();
    if (!editingSnapshot) return;
    setEditSnapshotError(null);
    const c = parseOptionalInteger(editSnapshotDraft.conducted);
    const a = parseOptionalInteger(editSnapshotDraft.attended);
    const l = parseOptionalInteger(editSnapshotDraft.approvedLeave);
    if (!c.valid || !a.valid || !l.valid) {
      setEditSnapshotError("Class counts must be whole numbers.");
      return;
    }
    const res = updateAttendanceSnapshot(editingSnapshot.recordId, {
      classesConducted: c.value,
      classesAttended: a.value,
      classesApprovedLeave: l.value ?? 0,
    });
    if (!res.ok) {
      setEditSnapshotError(res.error ?? "Unable to update attendance snapshot.");
      return;
    }
    setEditingSnapshot(null);
    setFeedback({ kind: "success", text: `Updated attendance snapshot ${editingSnapshot.recordId}.` });
  };

  const modalStudentAttempts = useMemo(
    () => (attemptModalStudentId ? attemptsByStudent.get(attemptModalStudentId) ?? [] : []),
    [attemptModalStudentId, attemptsByStudent]
  );

  const nextRetakeSeq = modalStudentAttempts.reduce((m, r) => Math.max(m, r.attemptSeq), 0) + 1;

  return (
    <div className="space-y-5">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-[#0F2747]">Marks & Attendance Entry</h1>
          <p className="text-sm text-slate-600 mt-0.5">
            Enter and review assessment marks (with attempt history) and dated attendance snapshots. Explicit zero values are preserved separately from blank/missing records.
          </p>
        </div>
      </div>

      {/* Tabs */}
      <div className="border-b border-slate-200 flex gap-6">
        <button
          type="button"
          onClick={() => {
            setActiveTab("marks");
            setFeedback(null);
          }}
          className={`pb-2.5 text-sm font-medium border-b-2 transition-colors ${
            activeTab === "marks"
              ? "border-[#0F2747] text-[#0F2747]"
              : "border-transparent text-slate-500 hover:text-slate-700"
          }`}
        >
          Assessment Marks
        </button>
        <button
          type="button"
          onClick={() => {
            setActiveTab("attendance");
            setFeedback(null);
          }}
          className={`pb-2.5 text-sm font-medium border-b-2 transition-colors ${
            activeTab === "attendance"
              ? "border-[#0F2747] text-[#0F2747]"
              : "border-transparent text-slate-500 hover:text-slate-700"
          }`}
        >
          Attendance
        </button>
      </div>

      {/* Shared Feedback Banner */}
      {feedback && (
        <div
          className={`flex items-center justify-between gap-3 rounded-lg border px-4 py-2.5 text-xs ${
            feedback.kind === "success"
              ? "border-emerald-200 bg-emerald-50 text-emerald-900"
              : "border-red-200 bg-red-50 text-red-900"
          }`}
        >
          <div className="flex items-center gap-2">
            {feedback.kind === "success" ? (
              <CheckCircle2 className="h-4 w-4 text-emerald-700 shrink-0" />
            ) : (
              <AlertCircle className="h-4 w-4 text-red-700 shrink-0" />
            )}
            <span>{feedback.text}</span>
          </div>
          <button
            type="button"
            aria-label="Dismiss message"
            onClick={() => setFeedback(null)}
            className="text-slate-500 hover:text-slate-800"
          >
            <X className="h-3.5 w-3.5" />
          </button>
        </div>
      )}

      {/* ==================== ASSESSMENT MARKS TAB ==================== */}
      {activeTab === "marks" && (
        <div className="space-y-4">
          {/* Context Selectors */}
          <div className="rounded-lg border border-slate-200 bg-white p-4 grid grid-cols-1 md:grid-cols-3 gap-3">
            <label className="space-y-1 text-xs">
              <span className="font-medium text-slate-700">Academic Semester</span>
              <select
                aria-label="Select academic semester"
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
            <label className="space-y-1 text-xs">
              <span className="font-medium text-slate-700">Subject Offering</span>
              <select
                aria-label="Select subject offering"
                value={selectedOfferingCode}
                onChange={(e) => setSelectedOfferingCode(e.target.value)}
                disabled={offeringsInSemester.length === 0}
                className="w-full rounded-md border border-slate-200 bg-white px-3 py-2 text-sm text-slate-800 focus:border-blue-500 focus:outline-none disabled:bg-slate-50"
              >
                {offeringsInSemester.length === 0 ? (
                  <option value="">No offerings in semester</option>
                ) : (
                  offeringsInSemester.map((o) => {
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
            <label className="space-y-1 text-xs">
              <span className="font-medium text-slate-700">Assessment Component</span>
              <select
                aria-label="Select assessment component"
                value={selectedComponentCode}
                onChange={(e) => setSelectedComponentCode(e.target.value)}
                disabled={componentsInOffering.length === 0}
                className="w-full rounded-md border border-slate-200 bg-white px-3 py-2 text-sm text-slate-800 focus:border-blue-500 focus:outline-none disabled:bg-slate-50"
              >
                {componentsInOffering.length === 0 ? (
                  <option value="">No components configured</option>
                ) : (
                  componentsInOffering.map((c) => (
                    <option key={c.componentCode} value={c.componentCode}>
                      {c.componentCode} — {c.label} (Max {c.maxScore})
                    </option>
                  ))
                )}
              </select>
            </label>
          </div>

          {!selectedOffering || !selectedComponent ? (
            <div className="rounded-lg border border-slate-200 bg-white px-6 py-10 text-center text-sm text-slate-500">
              {offeringsInSemester.length === 0
                ? "No subject offerings exist for this semester. Add an offering in Subjects first."
                : "No assessment components are configured for this offering. Add a component in Subjects first."}
            </div>
          ) : (
            <>
              {/* Component Info & Summary Bar */}
              <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3 rounded-lg border border-slate-200 bg-slate-50 px-4 py-3 text-xs">
                <div className="flex flex-wrap items-center gap-x-4 gap-y-1 text-slate-700">
                  <span>
                    <strong className="text-[#0F2747]">{selectedComponent.label}</strong>
                    {" · "}
                    Max Marks: <strong className="tabular-nums">{selectedComponent.maxScore}</strong>
                  </span>
                  <span>Scheduled: <span className="font-mono">{selectedComponent.scheduledDate}</span></span>
                  <span>
                    Internal Weight: <span className="tabular-nums">{selectedComponent.weightWithinInternalPct}%</span>
                  </span>
                  <span className="text-slate-500">
                    Saved: {markStats.saved} · Edited: {markStats.edited} · Invalid: {markStats.invalid} · Missing: {markStats.missing}
                  </span>
                </div>
                <button
                  type="button"
                  onClick={handleSaveAllMarks}
                  disabled={markStats.edited === 0 && markStats.invalid === 0}
                  className="inline-flex items-center justify-center gap-1.5 rounded-md bg-[#0F2747] px-3.5 py-1.5 text-xs font-medium text-white hover:bg-[#1E3A5F] disabled:opacity-45 disabled:cursor-not-allowed shrink-0"
                >
                  <Save className="h-3.5 w-3.5" />
                  Save Valid Changes
                </button>
              </div>

              {/* Editable Marks Table */}
              <div className="rounded-lg border border-slate-200 bg-white overflow-hidden">
                <div className="overflow-x-auto">
                  <table className="w-full text-left text-xs">
                    <thead className="bg-slate-50 border-b border-slate-200 text-slate-600">
                      <tr>
                        <th className="px-4 py-2.5 font-medium">Student ID</th>
                        <th className="px-3 py-2.5 font-medium">Status</th>
                        <th className="px-3 py-2.5 font-medium">Raw Score / Max</th>
                        <th className="px-3 py-2.5 font-medium">Submitted Date</th>
                        <th className="px-3 py-2.5 font-medium">Graded Date</th>
                        <th className="px-3 py-2.5 font-medium">Attempts</th>
                        <th className="px-3 py-2.5 font-medium">State</th>
                        <th className="px-4 py-2.5 font-medium text-right">Action</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100">
                      {enrolledStudents.length === 0 ? (
                        <tr>
                          <td colSpan={8} className="px-5 py-8 text-center text-slate-500">
                            No enrolled or recorded students found for this offering.
                          </td>
                        </tr>
                      ) : (
                        enrolledStudents.map((st, rowIdx) => {
                          const attempts = attemptsByStudent.get(st.anonymousStudentId) ?? [];
                          const latest = attempts.length > 0 ? attempts[attempts.length - 1] : null;
                          const draft = getEffectiveMarkDraft(st.anonymousStudentId, latest);
                          const dirty = isMarkDirty(draft, latest);
                          const maxScore = latest ? latest.maxScoreAtEntry : selectedComponent.maxScore;
                          const validationErr = dirty || draft.rawScore !== "" ? validateMarkDraft(draft, latest, maxScore) : null;
                          const isInvalid = Boolean(validationErr);
                          const enrollStatus = st.enrollmentStatus ?? "active";

                          let stateLabel = "Missing";
                          let stateBadge = "border-slate-200 bg-slate-100 text-slate-600";
                          if (isInvalid) {
                            stateLabel = "Invalid";
                            stateBadge = "border-red-200 bg-red-50 text-red-700";
                          } else if (dirty) {
                            stateLabel = "Edited";
                            stateBadge = "border-blue-200 bg-blue-50 text-blue-700";
                          } else if (latest && latest.attemptStatus !== "missing_unrecorded") {
                            stateLabel = "Saved";
                            stateBadge = "border-emerald-200 bg-emerald-50 text-emerald-700";
                          }

                          return (
                            <tr
                              key={st.anonymousStudentId}
                              className={
                                isInvalid
                                  ? "bg-red-50/40"
                                  : dirty
                                  ? "bg-blue-50/30"
                                  : "hover:bg-slate-50/60"
                              }
                            >
                              <td className="px-4 py-2.5 align-top whitespace-nowrap">
                                <div className="font-mono text-[11px] font-medium text-slate-900">
                                  {st.anonymousStudentId}
                                </div>
                                <div className="text-[10px] text-slate-500">
                                  {latest ? `Seq #${latest.attemptSeq}${latest.isRetake ? " (Retake)" : ""}` : "No attempt yet"}
                                  {enrollStatus !== "active" ? ` · ${enrollStatus}` : ""}
                                </div>
                              </td>
                              <td className="px-3 py-2.5 align-top">
                                <select
                                  aria-label={`Status for ${st.anonymousStudentId}`}
                                  value={draft.status}
                                  onChange={(e) => {
                                    const nextStatus = e.target.value as AttemptStatus;
                                    updateMarkField(st.anonymousStudentId, latest, {
                                      status: nextStatus,
                                      rawScore: nextStatus === "scored" ? draft.rawScore : "",
                                      gradedDate:
                                        nextStatus === "not_yet_conducted" || nextStatus === "pending_grading"
                                          ? ""
                                          : draft.gradedDate,
                                      submittedDate: nextStatus === "not_yet_conducted" ? "" : draft.submittedDate,
                                    });
                                  }}
                                  className="rounded border border-slate-200 bg-white px-2 py-1 text-xs text-slate-800 focus:border-blue-500 focus:outline-none"
                                >
                                  {ATTEMPT_STATUS_OPTIONS.map((opt) => (
                                    <option key={opt.value} value={opt.value}>
                                      {opt.label}
                                    </option>
                                  ))}
                                </select>
                              </td>
                              <td className="px-3 py-2.5 align-top">
                                <div className="flex items-center gap-1.5">
                                  <input
                                    id={`mark-score-${rowIdx}`}
                                    type="text"
                                    inputMode="decimal"
                                    aria-label={`Score for ${st.anonymousStudentId}`}
                                    value={draft.rawScore}
                                    placeholder={draft.status === "scored" ? "0–" + maxScore : "—"}
                                    onKeyDown={(e) => moveGridFocus(e, "mark-score", rowIdx, enrolledStudents.length)}
                                    onChange={(e) =>
                                      updateMarkField(st.anonymousStudentId, latest, { rawScore: e.target.value })
                                    }
                                    className={`w-20 rounded border px-2 py-1 text-right font-mono tabular-nums text-xs focus:outline-none ${
                                      isInvalid
                                        ? "border-red-400 bg-white focus:border-red-500"
                                        : "border-slate-200 bg-white focus:border-blue-500"
                                    }`}
                                  />
                                  <span className="text-slate-500 tabular-nums">/ {maxScore}</span>
                                </div>
                                {validationErr && (
                                  <div className="mt-1 text-[10px] text-red-700 max-w-[200px] leading-tight">
                                    {validationErr}
                                  </div>
                                )}
                              </td>
                              <td className="px-3 py-2.5 align-top">
                                <input
                                  type="date"
                                  aria-label={`Submitted date for ${st.anonymousStudentId}`}
                                  value={draft.submittedDate}
                                  onChange={(e) =>
                                    updateMarkField(st.anonymousStudentId, latest, { submittedDate: e.target.value })
                                  }
                                  className="rounded border border-slate-200 bg-white px-2 py-1 text-[11px] text-slate-700 focus:border-blue-500 focus:outline-none"
                                />
                              </td>
                              <td className="px-3 py-2.5 align-top">
                                <input
                                  type="date"
                                  aria-label={`Graded date for ${st.anonymousStudentId}`}
                                  value={draft.gradedDate}
                                  onChange={(e) =>
                                    updateMarkField(st.anonymousStudentId, latest, { gradedDate: e.target.value })
                                  }
                                  className="rounded border border-slate-200 bg-white px-2 py-1 text-[11px] text-slate-700 focus:border-blue-500 focus:outline-none"
                                />
                              </td>
                              <td className="px-3 py-2.5 align-top whitespace-nowrap">
                                <button
                                  type="button"
                                  onClick={() => openAttemptModal(st.anonymousStudentId)}
                                  className="inline-flex items-center gap-1 rounded border border-slate-200 bg-white px-2 py-1 text-[11px] font-medium text-slate-700 hover:bg-slate-50"
                                >
                                  <History className="h-3 w-3 text-slate-500" />
                                  {attempts.length === 0 ? "History" : `${attempts.length} attempt${attempts.length === 1 ? "" : "s"}`}
                                </button>
                              </td>
                              <td className="px-3 py-2.5 align-top whitespace-nowrap">
                                <span className={`inline-flex rounded-full border px-2 py-0.5 text-[10px] font-medium ${stateBadge}`}>
                                  {stateLabel}
                                </span>
                              </td>
                              <td className="px-4 py-2.5 align-top text-right whitespace-nowrap">
                                <button
                                  type="button"
                                  disabled={!dirty || isInvalid}
                                  onClick={() => {
                                    const res = saveSingleMarkRow(st.anonymousStudentId, latest);
                                    if (!res.ok) {
                                      setFeedback({ kind: "error", text: `${st.anonymousStudentId}: ${res.error}` });
                                      return;
                                    }
                                    setMarkDrafts((prev) => {
                                      const next = { ...prev };
                                      delete next[st.anonymousStudentId];
                                      return next;
                                    });
                                    setFeedback({
                                      kind: "success",
                                      text: latest
                                        ? `Updated ${st.anonymousStudentId} (${selectedComponent.componentCode}, attempt #${latest.attemptSeq}).`
                                        : `Saved initial attempt for ${st.anonymousStudentId} (${selectedComponent.componentCode}).`,
                                    });
                                  }}
                                  className="rounded border border-slate-200 bg-white px-2.5 py-1 text-[11px] font-medium text-[#0F2747] hover:bg-slate-50 disabled:opacity-40 disabled:cursor-not-allowed"
                                >
                                  {latest ? "Save" : "Record"}
                                </button>
                              </td>
                            </tr>
                          );
                        })
                      )}
                    </tbody>
                  </table>
                </div>
                <div className="border-t border-slate-100 bg-slate-50 px-4 py-2 text-[11px] text-slate-500">
                  Keyboard tip: use Enter, Arrow Up, or Arrow Down to move across score cells. To add a retake without replacing Attempt #1, open the student&apos;s Attempts button.
                </div>
              </div>
            </>
          )}
        </div>
      )}

      {/* ==================== ATTENDANCE TAB ==================== */}
      {activeTab === "attendance" && (
        <div className="space-y-4">
          {/* Context Selectors */}
          <div className="rounded-lg border border-slate-200 bg-white p-4 grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-3">
            <label className="space-y-1 text-xs">
              <span className="font-medium text-slate-700">Academic Semester</span>
              <select
                aria-label="Attendance semester"
                value={selectedSemesterId}
                onChange={(e) => setSelectedSemesterId(e.target.value)}
                className="w-full rounded-md border border-slate-200 bg-white px-2.5 py-2 text-xs text-slate-800 focus:border-blue-500 focus:outline-none"
              >
                {dataset.semesters.map((s) => (
                  <option key={s.semesterId} value={s.semesterId}>
                    {s.label}
                  </option>
                ))}
              </select>
            </label>
            <label className="space-y-1 text-xs lg:col-span-1">
              <span className="font-medium text-slate-700">Subject Offering</span>
              <select
                aria-label="Attendance offering"
                value={selectedOfferingCode}
                onChange={(e) => setSelectedOfferingCode(e.target.value)}
                disabled={offeringsInSemester.length === 0}
                className="w-full rounded-md border border-slate-200 bg-white px-2.5 py-2 text-xs text-slate-800 focus:border-blue-500 focus:outline-none disabled:bg-slate-50"
              >
                {offeringsInSemester.length === 0 ? (
                  <option value="">No offerings</option>
                ) : (
                  offeringsInSemester.map((o) => {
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
            <label className="space-y-1 text-xs">
              <span className="font-medium text-slate-700">Snapshot Date</span>
              <input
                type="date"
                aria-label="Attendance snapshot date"
                value={snapshotDate}
                onChange={(e) => setSnapshotDate(e.target.value)}
                className="w-full rounded-md border border-slate-200 bg-white px-2.5 py-1.5 text-xs text-slate-800 focus:border-blue-500 focus:outline-none"
              />
            </label>
            <label className="space-y-1 text-xs">
              <span className="font-medium text-slate-700">Attendance Scope</span>
              <select
                aria-label="Attendance scope"
                value={attendanceScope}
                onChange={(e) => setAttendanceScope(e.target.value as AttendanceScope)}
                className="w-full rounded-md border border-slate-200 bg-white px-2.5 py-2 text-xs text-slate-800 focus:border-blue-500 focus:outline-none"
              >
                {ATTENDANCE_SCOPES.map((sc) => (
                  <option key={sc.value} value={sc.value}>
                    {sc.label}
                  </option>
                ))}
              </select>
            </label>
            <label className="space-y-1 text-xs">
              <span className="font-medium text-slate-700">Condonation Status</span>
              <select
                aria-label="Condonation status"
                value={condonationStatus}
                onChange={(e) => setCondonationStatus(e.target.value as CondonationStatus)}
                className="w-full rounded-md border border-slate-200 bg-white px-2.5 py-2 text-xs text-slate-800 focus:border-blue-500 focus:outline-none"
              >
                {CONDONATION_OPTIONS.map((opt) => (
                  <option key={opt.value} value={opt.value}>
                    {opt.label}
                  </option>
                ))}
              </select>
            </label>
          </div>

          {!selectedOffering ? (
            <div className="rounded-lg border border-slate-200 bg-white px-6 py-10 text-center text-sm text-slate-500">
              No subject offerings exist for this semester. Add an offering in Subjects first.
            </div>
          ) : (
            <>
              {/* Info & Save Bar */}
              <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3 rounded-lg border border-slate-200 bg-slate-50 px-4 py-3 text-xs">
                <div className="text-slate-700">
                  New snapshot date: <strong className="font-mono">{snapshotDate || "—"}</strong>
                  {latestOfferingSnapshotDate && (
                    <span className="ml-3 text-slate-500">
                      Latest saved snapshot:{" "}
                      <button
                        type="button"
                        onClick={() => setHistoryFilterDate(latestOfferingSnapshotDate)}
                        className="font-mono underline text-blue-700 hover:text-blue-900"
                      >
                        {latestOfferingSnapshotDate}
                      </button>
                    </span>
                  )}
                </div>
                <button
                  type="button"
                  onClick={handleSaveAllSnapshots}
                  className="inline-flex items-center justify-center gap-1.5 rounded-md bg-[#0F2747] px-3.5 py-1.5 text-xs font-medium text-white hover:bg-[#1E3A5F] shrink-0"
                >
                  <Save className="h-3.5 w-3.5" />
                  Save New Snapshots
                </button>
              </div>

              {/* Editable New Snapshot Table */}
              <div className="rounded-lg border border-slate-200 bg-white overflow-hidden">
                <div className="overflow-x-auto">
                  <table className="w-full text-left text-xs">
                    <thead className="bg-slate-50 border-b border-slate-200 text-slate-600">
                      <tr>
                        <th className="px-4 py-2.5 font-medium">Student ID</th>
                        <th className="px-3 py-2.5 font-medium">Conducted</th>
                        <th className="px-3 py-2.5 font-medium">Attended</th>
                        <th className="px-3 py-2.5 font-medium">Approved Leave</th>
                        <th className="px-3 py-2.5 font-medium">Calculated %</th>
                        <th className="px-3 py-2.5 font-medium">State</th>
                        <th className="px-4 py-2.5 font-medium text-right">Action</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100">
                      {enrolledStudents.length === 0 ? (
                        <tr>
                          <td colSpan={7} className="px-5 py-8 text-center text-slate-500">
                            No enrolled students found for this offering.
                          </td>
                        </tr>
                      ) : (
                        enrolledStudents.map((st, rowIdx) => {
                          const existing = existingSnapshotByStudent.get(st.anonymousStudentId) ?? null;
                          const draft = getAttendanceDraft(st.anonymousStudentId);
                          const check = validateAttendanceDraft(draft);

                          const displayPct = existing
                            ? calculateAttendancePercentage(existing)
                            : check.hasAnyInput && !check.error && check.conducted !== null && check.attended !== null
                            ? calculateAttendancePercentage({
                                classesConducted: check.conducted,
                                classesAttended: check.attended,
                              })
                            : null;

                          const pctLabel = (() => {
                            const conductedVal = existing ? existing.classesConducted : check.conducted;
                            if (conductedVal === 0 && (existing || (check.hasAnyInput && !check.error))) {
                              return "N/A (0 conducted)";
                            }
                            if (displayPct !== null) return `${displayPct}%`;
                            return "—";
                          })();

                          let badge = "border-slate-200 bg-slate-100 text-slate-600";
                          let label = "Not entered";
                          if (existing) {
                            badge = "border-emerald-200 bg-emerald-50 text-emerald-700";
                            label = "Snapshot exists";
                          } else if (check.error) {
                            badge = "border-red-200 bg-red-50 text-red-700";
                            label = "Invalid";
                          } else if (check.hasAnyInput) {
                            badge = "border-blue-200 bg-blue-50 text-blue-700";
                            label = "Ready";
                          }

                          return (
                            <tr
                              key={st.anonymousStudentId}
                              className={check.error && !existing ? "bg-red-50/40" : existing ? "bg-emerald-50/20" : "hover:bg-slate-50/60"}
                            >
                              <td className="px-4 py-2.5 font-mono text-[11px] font-medium text-slate-900 whitespace-nowrap">
                                {st.anonymousStudentId}
                              </td>
                              <td className="px-3 py-2.5">
                                {existing ? (
                                  <span className="tabular-nums text-slate-700">{existing.classesConducted}</span>
                                ) : (
                                  <input
                                    id={`att-cond-${rowIdx}`}
                                    type="text"
                                    inputMode="numeric"
                                    aria-label={`Classes conducted for ${st.anonymousStudentId}`}
                                    value={draft.conducted}
                                    placeholder="0+"
                                    onKeyDown={(e) => moveGridFocus(e, "att-cond", rowIdx, enrolledStudents.length)}
                                    onChange={(e) =>
                                      setAttDrafts((prev) => ({
                                        ...prev,
                                        [st.anonymousStudentId]: { ...draft, conducted: e.target.value },
                                      }))
                                    }
                                    className="w-20 rounded border border-slate-200 bg-white px-2 py-1 text-right font-mono tabular-nums text-xs focus:border-blue-500 focus:outline-none"
                                  />
                                )}
                              </td>
                              <td className="px-3 py-2.5">
                                {existing ? (
                                  <span className="tabular-nums text-slate-700">{existing.classesAttended}</span>
                                ) : (
                                  <input
                                    id={`att-att-${rowIdx}`}
                                    type="text"
                                    inputMode="numeric"
                                    aria-label={`Classes attended for ${st.anonymousStudentId}`}
                                    value={draft.attended}
                                    placeholder="0+"
                                    onKeyDown={(e) => moveGridFocus(e, "att-att", rowIdx, enrolledStudents.length)}
                                    onChange={(e) =>
                                      setAttDrafts((prev) => ({
                                        ...prev,
                                        [st.anonymousStudentId]: { ...draft, attended: e.target.value },
                                      }))
                                    }
                                    className="w-20 rounded border border-slate-200 bg-white px-2 py-1 text-right font-mono tabular-nums text-xs focus:border-blue-500 focus:outline-none"
                                  />
                                )}
                                {!existing && check.error && (
                                  <div className="mt-1 text-[10px] text-red-700 max-w-[210px] leading-tight">
                                    {check.error}
                                  </div>
                                )}
                              </td>
                              <td className="px-3 py-2.5">
                                {existing ? (
                                  <span className="tabular-nums text-slate-700">{existing.classesApprovedLeave ?? 0}</span>
                                ) : (
                                  <input
                                    id={`att-leave-${rowIdx}`}
                                    type="text"
                                    inputMode="numeric"
                                    aria-label={`Approved leave for ${st.anonymousStudentId}`}
                                    value={draft.approvedLeave}
                                    placeholder="0"
                                    onKeyDown={(e) => moveGridFocus(e, "att-leave", rowIdx, enrolledStudents.length)}
                                    onChange={(e) =>
                                      setAttDrafts((prev) => ({
                                        ...prev,
                                        [st.anonymousStudentId]: { ...draft, approvedLeave: e.target.value },
                                      }))
                                    }
                                    className="w-16 rounded border border-slate-200 bg-white px-2 py-1 text-right font-mono tabular-nums text-xs focus:border-blue-500 focus:outline-none"
                                  />
                                )}
                              </td>
                              <td className="px-3 py-2.5 tabular-nums text-slate-700 whitespace-nowrap">
                                {pctLabel}
                              </td>
                              <td className="px-3 py-2.5 whitespace-nowrap">
                                <span className={`inline-flex rounded-full border px-2 py-0.5 text-[10px] font-medium ${badge}`}>
                                  {label}
                                </span>
                              </td>
                              <td className="px-4 py-2.5 text-right whitespace-nowrap">
                                {existing ? (
                                  <button
                                    type="button"
                                    onClick={() => openEditSnapshotModal(existing)}
                                    className="inline-flex items-center gap-1 rounded border border-slate-200 bg-white px-2.5 py-1 text-[11px] font-medium text-slate-700 hover:bg-slate-50"
                                  >
                                    <Pencil className="h-3 w-3" />
                                    Edit
                                  </button>
                                ) : (
                                  <button
                                    type="button"
                                    disabled={!check.hasAnyInput || Boolean(check.error)}
                                    onClick={() => handleSaveSingleSnapshot(st.anonymousStudentId)}
                                    className="rounded border border-slate-200 bg-white px-2.5 py-1 text-[11px] font-medium text-[#0F2747] hover:bg-slate-50 disabled:opacity-40 disabled:cursor-not-allowed"
                                  >
                                    Save Snapshot
                                  </button>
                                )}
                              </td>
                            </tr>
                          );
                        })
                      )}
                    </tbody>
                  </table>
                </div>
                <div className="border-t border-slate-100 bg-slate-50 px-4 py-2 text-[11px] text-slate-500">
                  Existing snapshots for the same date, scope, and condonation status are locked from silent overwrite. Choose a new date to record a fresh snapshot or click Edit explicitly.
                </div>
              </div>

              {/* Previously Entered Snapshots History */}
              <div className="rounded-lg border border-slate-200 bg-white overflow-hidden">
                <div className="px-4 py-3 border-b border-slate-200 flex flex-col sm:flex-row sm:items-center sm:justify-between gap-2">
                  <div>
                    <h2 className="text-sm font-semibold text-[#0F2747]">
                      Previously Entered Snapshots ({selectedOfferingCode})
                    </h2>
                    <p className="text-[11px] text-slate-500">
                      Historical dated snapshots are preserved immutably unless edited explicitly below.
                    </p>
                  </div>
                  <div className="flex flex-wrap items-center gap-2">
                    <input
                      type="text"
                      value={historyFilterStudent}
                      onChange={(e) => setHistoryFilterStudent(e.target.value)}
                      placeholder="Filter student ID..."
                      className="rounded border border-slate-200 px-2.5 py-1 text-xs focus:border-blue-500 focus:outline-none"
                    />
                    <input
                      type="date"
                      aria-label="Filter snapshots by date"
                      value={historyFilterDate}
                      onChange={(e) => setHistoryFilterDate(e.target.value)}
                      className="rounded border border-slate-200 px-2.5 py-1 text-xs focus:border-blue-500 focus:outline-none"
                    />
                    {(historyFilterStudent || historyFilterDate) && (
                      <button
                        type="button"
                        onClick={() => {
                          setHistoryFilterStudent("");
                          setHistoryFilterDate("");
                        }}
                        className="text-[11px] text-blue-700 hover:underline"
                      >
                        Clear
                      </button>
                    )}
                  </div>
                </div>
                <div className="overflow-x-auto">
                  <table className="w-full text-left text-xs">
                    <thead className="bg-slate-50 border-b border-slate-200 text-slate-600">
                      <tr>
                        <th className="px-4 py-2 font-medium">Date</th>
                        <th className="px-3 py-2 font-medium">Student ID</th>
                        <th className="px-3 py-2 font-medium">Scope</th>
                        <th className="px-3 py-2 font-medium">Conducted</th>
                        <th className="px-3 py-2 font-medium">Attended</th>
                        <th className="px-3 py-2 font-medium">Leave</th>
                        <th className="px-3 py-2 font-medium">%</th>
                        <th className="px-3 py-2 font-medium">Status</th>
                        <th className="px-4 py-2 font-medium text-right">Edit</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100">
                      {offeringSnapshots.length === 0 ? (
                        <tr>
                          <td colSpan={9} className="px-5 py-6 text-center text-slate-500">
                            No saved attendance snapshots match the current filter.
                          </td>
                        </tr>
                      ) : (
                        offeringSnapshots.map((rec) => {
                          const pct = calculateAttendancePercentage(rec);
                          return (
                            <tr key={rec.recordId} className="hover:bg-slate-50/60">
                              <td className="px-4 py-2 font-mono text-[11px] text-slate-700 whitespace-nowrap">
                                {rec.asOfDate}
                              </td>
                              <td className="px-3 py-2 font-mono text-[11px] text-slate-900 whitespace-nowrap">
                                {rec.anonymousStudentId}
                              </td>
                              <td className="px-3 py-2 text-slate-600 capitalize whitespace-nowrap">
                                {rec.scope.replace(/_/g, " ")}
                              </td>
                              <td className="px-3 py-2 tabular-nums text-slate-700">{rec.classesConducted}</td>
                              <td className="px-3 py-2 tabular-nums text-slate-700">{rec.classesAttended}</td>
                              <td className="px-3 py-2 tabular-nums text-slate-700">{rec.classesApprovedLeave ?? 0}</td>
                              <td className="px-3 py-2 tabular-nums text-slate-700 whitespace-nowrap">
                                {rec.classesConducted === 0 ? "N/A (0 conducted)" : pct !== null ? `${pct}%` : "Unavailable"}
                              </td>
                              <td className="px-3 py-2 text-[11px] text-slate-600 whitespace-nowrap">
                                {rec.condonationStatus.replace(/_/g, " ")}
                              </td>
                              <td className="px-4 py-2 text-right whitespace-nowrap">
                                <button
                                  type="button"
                                  onClick={() => openEditSnapshotModal(rec)}
                                  className="text-blue-700 hover:underline font-medium text-[11px]"
                                >
                                  Edit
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
            </>
          )}
        </div>
      )}

      {/* ==================== ATTEMPT HISTORY & RETAKE MODAL ==================== */}
      {attemptModalStudentId && selectedComponent && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/40 p-4">
          <div className="w-full max-w-3xl max-h-[90vh] overflow-y-auto rounded-lg border border-slate-200 bg-white p-5 space-y-4">
            <div className="flex items-start justify-between border-b border-slate-100 pb-3">
              <div>
                <h2 className="text-sm font-semibold text-[#0F2747]">
                  Attempt History — <span className="font-mono">{attemptModalStudentId}</span>
                </h2>
                <p className="text-xs text-slate-500 mt-0.5">
                  {selectedOfferingCode} · {selectedComponent.componentCode} ({selectedComponent.label}, max {selectedComponent.maxScore})
                </p>
              </div>
              <button
                type="button"
                aria-label="Close attempt history"
                onClick={() => setAttemptModalStudentId(null)}
                className="text-slate-400 hover:text-slate-700"
              >
                <X className="h-4 w-4" />
              </button>
            </div>

            {/* Historical attempts table */}
            <div className="rounded-md border border-slate-200 overflow-x-auto">
              <table className="w-full text-left text-[11px]">
                <thead className="bg-slate-50 border-b border-slate-200 text-slate-600">
                  <tr>
                    <th className="px-3 py-2 font-medium">Seq</th>
                    <th className="px-3 py-2 font-medium">Type</th>
                    <th className="px-3 py-2 font-medium">Status</th>
                    <th className="px-3 py-2 font-medium">Score / Max</th>
                    <th className="px-3 py-2 font-medium">Submitted</th>
                    <th className="px-3 py-2 font-medium">Graded</th>
                    <th className="px-3 py-2 font-medium">Retake Date</th>
                    <th className="px-3 py-2 font-medium text-right">Edit</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {modalStudentAttempts.length === 0 ? (
                    <tr>
                      <td colSpan={8} className="px-4 py-4 text-center text-slate-500">
                        No attempts recorded yet for this component.
                      </td>
                    </tr>
                  ) : (
                    modalStudentAttempts.map((rec) => (
                      <tr key={rec.recordId}>
                        <td className="px-3 py-2 font-mono font-medium text-slate-800">#{rec.attemptSeq}</td>
                        <td className="px-3 py-2 text-slate-600">{rec.isRetake ? "Retake" : "Initial"}</td>
                        <td className="px-3 py-2 text-slate-700">{formatStatusLabel(rec.attemptStatus)}</td>
                        <td className="px-3 py-2 font-mono tabular-nums text-slate-800">
                          {rec.rawScore !== null ? rec.rawScore : "—"} / {rec.maxScoreAtEntry}
                        </td>
                        <td className="px-3 py-2 font-mono text-slate-600">{rec.submittedDate ?? "—"}</td>
                        <td className="px-3 py-2 font-mono text-slate-600">{rec.gradedDate ?? "—"}</td>
                        <td className="px-3 py-2 font-mono text-slate-600">{rec.retakeDate ?? "—"}</td>
                        <td className="px-3 py-2 text-right">
                          <button
                            type="button"
                            onClick={() => startEditAttempt(rec)}
                            className="text-blue-700 hover:underline font-medium"
                          >
                            Edit
                          </button>
                        </td>
                      </tr>
                    ))
                  )}
                </tbody>
              </table>
            </div>

            {/* Edit single attempt form */}
            {editingAttemptId && (
              <form
                onSubmit={handleSaveEditedAttempt}
                className="rounded-md border border-blue-200 bg-blue-50/40 p-4 space-y-3"
              >
                <div className="flex items-center justify-between">
                  <h3 className="text-xs font-semibold text-[#0F2747]">
                    Edit Existing Attempt ({editingAttemptId})
                  </h3>
                  <button
                    type="button"
                    onClick={() => setEditingAttemptId(null)}
                    className="text-xs text-slate-500 hover:text-slate-800"
                  >
                    Cancel edit
                  </button>
                </div>
                {editAttemptError && (
                  <div className="rounded border border-red-200 bg-red-50 px-3 py-1.5 text-xs text-red-800">
                    {editAttemptError}
                  </div>
                )}
                <div className="grid grid-cols-2 sm:grid-cols-3 gap-3 text-xs">
                  <label className="space-y-1">
                    <span className="font-medium text-slate-700">Status</span>
                    <select
                      value={editAttemptDraft.status}
                      onChange={(e) => {
                        const s = e.target.value as AttemptStatus;
                        setEditAttemptDraft((d) => ({
                          ...d,
                          status: s,
                          rawScore: s === "scored" ? d.rawScore : "",
                        }));
                      }}
                      className="w-full rounded border border-slate-200 bg-white px-2 py-1.5 text-xs"
                    >
                      {ATTEMPT_STATUS_OPTIONS.map((o) => (
                        <option key={o.value} value={o.value}>
                          {o.label}
                        </option>
                      ))}
                    </select>
                  </label>
                  <label className="space-y-1">
                    <span className="font-medium text-slate-700">Raw Score</span>
                    <input
                      type="text"
                      inputMode="decimal"
                      value={editAttemptDraft.rawScore}
                      onChange={(e) => setEditAttemptDraft((d) => ({ ...d, rawScore: e.target.value }))}
                      className="w-full rounded border border-slate-200 bg-white px-2 py-1.5 font-mono text-xs"
                    />
                  </label>
                  <label className="space-y-1">
                    <span className="font-medium text-slate-700">Max Score at Entry</span>
                    <input
                      type="text"
                      inputMode="decimal"
                      value={editAttemptMaxScore}
                      onChange={(e) => setEditAttemptMaxScore(e.target.value)}
                      className="w-full rounded border border-slate-200 bg-white px-2 py-1.5 font-mono text-xs"
                    />
                  </label>
                  <label className="space-y-1">
                    <span className="font-medium text-slate-700">Submitted Date</span>
                    <input
                      type="date"
                      value={editAttemptDraft.submittedDate}
                      onChange={(e) => setEditAttemptDraft((d) => ({ ...d, submittedDate: e.target.value }))}
                      className="w-full rounded border border-slate-200 bg-white px-2 py-1.5 text-xs"
                    />
                  </label>
                  <label className="space-y-1">
                    <span className="font-medium text-slate-700">Graded Date</span>
                    <input
                      type="date"
                      value={editAttemptDraft.gradedDate}
                      onChange={(e) => setEditAttemptDraft((d) => ({ ...d, gradedDate: e.target.value }))}
                      className="w-full rounded border border-slate-200 bg-white px-2 py-1.5 text-xs"
                    />
                  </label>
                  <label className="space-y-1">
                    <span className="font-medium text-slate-700">Retake Date</span>
                    <input
                      type="date"
                      value={editAttemptDraft.retakeDate}
                      onChange={(e) => setEditAttemptDraft((d) => ({ ...d, retakeDate: e.target.value }))}
                      className="w-full rounded border border-slate-200 bg-white px-2 py-1.5 text-xs"
                    />
                  </label>
                </div>
                <div className="flex justify-end">
                  <button
                    type="submit"
                    className="rounded-md bg-[#0F2747] px-3 py-1.5 text-xs font-medium text-white hover:bg-[#1E3A5F]"
                  >
                    Save Attempt Changes
                  </button>
                </div>
              </form>
            )}

            {/* Add new attempt / retake form */}
            <form
              onSubmit={(e) => handleAddRetake(e, nextRetakeSeq)}
              className="rounded-md border border-slate-200 bg-slate-50 p-4 space-y-3"
            >
              <div className="text-xs font-semibold text-[#0F2747] flex items-center gap-1.5">
                <Plus className="h-3.5 w-3.5" />
                {nextRetakeSeq === 1
                  ? "Record Initial Attempt (#1)"
                  : `Add Retake Attempt (#${nextRetakeSeq}) — Preserves Previous Attempts`}
              </div>
              {retakeError && (
                <div className="rounded border border-red-200 bg-red-50 px-3 py-1.5 text-xs text-red-800">
                  {retakeError}
                </div>
              )}
              <div className="grid grid-cols-2 sm:grid-cols-3 gap-3 text-xs">
                <label className="space-y-1">
                  <span className="font-medium text-slate-700">Status</span>
                  <select
                    value={retakeDraft.status}
                    onChange={(e) => {
                      const s = e.target.value as AttemptStatus;
                      setRetakeDraft((d) => ({
                        ...d,
                        status: s,
                        rawScore: s === "scored" ? d.rawScore : "",
                      }));
                    }}
                    className="w-full rounded border border-slate-200 bg-white px-2 py-1.5 text-xs"
                  >
                    {ATTEMPT_STATUS_OPTIONS.map((o) => (
                      <option key={o.value} value={o.value}>
                        {o.label}
                      </option>
                    ))}
                  </select>
                </label>
                <label className="space-y-1">
                  <span className="font-medium text-slate-700">
                    Raw Score (max {selectedComponent.maxScore})
                  </span>
                  <input
                    type="text"
                    inputMode="decimal"
                    value={retakeDraft.rawScore}
                    placeholder={retakeDraft.status === "scored" ? "0–" + selectedComponent.maxScore : "Blank"}
                    onChange={(e) => setRetakeDraft((d) => ({ ...d, rawScore: e.target.value }))}
                    className="w-full rounded border border-slate-200 bg-white px-2 py-1.5 font-mono text-xs"
                  />
                </label>
                {nextRetakeSeq > 1 && (
                  <label className="space-y-1">
                    <span className="font-medium text-slate-700">Retake Date *</span>
                    <input
                      type="date"
                      required
                      value={retakeDraft.retakeDate}
                      onChange={(e) => setRetakeDraft((d) => ({ ...d, retakeDate: e.target.value }))}
                      className="w-full rounded border border-slate-200 bg-white px-2 py-1.5 text-xs"
                    />
                  </label>
                )}
                <label className="space-y-1">
                  <span className="font-medium text-slate-700">Submitted Date</span>
                  <input
                    type="date"
                    value={retakeDraft.submittedDate}
                    onChange={(e) => setRetakeDraft((d) => ({ ...d, submittedDate: e.target.value }))}
                    className="w-full rounded border border-slate-200 bg-white px-2 py-1.5 text-xs"
                  />
                </label>
                <label className="space-y-1">
                  <span className="font-medium text-slate-700">Graded Date</span>
                  <input
                    type="date"
                    value={retakeDraft.gradedDate}
                    onChange={(e) => setRetakeDraft((d) => ({ ...d, gradedDate: e.target.value }))}
                    className="w-full rounded border border-slate-200 bg-white px-2 py-1.5 text-xs"
                  />
                </label>
              </div>
              <div className="flex justify-end gap-2">
                <button
                  type="button"
                  onClick={() => setAttemptModalStudentId(null)}
                  className="rounded-md border border-slate-200 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
                >
                  Close
                </button>
                <button
                  type="submit"
                  className="rounded-md bg-[#0F2747] px-3.5 py-1.5 text-xs font-medium text-white hover:bg-[#1E3A5F]"
                >
                  {nextRetakeSeq === 1 ? "Record Attempt #1" : `Add Retake #${nextRetakeSeq}`}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* ==================== EDIT ATTENDANCE SNAPSHOT MODAL ==================== */}
      {editingSnapshot && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/40 p-4">
          <form
            onSubmit={handleSaveEditedSnapshot}
            className="w-full max-w-md rounded-lg border border-slate-200 bg-white p-5 space-y-4"
          >
            <div className="flex items-start justify-between border-b border-slate-100 pb-3">
              <div>
                <h2 className="text-sm font-semibold text-[#0F2747]">
                  Edit Attendance Snapshot ({editingSnapshot.recordId})
                </h2>
                <p className="text-[11px] text-slate-500 mt-0.5 font-mono">
                  {editingSnapshot.anonymousStudentId} · {editingSnapshot.offeringCode} · {editingSnapshot.asOfDate}
                </p>
              </div>
              <button
                type="button"
                aria-label="Close snapshot editor"
                onClick={() => setEditingSnapshot(null)}
                className="text-slate-400 hover:text-slate-700"
              >
                <X className="h-4 w-4" />
              </button>
            </div>

            {editSnapshotError && (
              <div className="rounded border border-red-200 bg-red-50 px-3 py-2 text-xs text-red-800">
                {editSnapshotError}
              </div>
            )}

            <div className="grid grid-cols-3 gap-3 text-xs">
              <label className="space-y-1">
                <span className="font-medium text-slate-700">Conducted *</span>
                <input
                  type="text"
                  inputMode="numeric"
                  value={editSnapshotDraft.conducted}
                  onChange={(e) => setEditSnapshotDraft((d) => ({ ...d, conducted: e.target.value }))}
                  className="w-full rounded border border-slate-200 px-2.5 py-1.5 font-mono text-xs text-right"
                />
              </label>
              <label className="space-y-1">
                <span className="font-medium text-slate-700">Attended *</span>
                <input
                  type="text"
                  inputMode="numeric"
                  value={editSnapshotDraft.attended}
                  onChange={(e) => setEditSnapshotDraft((d) => ({ ...d, attended: e.target.value }))}
                  className="w-full rounded border border-slate-200 px-2.5 py-1.5 font-mono text-xs text-right"
                />
              </label>
              <label className="space-y-1">
                <span className="font-medium text-slate-700">Approved Leave</span>
                <input
                  type="text"
                  inputMode="numeric"
                  value={editSnapshotDraft.approvedLeave}
                  onChange={(e) => setEditSnapshotDraft((d) => ({ ...d, approvedLeave: e.target.value }))}
                  className="w-full rounded border border-slate-200 px-2.5 py-1.5 font-mono text-xs text-right"
                />
              </label>
            </div>

            <div className="flex justify-end gap-2 pt-2 border-t border-slate-100">
              <button
                type="button"
                onClick={() => setEditingSnapshot(null)}
                className="rounded-md border border-slate-200 px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
              >
                Cancel
              </button>
              <button
                type="submit"
                className="rounded-md bg-[#0F2747] px-3.5 py-1.5 text-xs font-medium text-white hover:bg-[#1E3A5F]"
              >
                Save Snapshot Changes
              </button>
            </div>
          </form>
        </div>
      )}
    </div>
  );
}

