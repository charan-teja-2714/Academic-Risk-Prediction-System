/**
 * Internally consistent, strictly pseudonymous demonstration dataset for FD-1..FD-9.
 *
 * - Uses ANON_DEMO_xxxx tokens ONLY (zero real names, emails, phones, or PII).
 * - Preserves `null` (missing/pending/absent) vs explicit `0` (earned zero).
 * - Includes multi-attempt assessment history (attempt_seq 1 & 2) without overwriting Attempt 1.
 * - Contains ZERO model predictions, probabilities, accuracy metrics, or SHAP values.
 */

export type AttemptStatus =
  | "scored"
  | "absent"
  | "exempt"
  | "pending_grading"
  | "not_yet_conducted"
  | "missing_unrecorded";

export type ComponentCategory =
  | "internal_exam"
  | "assignment"
  | "quiz"
  | "lab"
  | "external_exam";

export type SubjectType = "theory" | "laboratory" | "hybrid";

export interface DemoSemester {
  semesterId: string;
  label: string;
  academicYear: string;
  termIndex: number;
  startDate: string;
  endDate: string;
}

export type EnrollmentStatus = "active" | "withdrawn" | "detained" | "completed";

export interface DemoStudent {
  anonymousStudentId: string;
  departmentCode: string;
  programmeCode: string;
  cohortCode: string;
  currentSemesterId: string;
  entryType: "regular" | "lateral";
  enrollmentStatus?: EnrollmentStatus;
}

export interface DemoSubject {
  subjectCode: string;
  subjectName: string;
  departmentCode: string;
  subjectType: SubjectType;
  credits: number;
  isCreditBearing: boolean;
}

export interface DemoOffering {
  offeringCode: string;
  subjectCode: string;
  semesterId: string;
  sectionCode: string;
  internalWeightPct?: number;
  externalWeightPct?: number;
}

export interface DemoAssessmentComponent {
  offeringCode: string;
  componentCode: string;
  label: string;
  category: ComponentCategory;
  maxScore: number;
  weightWithinInternalPct: number;
  isExternalFinal: boolean;
  scheduledDate: string;
}

export interface DemoAssessmentRecord {
  recordId: string;
  anonymousStudentId: string;
  offeringCode: string;
  componentCode: string;
  attemptSeq: number;
  isInitialAttempt: boolean;
  isRetake: boolean;
  retakeDate: string | null;
  rawScore: number | null;
  maxScoreAtEntry: number;
  attemptStatus: AttemptStatus;
  submittedDate?: string | null;
  gradedDate: string | null;
}

export interface DemoAttendanceRecord {
  recordId: string;
  anonymousStudentId: string;
  offeringCode: string;
  scope: "classroom_theory" | "laboratory" | "combined";
  asOfDate: string;
  classesConducted: number | null;
  classesAttended: number | null;
  classesApprovedLeave: number | null;
  condonationStatus: "raw_pre_condonation" | "condoned_adjusted" | "unknown";
}

export interface DemoSubjectOutcome {
  anonymousStudentId: string;
  offeringCode: string;
  outcomeType: "initial_regular" | "revaluation" | "supplementary";
  outcomeAttemptSeq: number;
  resultStatus: "pass" | "fail" | "absent" | "incomplete";
  externalScore: number | null;
  externalMax: number | null;
  outcomeRecordedDate: string;
}

export interface DemoSemesterResult {
  anonymousStudentId: string;
  semesterId: string;
  revisionSeq: number;
  eventType: "initial_declaration" | "revaluation" | "post_supplementary";
  sgpa: number | null;
  creditsRegistered: number;
  creditsEarned: number;
  activeBacklogsAfterTerm: number;
  outcomeRecordedDate: string;
}

export interface DemoDataset {
  semesters: DemoSemester[];
  students: DemoStudent[];
  subjects: DemoSubject[];
  offerings: DemoOffering[];
  components: DemoAssessmentComponent[];
  assessmentRecords: DemoAssessmentRecord[];
  attendanceRecords: DemoAttendanceRecord[];
  subjectOutcomes: DemoSubjectOutcome[];
  semesterResults: DemoSemesterResult[];
}

