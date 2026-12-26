import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { DEFAULT_DEMO_CONFIG, type DemoAcademicConfig } from "./demoConfig";
import {
  createInitialDemoDataset,
  type DemoAssessmentComponent,
  type DemoAssessmentRecord,
  type DemoAttendanceRecord,
  type DemoDataset,
  type DemoOffering,
  type DemoStudent,
  type DemoSubject,
} from "./demoData";
import {
  isValidIsoDate,
  validateAttemptDates,
  validateAttendanceInput,
  validateMarkInput,
} from "./demoCalculations";

const STORAGE_KEY = "engineering_demo_state_v1";

interface PersistedDemoState {
  config: DemoAcademicConfig;
  dataset: DemoDataset;
}

interface DemoContextValue {
  config: DemoAcademicConfig;
  dataset: DemoDataset;
  updateConfig: (next: DemoAcademicConfig) => void;
  addStudent: (student: DemoStudent) => { ok: boolean; error?: string };
  updateStudent: (anonymousStudentId: string, patch: Omit<DemoStudent, "anonymousStudentId">) => { ok: boolean; error?: string };
  addSubject: (subject: DemoSubject) => { ok: boolean; error?: string };
  updateSubject: (subjectCode: string, patch: Omit<DemoSubject, "subjectCode">) => { ok: boolean; error?: string };
  addOffering: (offering: DemoOffering) => { ok: boolean; error?: string };
  upsertComponent: (component: DemoAssessmentComponent) => { ok: boolean; error?: string };
  addAssessmentAttempt: (
    record: Omit<DemoAssessmentRecord, "recordId">
  ) => { ok: boolean; error?: string; recordId?: string };
  updateAssessmentAttempt: (
    recordId: string,
    patch: Pick<
      DemoAssessmentRecord,
      "rawScore" | "maxScoreAtEntry" | "attemptStatus" | "submittedDate" | "gradedDate" | "retakeDate"
    >
  ) => { ok: boolean; error?: string };
  addAttendanceSnapshot: (
    record: Omit<DemoAttendanceRecord, "recordId">
  ) => { ok: boolean; error?: string; recordId?: string };
  updateAttendanceSnapshot: (
    recordId: string,
    patch: Pick<DemoAttendanceRecord, "classesConducted" | "classesAttended" | "classesApprovedLeave">
  ) => { ok: boolean; error?: string };
  upsertAssessmentRecord: (record: DemoAssessmentRecord) => { ok: boolean; error?: string };
  upsertAttendanceRecord: (record: DemoAttendanceRecord) => { ok: boolean; error?: string };
  resetDemoData: () => void;
}

const DemoContext = createContext<DemoContextValue | null>(null);

function isValidPersistedState(value: unknown): value is PersistedDemoState {
  if (!value || typeof value !== "object") return false;
  const candidate = value as Partial<PersistedDemoState>;
  const cfg = candidate.config;
  const ds = candidate.dataset;
  if (!cfg || typeof cfg !== "object" || !cfg.alertThresholds || typeof cfg.alertThresholds !== "object") {
    return false;
  }
  if (!ds || typeof ds !== "object") return false;
  return (
    Array.isArray(ds.semesters) &&
    Array.isArray(ds.students) &&
    Array.isArray(ds.subjects) &&
    Array.isArray(ds.offerings) &&
    Array.isArray(ds.components) &&
    Array.isArray(ds.assessmentRecords) &&
    Array.isArray(ds.attendanceRecords) &&
    Array.isArray(ds.subjectOutcomes) &&
    Array.isArray(ds.semesterResults)
  );
}

function loadInitialState(): PersistedDemoState {
  try {
    const raw = window.localStorage.getItem(STORAGE_KEY);
    if (raw) {
      const parsed: unknown = JSON.parse(raw);
      if (isValidPersistedState(parsed)) {
        return parsed;
      }
      // Clear structurally invalid persisted payloads so subsequent loads start cleanly.
      window.localStorage.removeItem(STORAGE_KEY);
    }
  } catch {
    // Fallback cleanly to deterministic defaults if localStorage is unavailable or corrupted.
  }
  return {
    config: DEFAULT_DEMO_CONFIG,
    dataset: createInitialDemoDataset(),
  };
}