export function createInitialDemoDataset(): DemoDataset {
  return {
    semesters: [
      {
        semesterId: "SEM_1",
        label: "Semester 1 (Prior Term)",
        academicYear: "2025-26",
        termIndex: 1,
        startDate: "2025-07-15",
        endDate: "2025-12-10",
      },
      {
        semesterId: "SEM_2",
        label: "Semester 2 (Current Term)",
        academicYear: "2025-26",
        termIndex: 2,
        startDate: "2026-01-05",
        endDate: "2026-05-20",
      },
    ],
    students: [
      { anonymousStudentId: "ANON_DEMO_0001", departmentCode: "DEPT_A", programmeCode: "BTECH_ENG", cohortCode: "COH_2025", currentSemesterId: "SEM_2", entryType: "regular" },
      { anonymousStudentId: "ANON_DEMO_0002", departmentCode: "DEPT_A", programmeCode: "BTECH_ENG", cohortCode: "COH_2025", currentSemesterId: "SEM_2", entryType: "regular" },
      { anonymousStudentId: "ANON_DEMO_0003", departmentCode: "DEPT_A", programmeCode: "BTECH_ENG", cohortCode: "COH_2025", currentSemesterId: "SEM_2", entryType: "regular" },
      { anonymousStudentId: "ANON_DEMO_0004", departmentCode: "DEPT_A", programmeCode: "BTECH_ENG", cohortCode: "COH_2025", currentSemesterId: "SEM_2", entryType: "lateral" },
      { anonymousStudentId: "ANON_DEMO_0005", departmentCode: "DEPT_B", programmeCode: "BTECH_ENG", cohortCode: "COH_2025", currentSemesterId: "SEM_2", entryType: "regular" },
      { anonymousStudentId: "ANON_DEMO_0006", departmentCode: "DEPT_B", programmeCode: "BTECH_ENG", cohortCode: "COH_2025", currentSemesterId: "SEM_2", entryType: "regular" },
    ],
    subjects: [
      { subjectCode: "CS_101", subjectName: "Data Structures", departmentCode: "DEPT_A", subjectType: "theory", credits: 4, isCreditBearing: true },
      { subjectCode: "CS_102", subjectName: "Database Systems", departmentCode: "DEPT_A", subjectType: "hybrid", credits: 4, isCreditBearing: true },
      { subjectCode: "CS_103", subjectName: "Computer Networks", departmentCode: "DEPT_B", subjectType: "theory", credits: 3, isCreditBearing: true },
      { subjectCode: "CS_104", subjectName: "Programming Laboratory", departmentCode: "DEPT_B", subjectType: "laboratory", credits: 2, isCreditBearing: true },
    ],
    offerings: [
      { offeringCode: "OFF_S1_DS", subjectCode: "CS_101", semesterId: "SEM_1", sectionCode: "A" },
      { offeringCode: "OFF_S1_DB", subjectCode: "CS_102", semesterId: "SEM_1", sectionCode: "A" },
      { offeringCode: "OFF_S2_CN", subjectCode: "CS_103", semesterId: "SEM_2", sectionCode: "A" },
      { offeringCode: "OFF_S2_LAB", subjectCode: "CS_104", semesterId: "SEM_2", sectionCode: "A" },
    ],
    components: [
      // Semester 1 offerings
      { offeringCode: "OFF_S1_DS", componentCode: "IA1", label: "Internal Assessment 1", category: "internal_exam", maxScore: 20, weightWithinInternalPct: 50, isExternalFinal: false, scheduledDate: "2025-08-25" },
      { offeringCode: "OFF_S1_DS", componentCode: "IA2", label: "Internal Assessment 2", category: "internal_exam", maxScore: 20, weightWithinInternalPct: 50, isExternalFinal: false, scheduledDate: "2025-10-20" },
      { offeringCode: "OFF_S1_DB", componentCode: "IA1", label: "Internal Assessment 1", category: "internal_exam", maxScore: 20, weightWithinInternalPct: 50, isExternalFinal: false, scheduledDate: "2025-08-28" },
      { offeringCode: "OFF_S1_DB", componentCode: "ASN1", label: "SQL Design Assignment", category: "assignment", maxScore: 20, weightWithinInternalPct: 50, isExternalFinal: false, scheduledDate: "2025-10-15" },
      // Semester 2 current offerings
      { offeringCode: "OFF_S2_CN", componentCode: "IA1", label: "Internal Assessment 1", category: "internal_exam", maxScore: 25, weightWithinInternalPct: 50, isExternalFinal: false, scheduledDate: "2026-02-18" },
      { offeringCode: "OFF_S2_CN", componentCode: "QZ1", label: "Protocol Quiz", category: "quiz", maxScore: 15, weightWithinInternalPct: 25, isExternalFinal: false, scheduledDate: "2026-03-05" },
      { offeringCode: "OFF_S2_CN", componentCode: "ASN1", label: "Subnetting Assignment", category: "assignment", maxScore: 10, weightWithinInternalPct: 25, isExternalFinal: false, scheduledDate: "2026-03-18" },
      { offeringCode: "OFF_S2_LAB", componentCode: "LAB1", label: "Lab Practical Evaluation", category: "lab", maxScore: 40, weightWithinInternalPct: 100, isExternalFinal: false, scheduledDate: "2026-03-12" },
    ],
    assessmentRecords: [
      // Semester 1 marks (complete prior term)
      { recordId: "AR_01", anonymousStudentId: "ANON_DEMO_0001", offeringCode: "OFF_S1_DS", componentCode: "IA1", attemptSeq: 1, isInitialAttempt: true, isRetake: false, retakeDate: null, rawScore: 17, maxScoreAtEntry: 20, attemptStatus: "scored", gradedDate: "2025-08-30" },
      { recordId: "AR_02", anonymousStudentId: "ANON_DEMO_0001", offeringCode: "OFF_S1_DS", componentCode: "IA2", attemptSeq: 1, isInitialAttempt: true, isRetake: false, retakeDate: null, rawScore: 18, maxScoreAtEntry: 20, attemptStatus: "scored", gradedDate: "2025-10-25" },
      { recordId: "AR_03", anonymousStudentId: "ANON_DEMO_0002", offeringCode: "OFF_S1_DS", componentCode: "IA1", attemptSeq: 1, isInitialAttempt: true, isRetake: false, retakeDate: null, rawScore: 9, maxScoreAtEntry: 20, attemptStatus: "scored", gradedDate: "2025-08-30" },
      { recordId: "AR_04", anonymousStudentId: "ANON_DEMO_0002", offeringCode: "OFF_S1_DS", componentCode: "IA2", attemptSeq: 1, isInitialAttempt: true, isRetake: false, retakeDate: null, rawScore: 8, maxScoreAtEntry: 20, attemptStatus: "scored", gradedDate: "2025-10-25" },
      { recordId: "AR_05", anonymousStudentId: "ANON_DEMO_0003", offeringCode: "OFF_S1_DB", componentCode: "IA1", attemptSeq: 1, isInitialAttempt: true, isRetake: false, retakeDate: null, rawScore: 14, maxScoreAtEntry: 20, attemptStatus: "scored", gradedDate: "2025-09-01" },
      { recordId: "AR_06", anonymousStudentId: "ANON_DEMO_0003", offeringCode: "OFF_S1_DB", componentCode: "ASN1", attemptSeq: 1, isInitialAttempt: true, isRetake: false, retakeDate: null, rawScore: 15, maxScoreAtEntry: 20, attemptStatus: "scored", gradedDate: "2025-10-18" },
      // Semester 2 marks (illustrates scored, explicit 0, null missing, absent, and retake attempt_seq=2)
      { recordId: "AR_07", anonymousStudentId: "ANON_DEMO_0001", offeringCode: "OFF_S2_CN", componentCode: "IA1", attemptSeq: 1, isInitialAttempt: true, isRetake: false, retakeDate: null, rawScore: 22, maxScoreAtEntry: 25, attemptStatus: "scored", gradedDate: "2026-02-22" },
      { recordId: "AR_08", anonymousStudentId: "ANON_DEMO_0001", offeringCode: "OFF_S2_CN", componentCode: "QZ1", attemptSeq: 1, isInitialAttempt: true, isRetake: false, retakeDate: null, rawScore: 13, maxScoreAtEntry: 15, attemptStatus: "scored", gradedDate: "2026-03-08" },
      { recordId: "AR_09", anonymousStudentId: "ANON_DEMO_0001", offeringCode: "OFF_S2_LAB", componentCode: "LAB1", attemptSeq: 1, isInitialAttempt: true, isRetake: false, retakeDate: null, rawScore: 36, maxScoreAtEntry: 40, attemptStatus: "scored", gradedDate: "2026-03-15" },
      // Student 2: low marks + explicit 0 on quiz (distinct from null!)
      { recordId: "AR_10", anonymousStudentId: "ANON_DEMO_0002", offeringCode: "OFF_S2_CN", componentCode: "IA1", attemptSeq: 1, isInitialAttempt: true, isRetake: false, retakeDate: null, rawScore: 8, maxScoreAtEntry: 25, attemptStatus: "scored", gradedDate: "2026-02-22" },
      { recordId: "AR_11", anonymousStudentId: "ANON_DEMO_0002", offeringCode: "OFF_S2_CN", componentCode: "QZ1", attemptSeq: 1, isInitialAttempt: true, isRetake: false, retakeDate: null, rawScore: 0, maxScoreAtEntry: 15, attemptStatus: "scored", gradedDate: "2026-03-08" },
      { recordId: "AR_12", anonymousStudentId: "ANON_DEMO_0002", offeringCode: "OFF_S2_LAB", componentCode: "LAB1", attemptSeq: 1, isInitialAttempt: true, isRetake: false, retakeDate: null, rawScore: 14, maxScoreAtEntry: 40, attemptStatus: "scored", gradedDate: "2026-03-15" },
      // Student 3: Attempt 1 absent (null), Attempt 2 makeup retake preserved!
      { recordId: "AR_13", anonymousStudentId: "ANON_DEMO_0003", offeringCode: "OFF_S2_CN", componentCode: "IA1", attemptSeq: 1, isInitialAttempt: true, isRetake: false, retakeDate: null, rawScore: null, maxScoreAtEntry: 25, attemptStatus: "absent", gradedDate: "2026-02-22" },
      { recordId: "AR_14", anonymousStudentId: "ANON_DEMO_0003", offeringCode: "OFF_S2_CN", componentCode: "IA1", attemptSeq: 2, isInitialAttempt: false, isRetake: true, retakeDate: "2026-03-04", rawScore: 16, maxScoreAtEntry: 25, attemptStatus: "scored", gradedDate: "2026-03-06" },
      { recordId: "AR_15", anonymousStudentId: "ANON_DEMO_0003", offeringCode: "OFF_S2_LAB", componentCode: "LAB1", attemptSeq: 1, isInitialAttempt: true, isRetake: false, retakeDate: null, rawScore: 28, maxScoreAtEntry: 40, attemptStatus: "scored", gradedDate: "2026-03-15" },
      // Student 4: pending grading (rawScore strictly null!)
      { recordId: "AR_16", anonymousStudentId: "ANON_DEMO_0004", offeringCode: "OFF_S2_CN", componentCode: "IA1", attemptSeq: 1, isInitialAttempt: true, isRetake: false, retakeDate: null, rawScore: null, maxScoreAtEntry: 25, attemptStatus: "pending_grading", gradedDate: null },
      { recordId: "AR_17", anonymousStudentId: "ANON_DEMO_0004", offeringCode: "OFF_S2_LAB", componentCode: "LAB1", attemptSeq: 1, isInitialAttempt: true, isRetake: false, retakeDate: null, rawScore: 30, maxScoreAtEntry: 40, attemptStatus: "scored", gradedDate: "2026-03-15" },
      // Student 5: solid watch borderline
      { recordId: "AR_18", anonymousStudentId: "ANON_DEMO_0005", offeringCode: "OFF_S2_CN", componentCode: "IA1", attemptSeq: 1, isInitialAttempt: true, isRetake: false, retakeDate: null, rawScore: 13, maxScoreAtEntry: 25, attemptStatus: "scored", gradedDate: "2026-02-22" },
      { recordId: "AR_19", anonymousStudentId: "ANON_DEMO_0005", offeringCode: "OFF_S2_LAB", componentCode: "LAB1", attemptSeq: 1, isInitialAttempt: true, isRetake: false, retakeDate: null, rawScore: 25, maxScoreAtEntry: 40, attemptStatus: "scored", gradedDate: "2026-03-15" },
      // Student 6: strong performer
      { recordId: "AR_20", anonymousStudentId: "ANON_DEMO_0006", offeringCode: "OFF_S2_CN", componentCode: "IA1", attemptSeq: 1, isInitialAttempt: true, isRetake: false, retakeDate: null, rawScore: 21, maxScoreAtEntry: 25, attemptStatus: "scored", gradedDate: "2026-02-22" },
      { recordId: "AR_21", anonymousStudentId: "ANON_DEMO_0006", offeringCode: "OFF_S2_LAB", componentCode: "LAB1", attemptSeq: 1, isInitialAttempt: true, isRetake: false, retakeDate: null, rawScore: 35, maxScoreAtEntry: 40, attemptStatus: "scored", gradedDate: "2026-03-15" },
    ],
    attendanceRecords: [
      { recordId: "ATT_01", anonymousStudentId: "ANON_DEMO_0001", offeringCode: "OFF_S2_CN", scope: "classroom_theory", asOfDate: "2026-03-20", classesConducted: 30, classesAttended: 28, classesApprovedLeave: 0, condonationStatus: "raw_pre_condonation" },
      { recordId: "ATT_02", anonymousStudentId: "ANON_DEMO_0001", offeringCode: "OFF_S2_LAB", scope: "laboratory", asOfDate: "2026-03-20", classesConducted: 12, classesAttended: 12, classesApprovedLeave: 0, condonationStatus: "raw_pre_condonation" },
      { recordId: "ATT_03", anonymousStudentId: "ANON_DEMO_0002", offeringCode: "OFF_S2_CN", scope: "classroom_theory", asOfDate: "2026-03-20", classesConducted: 30, classesAttended: 18, classesApprovedLeave: 0, condonationStatus: "raw_pre_condonation" },
      { recordId: "ATT_04", anonymousStudentId: "ANON_DEMO_0002", offeringCode: "OFF_S2_LAB", scope: "laboratory", asOfDate: "2026-03-20", classesConducted: 12, classesAttended: 8, classesApprovedLeave: 0, condonationStatus: "raw_pre_condonation" },
      { recordId: "ATT_05", anonymousStudentId: "ANON_DEMO_0003", offeringCode: "OFF_S2_CN", scope: "classroom_theory", asOfDate: "2026-03-20", classesConducted: 30, classesAttended: 23, classesApprovedLeave: 1, condonationStatus: "raw_pre_condonation" },
      { recordId: "ATT_06", anonymousStudentId: "ANON_DEMO_0003", offeringCode: "OFF_S2_LAB", scope: "laboratory", asOfDate: "2026-03-20", classesConducted: 12, classesAttended: 10, classesApprovedLeave: 0, condonationStatus: "raw_pre_condonation" },
      // Zero conducted classes edge case handled safely by calculations
      { recordId: "ATT_07", anonymousStudentId: "ANON_DEMO_0004", offeringCode: "OFF_S2_CN", scope: "classroom_theory", asOfDate: "2026-03-20", classesConducted: 0, classesAttended: 0, classesApprovedLeave: 0, condonationStatus: "raw_pre_condonation" },
      { recordId: "ATT_08", anonymousStudentId: "ANON_DEMO_0004", offeringCode: "OFF_S2_LAB", scope: "laboratory", asOfDate: "2026-03-20", classesConducted: 12, classesAttended: 11, classesApprovedLeave: 0, condonationStatus: "raw_pre_condonation" },
      { recordId: "ATT_09", anonymousStudentId: "ANON_DEMO_0005", offeringCode: "OFF_S2_CN", scope: "classroom_theory", asOfDate: "2026-03-20", classesConducted: 30, classesAttended: 23, classesApprovedLeave: 0, condonationStatus: "raw_pre_condonation" },
      { recordId: "ATT_10", anonymousStudentId: "ANON_DEMO_0005", offeringCode: "OFF_S2_LAB", scope: "laboratory", asOfDate: "2026-03-20", classesConducted: 12, classesAttended: 9, classesApprovedLeave: 0, condonationStatus: "raw_pre_condonation" },
      { recordId: "ATT_11", anonymousStudentId: "ANON_DEMO_0006", offeringCode: "OFF_S2_CN", scope: "classroom_theory", asOfDate: "2026-03-20", classesConducted: 30, classesAttended: 27, classesApprovedLeave: 0, condonationStatus: "raw_pre_condonation" },
      { recordId: "ATT_12", anonymousStudentId: "ANON_DEMO_0006", offeringCode: "OFF_S2_LAB", scope: "laboratory", asOfDate: "2026-03-20", classesConducted: 12, classesAttended: 11, classesApprovedLeave: 0, condonationStatus: "raw_pre_condonation" },
    ],
    subjectOutcomes: [
      { anonymousStudentId: "ANON_DEMO_0001", offeringCode: "OFF_S1_DS", outcomeType: "initial_regular", outcomeAttemptSeq: 1, resultStatus: "pass", externalScore: 52, externalMax: 60, outcomeRecordedDate: "2025-12-20" },
      { anonymousStudentId: "ANON_DEMO_0002", offeringCode: "OFF_S1_DS", outcomeType: "initial_regular", outcomeAttemptSeq: 1, resultStatus: "fail", externalScore: 18, externalMax: 60, outcomeRecordedDate: "2025-12-20" },
      { anonymousStudentId: "ANON_DEMO_0003", offeringCode: "OFF_S1_DB", outcomeType: "initial_regular", outcomeAttemptSeq: 1, resultStatus: "pass", externalScore: 44, externalMax: 60, outcomeRecordedDate: "2025-12-20" },
    ],
    semesterResults: [
      { anonymousStudentId: "ANON_DEMO_0001", semesterId: "SEM_1", revisionSeq: 1, eventType: "initial_declaration", sgpa: 8.8, creditsRegistered: 8, creditsEarned: 8, activeBacklogsAfterTerm: 0, outcomeRecordedDate: "2025-12-22" },
      { anonymousStudentId: "ANON_DEMO_0002", semesterId: "SEM_1", revisionSeq: 1, eventType: "initial_declaration", sgpa: 5.2, creditsRegistered: 8, creditsEarned: 4, activeBacklogsAfterTerm: 2, outcomeRecordedDate: "2025-12-22" },
      { anonymousStudentId: "ANON_DEMO_0003", semesterId: "SEM_1", revisionSeq: 1, eventType: "initial_declaration", sgpa: 7.4, creditsRegistered: 8, creditsEarned: 8, activeBacklogsAfterTerm: 0, outcomeRecordedDate: "2025-12-22" },
    ],
  };
}