export function DemoProvider({ children }: { children: ReactNode }) {
  const [state, setState] = useState<PersistedDemoState>(() => loadInitialState());
  const stateRef = useRef<PersistedDemoState>(state);
  stateRef.current = state;

  useEffect(() => {
    try {
      window.localStorage.setItem(STORAGE_KEY, JSON.stringify(state));
    } catch {
      // Ignore storage quota errors in restricted browser environments.
    }
  }, [state]);

  const updateConfig = useCallback((next: DemoAcademicConfig) => {
    setState((prev) => ({ ...prev, config: next }));
  }, []);

  const addStudent = useCallback((student: DemoStudent) => {
    const trimmed = student.anonymousStudentId.trim();
    if (!/^[A-Za-z0-9_-]{4,64}$/.test(trimmed)) {
      return { ok: false, error: "Use a pseudonymous identifier (4-64 letters, digits, '_' or '-')." };
    }
    if (stateRef.current.dataset.students.some((s) => s.anonymousStudentId === trimmed)) {
      return { ok: false, error: `Student '${trimmed}' already exists.` };
    }
    setState((prev) => ({
      ...prev,
      dataset: {
        ...prev.dataset,
        students: [...prev.dataset.students, { ...student, anonymousStudentId: trimmed }],
      },
    }));
    return { ok: true };
  }, []);

  const updateStudent = useCallback(
    (anonymousStudentId: string, patch: Omit<DemoStudent, "anonymousStudentId">) => {
      if (!patch.departmentCode.trim() || !patch.programmeCode.trim() || !patch.cohortCode.trim()) {
        return { ok: false, error: "Department, programme, and cohort codes are required." };
      }
      if (!stateRef.current.dataset.students.some((s) => s.anonymousStudentId === anonymousStudentId)) {
        return { ok: false, error: `Student '${anonymousStudentId}' was not found.` };
      }
      setState((prev) => {
        const idx = prev.dataset.students.findIndex((s) => s.anonymousStudentId === anonymousStudentId);
        if (idx < 0) return prev;
        const nextStudents = [...prev.dataset.students];
        nextStudents[idx] = {
          ...nextStudents[idx],
          ...patch,
          departmentCode: patch.departmentCode.trim().toUpperCase(),
          programmeCode: patch.programmeCode.trim().toUpperCase(),
          cohortCode: patch.cohortCode.trim().toUpperCase(),
        };
        return { ...prev, dataset: { ...prev.dataset, students: nextStudents } };
      });
      return { ok: true };
    },
    []
  );

  const addSubject = useCallback((subject: DemoSubject) => {
    const code = subject.subjectCode.trim().toUpperCase();
    if (!/^[A-Z0-9_-]{2,32}$/.test(code)) {
      return { ok: false, error: "Subject code must be 2-32 uppercase letters, digits, '_' or '-'." };
    }
    if (!subject.subjectName.trim()) {
      return { ok: false, error: "Subject name is required." };
    }
    if (Number.isNaN(subject.credits) || subject.credits < 0) {
      return { ok: false, error: "Credits must be a non-negative number." };
    }
    if (stateRef.current.dataset.subjects.some((s) => s.subjectCode === code)) {
      return { ok: false, error: `Subject '${code}' already exists.` };
    }
    setState((prev) => ({
      ...prev,
      dataset: {
        ...prev.dataset,
        subjects: [...prev.dataset.subjects, { ...subject, subjectCode: code, subjectName: subject.subjectName.trim() }],
      },
    }));
    return { ok: true };
  }, []);

  const updateSubject = useCallback(
    (subjectCode: string, patch: Omit<DemoSubject, "subjectCode">) => {
      if (!patch.subjectName.trim()) {
        return { ok: false, error: "Subject name is required." };
      }
      if (Number.isNaN(patch.credits) || patch.credits < 0) {
        return { ok: false, error: "Credits must be a non-negative number." };
      }
      if (!stateRef.current.dataset.subjects.some((s) => s.subjectCode === subjectCode)) {
        return { ok: false, error: `Subject '${subjectCode}' was not found.` };
      }
      setState((prev) => {
        const idx = prev.dataset.subjects.findIndex((s) => s.subjectCode === subjectCode);
        if (idx < 0) return prev;
        const nextSubjects = [...prev.dataset.subjects];
        // Preserves all offerings, components, and assessment records intact.
        nextSubjects[idx] = {
          ...nextSubjects[idx],
          ...patch,
          subjectName: patch.subjectName.trim(),
          departmentCode: patch.departmentCode.trim().toUpperCase(),
        };
        return { ...prev, dataset: { ...prev.dataset, subjects: nextSubjects } };
      });
      return { ok: true };
    },
    []
  );

  const addOffering = useCallback((offering: DemoOffering) => {
    const code = offering.offeringCode.trim().toUpperCase();
    if (!/^[A-Z0-9_-]{2,32}$/.test(code)) {
      return { ok: false, error: "Offering code must be 2-32 uppercase letters, digits, '_' or '-'." };
    }
    const hasIntW = offering.internalWeightPct !== undefined;
    const hasExtW = offering.externalWeightPct !== undefined;
    if (hasIntW !== hasExtW) {
      return { ok: false, error: "Provide both internal and external weight overrides, or leave both blank." };
    }
    if (hasIntW && hasExtW) {
      if (offering.internalWeightPct! < 0 || offering.externalWeightPct! < 0) {
        return { ok: false, error: "Weights cannot be negative." };
      }
      if (Math.abs(offering.internalWeightPct! + offering.externalWeightPct! - 100) > 0.01) {
        return { ok: false, error: "Internal and external weight overrides must sum to 100%." };
      }
    }
    const current = stateRef.current.dataset;
    if (!current.subjects.some((s) => s.subjectCode === offering.subjectCode)) {
      return { ok: false, error: `Subject '${offering.subjectCode}' does not exist.` };
    }
    if (!current.semesters.some((sem) => sem.semesterId === offering.semesterId)) {
      return { ok: false, error: `Semester '${offering.semesterId}' does not exist.` };
    }
    if (current.offerings.some((o) => o.offeringCode === code)) {
      return { ok: false, error: `Offering '${code}' already exists.` };
    }
    setState((prev) => ({
      ...prev,
      dataset: {
        ...prev.dataset,
        offerings: [
          ...prev.dataset.offerings,
          { ...offering, offeringCode: code, sectionCode: offering.sectionCode.trim().toUpperCase() || "A" },
        ],
      },
    }));
    return { ok: true };
  }, []);

  const upsertComponent = useCallback((component: DemoAssessmentComponent) => {
    const code = component.componentCode.trim().toUpperCase();
    if (!/^[A-Z0-9_-]{1,32}$/.test(code)) {
      return { ok: false, error: "Component code must be 1-32 uppercase letters, digits, '_' or '-'." };
    }
    if (!component.label.trim()) {
      return { ok: false, error: "Component label is required." };
    }
    if (Number.isNaN(component.maxScore) || component.maxScore <= 0) {
      return { ok: false, error: "Maximum marks must be greater than 0." };
    }
    if (Number.isNaN(component.weightWithinInternalPct) || component.weightWithinInternalPct < 0 || component.weightWithinInternalPct > 100) {
      return { ok: false, error: "Weight within internal marks must be between 0% and 100%." };
    }
    if (component.isExternalFinal && component.weightWithinInternalPct !== 0) {
      return { ok: false, error: "External final component must have 0% weight within internal marks." };
    }
    if (!stateRef.current.dataset.offerings.some((o) => o.offeringCode === component.offeringCode)) {
      return { ok: false, error: `Offering '${component.offeringCode}' does not exist.` };
    }
    const normalized = { ...component, componentCode: code, label: component.label.trim() };
    setState((prev) => {
      const idx = prev.dataset.components.findIndex(
        (c) => c.offeringCode === normalized.offeringCode && c.componentCode === normalized.componentCode
      );
      const nextComps = [...prev.dataset.components];
      if (idx >= 0) {
        nextComps[idx] = normalized;
      } else {
        nextComps.push(normalized);
      }
      // Existing assessmentRecords are preserved untouched.
      return { ...prev, dataset: { ...prev.dataset, components: nextComps } };
    });
    return { ok: true };
  }, []);

  const nextRecordId = useCallback((prefix: string, existingIds: string[]): string => {
    let maxNum = 0;
    const re = new RegExp(`^${prefix}_(\\d+)$`);
    for (const id of existingIds) {
      const m = re.exec(id);
      if (m) {
        const n = Number(m[1]);
        if (n > maxNum) maxNum = n;
      }
    }
    return `${prefix}_${String(maxNum + 1).padStart(2, "0")}`;
  }, []);

  const addAssessmentAttempt = useCallback(
    (record: Omit<DemoAssessmentRecord, "recordId">) => {
      const current = stateRef.current.dataset;
      if (!current.students.some((s) => s.anonymousStudentId === record.anonymousStudentId)) {
        return { ok: false, error: `Student '${record.anonymousStudentId}' was not found.` };
      }
      if (!current.offerings.some((o) => o.offeringCode === record.offeringCode)) {
        return { ok: false, error: `Offering '${record.offeringCode}' was not found.` };
      }
      const comp = current.components.find(
        (c) => c.offeringCode === record.offeringCode && c.componentCode === record.componentCode
      );
      if (!comp) {
        return { ok: false, error: `Component '${record.componentCode}' does not belong to offering '${record.offeringCode}'.` };
      }
      if (!Number.isInteger(record.attemptSeq) || record.attemptSeq < 1) {
        return { ok: false, error: "Attempt sequence must be a whole number >= 1." };
      }
      if (record.attemptSeq === 1 && (!record.isInitialAttempt || record.isRetake)) {
        return { ok: false, error: "Attempt sequence 1 must be marked as the initial attempt (not a retake)." };
      }
      if (record.attemptSeq > 1 && (record.isInitialAttempt || !record.isRetake)) {
        return { ok: false, error: "Retake attempts (sequence > 1) must be marked as retake, not initial." };
      }
      const markErr = validateMarkInput(record.rawScore, record.maxScoreAtEntry, record.attemptStatus);
      if (markErr) return { ok: false, error: markErr };
      const dateErr = validateAttemptDates({
        attemptSeq: record.attemptSeq,
        isRetake: record.isRetake,
        attemptStatus: record.attemptStatus,
        submittedDate: record.submittedDate ?? null,
        gradedDate: record.gradedDate,
        retakeDate: record.retakeDate,
      });
      if (dateErr) return { ok: false, error: dateErr };

      const siblingAttempts = current.assessmentRecords.filter(
        (r) =>
          r.anonymousStudentId === record.anonymousStudentId &&
          r.offeringCode === record.offeringCode &&
          r.componentCode === record.componentCode
      );
      if (siblingAttempts.some((r) => r.attemptSeq === record.attemptSeq)) {
        return {
          ok: false,
          error: `Attempt #${record.attemptSeq} already exists for ${record.anonymousStudentId} (${record.componentCode}). Edit the existing attempt or add the next retake sequence.`,
        };
      }
      if (record.attemptSeq > 1) {
        const maxExisting = siblingAttempts.reduce((m, r) => Math.max(m, r.attemptSeq), 0);
        if (maxExisting === 0) {
          return { ok: false, error: "Record initial Attempt #1 before adding a retake attempt." };
        }
        if (record.attemptSeq !== maxExisting + 1) {
          return { ok: false, error: `Next valid retake sequence is #${maxExisting + 1}.` };
        }
      }

      const recordId = nextRecordId(
        "AR",
        current.assessmentRecords.map((r) => r.recordId)
      );
      const newRec: DemoAssessmentRecord = {
        ...record,
        recordId,
        submittedDate: record.submittedDate ?? null,
        gradedDate: record.gradedDate ?? null,
        retakeDate: record.retakeDate ?? null,
      };
      const next: PersistedDemoState = {
        ...stateRef.current,
        dataset: {
          ...stateRef.current.dataset,
          assessmentRecords: [...stateRef.current.dataset.assessmentRecords, newRec],
        },
      };
      stateRef.current = next;
      setState(next);
      return { ok: true, recordId };
    },
    [nextRecordId]
  );

  const updateAssessmentAttempt = useCallback(
    (
      recordId: string,
      patch: Pick<
        DemoAssessmentRecord,
        "rawScore" | "maxScoreAtEntry" | "attemptStatus" | "submittedDate" | "gradedDate" | "retakeDate"
      >
    ) => {
      const existing = stateRef.current.dataset.assessmentRecords.find((r) => r.recordId === recordId);
      if (!existing) {
        return { ok: false, error: `Assessment record '${recordId}' was not found.` };
      }
      const markErr = validateMarkInput(patch.rawScore, patch.maxScoreAtEntry, patch.attemptStatus);
      if (markErr) return { ok: false, error: markErr };
      const dateErr = validateAttemptDates({
        attemptSeq: existing.attemptSeq,
        isRetake: existing.isRetake,
        attemptStatus: patch.attemptStatus,
        submittedDate: patch.submittedDate ?? null,
        gradedDate: patch.gradedDate,
        retakeDate: patch.retakeDate,
      });
      if (dateErr) return { ok: false, error: dateErr };

      const idx = stateRef.current.dataset.assessmentRecords.findIndex((r) => r.recordId === recordId);
      if (idx < 0) {
        return { ok: false, error: `Assessment record '${recordId}' was not found.` };
      }
      const nextRecords = [...stateRef.current.dataset.assessmentRecords];
      // Preserves immutable student, offering, component, and attempt sequence identity.
      nextRecords[idx] = {
        ...nextRecords[idx],
        rawScore: patch.rawScore,
        maxScoreAtEntry: patch.maxScoreAtEntry,
        attemptStatus: patch.attemptStatus,
        submittedDate: patch.submittedDate ?? null,
        gradedDate: patch.gradedDate ?? null,
        retakeDate: patch.retakeDate ?? null,
      };
      const next: PersistedDemoState = {
        ...stateRef.current,
        dataset: { ...stateRef.current.dataset, assessmentRecords: nextRecords },
      };
      stateRef.current = next;
      setState(next);
      return { ok: true };
    },
    []
  );

  const addAttendanceSnapshot = useCallback(
    (record: Omit<DemoAttendanceRecord, "recordId">) => {
      const current = stateRef.current.dataset;
      if (!current.students.some((s) => s.anonymousStudentId === record.anonymousStudentId)) {
        return { ok: false, error: `Student '${record.anonymousStudentId}' was not found.` };
      }
      if (!current.offerings.some((o) => o.offeringCode === record.offeringCode)) {
        return { ok: false, error: `Offering '${record.offeringCode}' was not found.` };
      }
      if (!isValidIsoDate(record.asOfDate)) {
        return { ok: false, error: "Attendance date must be a valid YYYY-MM-DD date." };
      }
      if (record.classesConducted === null || record.classesAttended === null) {
        return { ok: false, error: "Enter both classes conducted and classes attended (0 is allowed)." };
      }
      const err = validateAttendanceInput(
        record.classesConducted,
        record.classesAttended,
        record.classesApprovedLeave
      );
      if (err) return { ok: false, error: err };

      const duplicate = current.attendanceRecords.some(
        (r) =>
          r.anonymousStudentId === record.anonymousStudentId &&
          r.offeringCode === record.offeringCode &&
          r.scope === record.scope &&
          r.asOfDate === record.asOfDate &&
          r.condonationStatus === record.condonationStatus
      );
      if (duplicate) {
        return {
          ok: false,
          error: `An attendance snapshot already exists for ${record.anonymousStudentId} on ${record.asOfDate} (${record.scope}). Choose a new date or explicitly edit the existing snapshot.`,
        };
      }

      const recordId = nextRecordId(
        "ATT",
        current.attendanceRecords.map((r) => r.recordId)
      );
      const newRec: DemoAttendanceRecord = { ...record, recordId };
      const next: PersistedDemoState = {
        ...stateRef.current,
        dataset: {
          ...stateRef.current.dataset,
          attendanceRecords: [...stateRef.current.dataset.attendanceRecords, newRec],
        },
      };
      stateRef.current = next;
      setState(next);
      return { ok: true, recordId };
    },
    [nextRecordId]
  );

  const updateAttendanceSnapshot = useCallback(
    (
      recordId: string,
      patch: Pick<DemoAttendanceRecord, "classesConducted" | "classesAttended" | "classesApprovedLeave">
    ) => {
      const existing = stateRef.current.dataset.attendanceRecords.find((r) => r.recordId === recordId);
      if (!existing) {
        return { ok: false, error: `Attendance snapshot '${recordId}' was not found.` };
      }
      if (patch.classesConducted === null || patch.classesAttended === null) {
        return { ok: false, error: "Enter both classes conducted and classes attended (0 is allowed)." };
      }
      const err = validateAttendanceInput(
        patch.classesConducted,
        patch.classesAttended,
        patch.classesApprovedLeave
      );
      if (err) return { ok: false, error: err };

      const idx = stateRef.current.dataset.attendanceRecords.findIndex((r) => r.recordId === recordId);
      if (idx < 0) {
        return { ok: false, error: `Attendance snapshot '${recordId}' was not found.` };
      }
      const nextRecords = [...stateRef.current.dataset.attendanceRecords];
      // Preserves immutable student, offering, scope, asOfDate, and condonationStatus.
      nextRecords[idx] = {
        ...nextRecords[idx],
        classesConducted: patch.classesConducted,
        classesAttended: patch.classesAttended,
        classesApprovedLeave: patch.classesApprovedLeave,
      };
      const next: PersistedDemoState = {
        ...stateRef.current,
        dataset: { ...stateRef.current.dataset, attendanceRecords: nextRecords },
      };
      stateRef.current = next;
      setState(next);
      return { ok: true };
    },
    []
  );

  const upsertAssessmentRecord = useCallback(
    (record: DemoAssessmentRecord) => {
      const existing = stateRef.current.dataset.assessmentRecords.find(
        (r) =>
          r.anonymousStudentId === record.anonymousStudentId &&
          r.offeringCode === record.offeringCode &&
          r.componentCode === record.componentCode &&
          r.attemptSeq === record.attemptSeq
      );
      if (existing) {
        return updateAssessmentAttempt(existing.recordId, {
          rawScore: record.rawScore,
          maxScoreAtEntry: record.maxScoreAtEntry,
          attemptStatus: record.attemptStatus,
          submittedDate: record.submittedDate ?? null,
          gradedDate: record.gradedDate,
          retakeDate: record.retakeDate,
        });
      }
      return addAssessmentAttempt(record);
    },
    [addAssessmentAttempt, updateAssessmentAttempt]
  );

  const upsertAttendanceRecord = useCallback(
    (record: DemoAttendanceRecord) => {
      const existing = stateRef.current.dataset.attendanceRecords.find(
        (r) =>
          r.anonymousStudentId === record.anonymousStudentId &&
          r.offeringCode === record.offeringCode &&
          r.scope === record.scope &&
          r.asOfDate === record.asOfDate &&
          r.condonationStatus === record.condonationStatus
      );
      if (existing) {
        return updateAttendanceSnapshot(existing.recordId, {
          classesConducted: record.classesConducted,
          classesAttended: record.classesAttended,
          classesApprovedLeave: record.classesApprovedLeave,
        });
      }
      return addAttendanceSnapshot(record);
    },
    [addAttendanceSnapshot, updateAttendanceSnapshot]
  );

  const resetDemoData = useCallback(() => {
    const fresh: PersistedDemoState = {
      config: DEFAULT_DEMO_CONFIG,
      dataset: createInitialDemoDataset(),
    };
    try {
      window.localStorage.removeItem(STORAGE_KEY);
    } catch {
      // Ignore storage access errors.
    }
    stateRef.current = fresh;
    setState(fresh);
  }, []);

  const value = useMemo<DemoContextValue>(
    () => ({
      config: state.config,
      dataset: state.dataset,
      updateConfig,
      addStudent,
      updateStudent,
      addSubject,
      updateSubject,
      addOffering,
      upsertComponent,
      addAssessmentAttempt,
      updateAssessmentAttempt,
      addAttendanceSnapshot,
      updateAttendanceSnapshot,
      upsertAssessmentRecord,
      upsertAttendanceRecord,
      resetDemoData,
    }),
    [
      state,
      updateConfig,
      addStudent,
      updateStudent,
      addSubject,
      updateSubject,
      addOffering,
      upsertComponent,
      addAssessmentAttempt,
      updateAssessmentAttempt,
      addAttendanceSnapshot,
      updateAttendanceSnapshot,
      upsertAssessmentRecord,
      upsertAttendanceRecord,
      resetDemoData,
    ]
  );

  return <DemoContext.Provider value={value}>{children}</DemoContext.Provider>;
}

export function useDemo(): DemoContextValue {
  const ctx = useContext(DemoContext);
  if (!ctx) {
    throw new Error("useDemo must be used within a DemoProvider.");
  }
  return ctx;
}

