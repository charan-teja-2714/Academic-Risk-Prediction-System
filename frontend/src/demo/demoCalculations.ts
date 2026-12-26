/**
 * Pure, deterministic academic calculations driven by DemoAcademicConfig.
 *
 * - Strictly preserves `null` vs `0`.
 * - Never substitutes missing marks or zero conducted classes with fabricated defaults.
 * - Produces transparent rule-based alerts & arithmetic breakdowns — zero ML probabilities/SHAP.
 */

import type { DemoAcademicConfig } from "./demoConfig";
import type {
  DemoAssessmentComponent,
  DemoAssessmentRecord,
  DemoAttendanceRecord,
  DemoDataset,
  DemoOffering,
  DemoSemester,
  DemoSemesterResult,
  DemoStudent,
  DemoSubject,
  DemoSubjectOutcome,
} from "./demoData";

export type AlertLevel = "Normal" | "Watch" | "Attention" | "Insufficient Data";

export interface FactorItem {
  metric: string;
  observed: string;
  threshold: string;
  status: "within_limit" | "watch" | "below_threshold" | "missing";
  note: string;
}

export interface RuleBasedAlertResult {
  level: AlertLevel;
  reasons: string[];
  factors: FactorItem[];
}

export interface ResourceSuggestion {
  category: string;
  title: string;
  description: string;
  triggerReason: string;
}

export function calculateAttendancePercentage(
  record: Pick<DemoAttendanceRecord, "classesConducted" | "classesAttended"> | null | undefined
): number | null {
  if (!record || record.classesConducted === null || record.classesAttended === null) {
    return null;
  }
  if (record.classesConducted <= 0 || record.classesAttended < 0) {
    return null;
  }
  if (record.classesAttended > record.classesConducted) {
    return null;
  }
  return Number(((record.classesAttended / record.classesConducted) * 100).toFixed(2));
}

export function validateMarkInput(rawScore: number | null, maxScore: number, status: DemoAssessmentRecord["attemptStatus"]): string | null {
  if (maxScore <= 0) return "Maximum score must be greater than 0.";
  if (status === "scored") {
    if (rawScore === null) return "Enter a numeric score when status is Scored.";
    if (Number.isNaN(rawScore) || !Number.isFinite(rawScore)) return "Score must be a valid number.";
    if (rawScore < 0) return "Score cannot be negative.";
    if (rawScore > maxScore) return `Score cannot exceed maximum (${maxScore}).`;
    return null;
  }
  if (rawScore !== null) return "Leave score blank when status is not Scored.";
  return null;
}

export function isValidIsoDate(value: string): boolean {
  if (!/^\d{4}-\d{2}-\d{2}$/.test(value)) return false;
  const [y, m, d] = value.split("-").map(Number);
  const dt = new Date(Date.UTC(y, m - 1, d));
  return dt.getUTCFullYear() === y && dt.getUTCMonth() === m - 1 && dt.getUTCDate() === d;
}

export function validateAttemptDates(params: {
  attemptSeq: number;
  isRetake: boolean;
  attemptStatus: DemoAssessmentRecord["attemptStatus"];
  submittedDate?: string | null;
  gradedDate?: string | null;
  retakeDate?: string | null;
}): string | null {
  const { attemptSeq, isRetake, attemptStatus, submittedDate, gradedDate, retakeDate } = params;
  if (submittedDate && !isValidIsoDate(submittedDate)) {
    return "Submitted date must be a valid YYYY-MM-DD date.";
  }
  if (gradedDate && !isValidIsoDate(gradedDate)) {
    return "Graded date must be a valid YYYY-MM-DD date.";
  }
  if (retakeDate && !isValidIsoDate(retakeDate)) {
    return "Retake date must be a valid YYYY-MM-DD date.";
  }
  if ((isRetake || attemptSeq > 1) && !retakeDate) {
    return "Retake date is required for retake attempts.";
  }
  if (!isRetake && attemptSeq === 1 && retakeDate) {
    return "Leave retake date blank for initial attempt (sequence 1).";
  }
  if (attemptStatus === "not_yet_conducted" && (submittedDate || gradedDate)) {
    return "Leave submitted and graded dates blank when status is Not Yet Conducted.";
  }
  if (attemptStatus === "pending_grading" && gradedDate) {
    return "Leave graded date blank when status is Pending Grading.";
  }
  if (submittedDate && gradedDate && gradedDate < submittedDate) {
    return "Graded date cannot be earlier than submitted date.";
  }
  if (retakeDate && gradedDate && gradedDate < retakeDate) {
    return "Graded date cannot be earlier than retake date.";
  }
  return null;
}

export function validateAttendanceInput(conducted: number | null, attended: number | null, approvedLeave: number | null = 0): string | null {
  if (conducted === null || attended === null) return null;
  if (!Number.isInteger(conducted) || !Number.isInteger(attended)) return "Class counts must be whole numbers.";
  if (conducted < 0 || attended < 0) return "Class counts cannot be negative.";
  if (attended > conducted) return "Attended classes cannot exceed conducted classes.";
  if (approvedLeave !== null) {
    if (!Number.isInteger(approvedLeave)) return "Approved leave must be a whole number.";
    if (approvedLeave < 0) return "Approved leave cannot be negative.";
    if (approvedLeave > conducted - attended) return "Approved leave cannot exceed missed classes.";
  }
  return null;
}

/**
 * Selects the latest attendance snapshot per offering (and scope) by `asOfDate`,
 * so adding a newer dated snapshot updates rollups without averaging historical snapshots.
 */
export function selectLatestAttendanceSnapshots(
  records: DemoAttendanceRecord[]
): DemoAttendanceRecord[] {
  const byKey = new Map<string, DemoAttendanceRecord>();
  for (const r of records) {
    const key = `${r.anonymousStudentId}::${r.offeringCode}::${r.scope}`;
    const prev = byKey.get(key);
    if (!prev || r.asOfDate > prev.asOfDate || (r.asOfDate === prev.asOfDate && r.recordId > prev.recordId)) {
      byKey.set(key, r);
    }
  }
  return Array.from(byKey.values());
}

/**
 * Returns the latest scored attempt per component (preserving attempt_seq history separately).
 */
export function selectLatestComponentAttempts(
  records: DemoAssessmentRecord[]
): Map<string, DemoAssessmentRecord> {
  const byComp = new Map<string, DemoAssessmentRecord>();
  for (const r of records) {
    const prev = byComp.get(r.componentCode);
    if (!prev || r.attemptSeq > prev.attemptSeq) {
      byComp.set(r.componentCode, r);
    } else if (prev.attemptStatus !== "scored" && r.attemptStatus === "scored") {
      byComp.set(r.componentCode, r);
    }
  }
  return byComp;
}

/**
 * Computes weighted internal percentage strictly over scored non-external components.
 * Returns `null` if zero internal components are scored (never fabricates 0%).
 */
export function calculateInternalMarksPct(
  components: DemoAssessmentComponent[],
  records: DemoAssessmentRecord[]
): { internalPct: number | null; scoredCount: number; totalInternalCount: number } {
  const internalComps = components.filter((c) => !c.isExternalFinal);
  const latestMap = selectLatestComponentAttempts(records);

  let weightedSum = 0;
  let weightDenom = 0;
  let scoredCount = 0;

  for (const comp of internalComps) {
    const rec = latestMap.get(comp.componentCode);
    if (!rec || rec.attemptStatus !== "scored" || rec.rawScore === null || rec.maxScoreAtEntry <= 0) {
      continue;
    }
    const pct = (rec.rawScore / rec.maxScoreAtEntry) * 100;
    const w = comp.weightWithinInternalPct > 0 ? comp.weightWithinInternalPct : 1;
    weightedSum += pct * w;
    weightDenom += w;
    scoredCount += 1;
  }

  return {
    internalPct: weightDenom > 0 ? Number((weightedSum / weightDenom).toFixed(2)) : null,
    scoredCount,
    totalInternalCount: internalComps.length,
  };
}

/**
 * Computes combined subject percentage from internal % and external % using configured weights.
 * Returns `null` when either required component percentage is missing.
 */
export function calculateWeightedSubjectPerformance(
  internalPct: number | null,
  externalScore: number | null,
  externalMax: number | null,
  config: DemoAcademicConfig,
  internalWeightOverride?: number,
  externalWeightOverride?: number
): number | null {
  if (internalPct === null || externalScore === null || externalMax === null || externalMax <= 0) {
    return null;
  }
  const intW = internalWeightOverride ?? config.internalWeightPct;
  const extW = externalWeightOverride ?? config.externalWeightPct;
  const totalW = intW + extW;
  if (totalW <= 0) return null;

  const extPct = (externalScore / externalMax) * 100;
  return Number((((internalPct * intW) + (extPct * extW)) / totalW).toFixed(2));
}

export function mapPctToGradePoint(pct: number | null, config: DemoAcademicConfig): { label: string; gradePoint: number } | null {
  if (pct === null) return null;
  const clamped = Math.max(0, Math.min(100, pct));
  for (const band of config.gradeBands) {
    if (clamped >= band.minPct && clamped <= band.maxPct) {
      return { label: band.label, gradePoint: band.gradePoint };
    }
  }
  return null;
}

/**
 * Credit-weighted SGPA over items that have valid numeric grade points and positive credits.
 * Returns `null` if no valid credit-bearing items exist.
 */
export function calculateCreditWeightedSGPA(
  items: Array<{ credits: number; gradePoint: number | null; isCreditBearing?: boolean }>,
  scaleMax: number
): number | null {
  let num = 0;
  let denom = 0;
  for (const item of items) {
    if (item.isCreditBearing === false) continue;
    if (item.credits <= 0 || item.gradePoint === null) continue;
    const bounded = Math.min(scaleMax, Math.max(0, item.gradePoint));
    num += bounded * item.credits;
    denom += item.credits;
  }
  if (denom <= 0) return null;
  return Number((num / denom).toFixed(2));
}

export function countActiveBacklogs(
  semesterResults: DemoSemesterResult[],
  anonymousStudentId: string
): number {
  const rows = semesterResults
    .filter((r) => r.anonymousStudentId === anonymousStudentId)
    .sort((a, b) => a.revisionSeq - b.revisionSeq);
  if (rows.length === 0) return 0;
  return rows[rows.length - 1].activeBacklogsAfterTerm;
}

export function evaluateRuleBasedAlert(
  params: {
    attendancePct: number | null;
    internalPct: number | null;
    activeBacklogs: number;
  },
  config: DemoAcademicConfig
): RuleBasedAlertResult {
  const t = config.alertThresholds;
  const factors: FactorItem[] = [];
  const reasons: string[] = [];
  let hasAttention = false;
  let hasWatch = false;
  let hasAnyMetric = false;

  if (params.attendancePct === null) {
    factors.push({
      metric: "Attendance",
      observed: "Unavailable",
      threshold: `>= ${t.attendanceAttentionPct}%`,
      status: "missing",
      note: "No conducted classes or attendance record available.",
    });
  } else {
    hasAnyMetric = true;
    if (params.attendancePct < t.attendanceAttentionPct) {
      hasAttention = true;
      reasons.push(`Attendance (${params.attendancePct}%) is below the ${t.attendanceAttentionPct}% threshold.`);
      factors.push({
        metric: "Attendance",
        observed: `${params.attendancePct}%`,
        threshold: `>= ${t.attendanceAttentionPct}%`,
        status: "below_threshold",
        note: `${(t.attendanceAttentionPct - params.attendancePct).toFixed(2)} percentage points below threshold.`,
      });
    } else if (params.attendancePct < t.attendanceWatchPct) {
      hasWatch = true;
      reasons.push(`Attendance (${params.attendancePct}%) is in the watch band (${t.attendanceAttentionPct}–${t.attendanceWatchPct}%).`);
      factors.push({
        metric: "Attendance",
        observed: `${params.attendancePct}%`,
        threshold: `>= ${t.attendanceWatchPct}%`,
        status: "watch",
        note: "Close to the configured eligibility threshold.",
      });
    } else {
      factors.push({
        metric: "Attendance",
        observed: `${params.attendancePct}%`,
        threshold: `>= ${t.attendanceWatchPct}%`,
        status: "within_limit",
        note: "Meets configured attendance expectations.",
      });
    }
  }

  if (params.internalPct === null) {
    factors.push({
      metric: "Internal Performance",
      observed: "Unavailable",
      threshold: `>= ${t.internalAttentionPct}%`,
      status: "missing",
      note: "No scored internal assessments recorded yet.",
    });
  } else {
    hasAnyMetric = true;
    if (params.internalPct < t.internalAttentionPct) {
      hasAttention = true;
      reasons.push(`Internal performance (${params.internalPct}%) is below the ${t.internalAttentionPct}% threshold.`);
      factors.push({
        metric: "Internal Performance",
        observed: `${params.internalPct}%`,
        threshold: `>= ${t.internalAttentionPct}%`,
        status: "below_threshold",
        note: `${(t.internalAttentionPct - params.internalPct).toFixed(2)} percentage points below threshold.`,
      });
    } else if (params.internalPct < t.internalWatchPct) {
      hasWatch = true;
      reasons.push(`Internal performance (${params.internalPct}%) is in the watch band (${t.internalAttentionPct}–${t.internalWatchPct}%).`);
      factors.push({
        metric: "Internal Performance",
        observed: `${params.internalPct}%`,
        threshold: `>= ${t.internalWatchPct}%`,
        status: "watch",
        note: "Additional practice recommended before upcoming assessments.",
      });
    } else {
      factors.push({
        metric: "Internal Performance",
        observed: `${params.internalPct}%`,
        threshold: `>= ${t.internalWatchPct}%`,
        status: "within_limit",
        note: "Meets configured internal score expectations.",
      });
    }
  }

  if (params.activeBacklogs >= t.backlogAttentionCount) {
    hasAttention = true;
    reasons.push(`Active backlogs (${params.activeBacklogs}) meet or exceed the ${t.backlogAttentionCount}-backlog threshold.`);
    factors.push({
      metric: "Active Backlogs",
      observed: String(params.activeBacklogs),
      threshold: `< ${t.backlogAttentionCount}`,
      status: "below_threshold",
      note: "Prioritize backlog recovery scheduling.",
    });
  } else {
    factors.push({
      metric: "Active Backlogs",
      observed: String(params.activeBacklogs),
      threshold: `< ${t.backlogAttentionCount}`,
      status: params.activeBacklogs === 1 ? "watch" : "within_limit",
      note: params.activeBacklogs === 1 ? "Monitor single unresolved backlog." : "No backlog threshold triggered.",
    });
    if (params.activeBacklogs === 1) {
      hasWatch = true;
      reasons.push("Student has 1 unresolved backlog.");
    }
  }

  let level: AlertLevel;
  if (!hasAnyMetric && params.activeBacklogs === 0) {
    level = "Insufficient Data";
  } else if (hasAttention) {
    level = "Attention";
  } else if (hasWatch) {
    level = "Watch";
  } else {
    level = "Normal";
  }

  return { level, reasons, factors };
}

export function recommendLearningResources(
  alert: RuleBasedAlertResult,
  weakCategories: string[] = []
): ResourceSuggestion[] {
  const suggestions: ResourceSuggestion[] = [];
  const attendanceFactor = alert.factors.find((f) => f.metric === "Attendance");
  const internalFactor = alert.factors.find((f) => f.metric === "Internal Performance");
  const backlogFactor = alert.factors.find((f) => f.metric === "Active Backlogs");

  if (attendanceFactor && (attendanceFactor.status === "below_threshold" || attendanceFactor.status === "watch")) {
    suggestions.push({
      category: "Attendance & Scheduling",
      title: "Structured Weekly Attendance Plan",
      description: "Schedule faculty mentoring and set a weekly session-tracking plan to recover classroom attendance before term close.",
      triggerReason: `Triggered by Attendance (${attendanceFactor.observed}).`,
    });
  }

  if (internalFactor && (internalFactor.status === "below_threshold" || internalFactor.status === "watch")) {
    suggestions.push({
      category: "Concept Reinforcement",
      title: "Guided Practice Problem Sets",
      description: "Assign foundational revision sheets and timed practice quizzes covering recent internal assessment topics.",
      triggerReason: `Triggered by Internal Performance (${internalFactor.observed}).`,
    });
  }

  if (weakCategories.includes("lab") || weakCategories.includes("practical")) {
    suggestions.push({
      category: "Laboratory Support",
      title: "Supervised Lab Walkthrough Session",
      description: "Arrange guided lab exercises and peer review checkpoints before the next practical evaluation.",
      triggerReason: "Triggered by low laboratory component score.",
    });
  }

  if (backlogFactor && backlogFactor.status === "below_threshold") {
    suggestions.push({
      category: "Backlog Recovery",
      title: "Supplementary Examination Prep Timetable",
      description: "Break prior backlog syllabus units into manageable weekly milestones with mock paper reviews.",
      triggerReason: `Triggered by Active Backlogs (${backlogFactor.observed}).`,
    });
  }

  if (suggestions.length === 0) {
    suggestions.push({
      category: "Enrichment",
      title: "Optional Advanced Practice",
      description: "Student currently meets all configured thresholds. Provide optional extension exercises if desired.",
      triggerReason: "No rule-based alert thresholds triggered.",
    });
  }

  return suggestions;
}

export interface StudentCohortSummary {
  student: DemoStudent;
  attendancePct: number | null;
  internalPct: number | null;
  scoredComponentsCount: number;
  totalInternalComponentsCount: number;
  activeBacklogs: number;
  alert: RuleBasedAlertResult;
}

/**
 * Shared student-level rollup for current-term demonstration records.
 * Reused across Faculty Dashboard (FD-2) and upcoming Analysis/Risk/Reports views.
 * Never invents 0% for missing attendance or missing internal scores.
 */
export function summarizeCohortStudents(
  dataset: DemoDataset,
  config: DemoAcademicConfig
): StudentCohortSummary[] {
  return dataset.students.map((student) => {
    const currentOfferingCodes = new Set(
      dataset.offerings
        .filter((o) => o.semesterId === student.currentSemesterId)
        .map((o) => o.offeringCode)
    );

    const allStudentAttRecords = dataset.attendanceRecords.filter(
      (a) => a.anonymousStudentId === student.anonymousStudentId && currentOfferingCodes.has(a.offeringCode)
    );
    const attRecords = selectLatestAttendanceSnapshots(allStudentAttRecords);
    const validAttPcts = attRecords
      .map((a) => calculateAttendancePercentage(a))
      .filter((v): v is number => v !== null);
    const attendancePct =
      validAttPcts.length > 0
        ? Number((validAttPcts.reduce((sum, v) => sum + v, 0) / validAttPcts.length).toFixed(2))
        : null;

    const currentComponents = dataset.components.filter((c) => currentOfferingCodes.has(c.offeringCode));
    const currentMarks = dataset.assessmentRecords.filter(
      (r) => r.anonymousStudentId === student.anonymousStudentId && currentOfferingCodes.has(r.offeringCode)
    );
    const internalSummary = calculateInternalMarksPct(currentComponents, currentMarks);
    const activeBacklogs = countActiveBacklogs(dataset.semesterResults, student.anonymousStudentId);
    const alert = evaluateRuleBasedAlert(
      {
        attendancePct,
        internalPct: internalSummary.internalPct,
        activeBacklogs,
      },
      config
    );

    return {
      student,
      attendancePct,
      internalPct: internalSummary.internalPct,
      scoredComponentsCount: internalSummary.scoredCount,
      totalInternalComponentsCount: internalSummary.totalInternalCount,
      activeBacklogs,
      alert,
    };
  });
}

// ============================================================================
// FD-6 Academic Performance Analysis Helpers (pure, reusable, null-safe)
// ============================================================================

export interface SummaryStats {
  count: number;
  mean: number | null;
  median: number | null;
  min: number | null;
  max: number | null;
}

export function computeSummaryStats(values: Array<number | null | undefined>): SummaryStats {
  const valid = values
    .filter((v): v is number => typeof v === "number" && Number.isFinite(v))
    .sort((a, b) => a - b);
  if (valid.length === 0) {
    return { count: 0, mean: null, median: null, min: null, max: null };
  }
  const sum = valid.reduce((acc, v) => acc + v, 0);
  const mid = Math.floor(valid.length / 2);
  const median =
    valid.length % 2 === 1 ? valid[mid] : (valid[mid - 1] + valid[mid]) / 2;
  return {
    count: valid.length,
    mean: Number((sum / valid.length).toFixed(2)),
    median: Number(median.toFixed(2)),
    min: Number(valid[0].toFixed(2)),
    max: Number(valid[valid.length - 1].toFixed(2)),
  };
}

export function selectLatestSubjectOutcomes(
  outcomes: DemoSubjectOutcome[]
): Map<string, DemoSubjectOutcome> {
  const byKey = new Map<string, DemoSubjectOutcome>();
  for (const o of outcomes) {
    const key = `${o.anonymousStudentId}::${o.offeringCode}`;
    const prev = byKey.get(key);
    if (
      !prev ||
      o.outcomeAttemptSeq > prev.outcomeAttemptSeq ||
      (o.outcomeAttemptSeq === prev.outcomeAttemptSeq &&
        o.outcomeRecordedDate > prev.outcomeRecordedDate)
    ) {
      byKey.set(key, o);
    }
  }
  return byKey;
}

export function selectLatestSemesterResults(
  results: DemoSemesterResult[]
): Map<string, DemoSemesterResult> {
  const byKey = new Map<string, DemoSemesterResult>();
  for (const r of results) {
    const key = `${r.anonymousStudentId}::${r.semesterId}`;
    const prev = byKey.get(key);
    if (
      !prev ||
      r.revisionSeq > prev.revisionSeq ||
      (r.revisionSeq === prev.revisionSeq &&
        r.outcomeRecordedDate > prev.outcomeRecordedDate)
    ) {
      byKey.set(key, r);
    }
  }
  return byKey;
}

export interface DistributionBin {
  label: string;
  count: number;
  color: string;
}

export interface OfferingStudentRow {
  student: DemoStudent;
  internalPct: number | null;
  scoredComponentsCount: number;
  totalInternalComponentsCount: number;
  attendancePct: number | null;
  classesConducted: number | null;
  hasAttendanceSnapshot: boolean;
  externalScore: number | null;
  externalMax: number | null;
  externalPct: number | null;
  provisionalCombinedPct: number | null;
  gradeLabel: string | null;
  recordedOutcome: DemoSubjectOutcome | null;
}

export interface ComponentAnalysisRow {
  component: DemoAssessmentComponent;
  scoredCount: number;
  nonScoredOrMissingCount: number;
  scoreStats: SummaryStats;
  meanPct: number | null;
}

export interface OfferingAnalysis {
  offering: DemoOffering;
  subject: DemoSubject | null;
  semester: DemoSemester | null;
  studentRows: OfferingStudentRow[];
  internalStats: SummaryStats;
  attendanceStats: SummaryStats;
  externalStats: SummaryStats;
  provisionalCombinedStats: SummaryStats;
  outcomeCounts: {
    pass: number;
    fail: number;
    absent: number;
    incomplete: number;
    notRecorded: number;
  };
  componentRows: ComponentAnalysisRow[];
  internalDistribution: DistributionBin[];
}

function buildPercentageBins(values: Array<number | null>): DistributionBin[] {
  const bins: DistributionBin[] = [
    { label: "< 40%", count: 0, color: "#DC2626" },
    { label: "40–54.9%", count: 0, color: "#D97706" },
    { label: "55–74.9%", count: 0, color: "#2563EB" },
    { label: "75–100%", count: 0, color: "#059669" },
  ];
  for (const v of values) {
    if (v === null || !Number.isFinite(v)) continue;
    if (v < 40) bins[0].count += 1;
    else if (v < 55) bins[1].count += 1;
    else if (v < 75) bins[2].count += 1;
    else bins[3].count += 1;
  }
  return bins;
}

export function analyzeOfferingPerformance(
  dataset: DemoDataset,
  config: DemoAcademicConfig,
  offeringCode: string
): OfferingAnalysis | null {
  const offering = dataset.offerings.find((o) => o.offeringCode === offeringCode);
  if (!offering) return null;

  const subject = dataset.subjects.find((s) => s.subjectCode === offering.subjectCode) ?? null;
  const semester = dataset.semesters.find((s) => s.semesterId === offering.semesterId) ?? null;
  const components = dataset.components.filter((c) => c.offeringCode === offeringCode);
  const latestOutcomes = selectLatestSubjectOutcomes(dataset.subjectOutcomes);

  const idsWithRecords = new Set<string>();
  for (const r of dataset.assessmentRecords) {
    if (r.offeringCode === offeringCode) idsWithRecords.add(r.anonymousStudentId);
  }
  for (const a of dataset.attendanceRecords) {
    if (a.offeringCode === offeringCode) idsWithRecords.add(a.anonymousStudentId);
  }
  for (const o of dataset.subjectOutcomes) {
    if (o.offeringCode === offeringCode) idsWithRecords.add(o.anonymousStudentId);
  }

  const enrolled = dataset.students.filter(
    (s) => s.currentSemesterId === offering.semesterId || idsWithRecords.has(s.anonymousStudentId)
  );

  const outcomeCounts = { pass: 0, fail: 0, absent: 0, incomplete: 0, notRecorded: 0 };

  const studentRows: OfferingStudentRow[] = enrolled.map((student) => {
    const studentMarks = dataset.assessmentRecords.filter(
      (r) => r.anonymousStudentId === student.anonymousStudentId && r.offeringCode === offeringCode
    );
    const internalSummary = calculateInternalMarksPct(components, studentMarks);

    const rawAtt = dataset.attendanceRecords.filter(
      (a) => a.anonymousStudentId === student.anonymousStudentId && a.offeringCode === offeringCode
    );
    const latestSnaps = selectLatestAttendanceSnapshots(rawAtt);
    const validAttPcts = latestSnaps
      .map((s) => calculateAttendancePercentage(s))
      .filter((v): v is number => v !== null);
    const attendancePct =
      validAttPcts.length > 0
        ? Number((validAttPcts.reduce((acc, v) => acc + v, 0) / validAttPcts.length).toFixed(2))
        : null;
    const classesConducted =
      latestSnaps.length > 0
        ? latestSnaps.reduce((acc, s) => acc + (s.classesConducted ?? 0), 0)
        : null;

    const recordedOutcome = latestOutcomes.get(`${student.anonymousStudentId}::${offeringCode}`) ?? null;
    if (!recordedOutcome) {
      outcomeCounts.notRecorded += 1;
    } else if (recordedOutcome.resultStatus === "pass") {
      outcomeCounts.pass += 1;
    } else if (recordedOutcome.resultStatus === "fail") {
      outcomeCounts.fail += 1;
    } else if (recordedOutcome.resultStatus === "absent") {
      outcomeCounts.absent += 1;
    } else {
      outcomeCounts.incomplete += 1;
    }

    const externalScore = recordedOutcome?.externalScore ?? null;
    const externalMax = recordedOutcome?.externalMax ?? null;
    const externalPct =
      externalScore !== null && externalMax !== null && externalMax > 0
        ? Number(((externalScore / externalMax) * 100).toFixed(2))
        : null;

    const provisionalCombinedPct = calculateWeightedSubjectPerformance(
      internalSummary.internalPct,
      externalScore,
      externalMax,
      config,
      offering.internalWeightPct,
      offering.externalWeightPct
    );
    const band = mapPctToGradePoint(provisionalCombinedPct, config);

    return {
      student,
      internalPct: internalSummary.internalPct,
      scoredComponentsCount: internalSummary.scoredCount,
      totalInternalComponentsCount: internalSummary.totalInternalCount,
      attendancePct,
      classesConducted,
      hasAttendanceSnapshot: latestSnaps.length > 0,
      externalScore,
      externalMax,
      externalPct,
      provisionalCombinedPct,
      gradeLabel: band?.label ?? null,
      recordedOutcome,
    };
  });

  // Per-component stats using latest attempt per student (retakes never double-counted)
  const componentRows: ComponentAnalysisRow[] = components.map((comp) => {
    const scores: Array<number | null> = [];
    const pcts: Array<number | null> = [];
    let nonScoredOrMissingCount = 0;

    for (const student of enrolled) {
      const compAttempts = dataset.assessmentRecords.filter(
        (r) =>
          r.anonymousStudentId === student.anonymousStudentId &&
          r.offeringCode === offeringCode &&
          r.componentCode === comp.componentCode
      );
      const latest = selectLatestComponentAttempts(compAttempts).get(comp.componentCode);
      if (latest && latest.attemptStatus === "scored" && latest.rawScore !== null && latest.maxScoreAtEntry > 0) {
        scores.push(latest.rawScore);
        pcts.push((latest.rawScore / latest.maxScoreAtEntry) * 100);
      } else {
        nonScoredOrMissingCount += 1;
      }
    }

    const scoreStats = computeSummaryStats(scores);
    const pctStats = computeSummaryStats(pcts);

    return {
      component: comp,
      scoredCount: scoreStats.count,
      nonScoredOrMissingCount,
      scoreStats,
      meanPct: pctStats.mean,
    };
  });

  return {
    offering,
    subject,
    semester,
    studentRows,
    internalStats: computeSummaryStats(studentRows.map((r) => r.internalPct)),
    attendanceStats: computeSummaryStats(studentRows.map((r) => r.attendancePct)),
    externalStats: computeSummaryStats(studentRows.map((r) => r.externalPct)),
    provisionalCombinedStats: computeSummaryStats(studentRows.map((r) => r.provisionalCombinedPct)),
    outcomeCounts,
    componentRows,
    internalDistribution: buildPercentageBins(studentRows.map((r) => r.internalPct)),
  };
}

export interface SemesterStudentRow {
  student: DemoStudent;
  declaredResult: DemoSemesterResult | null;
  sgpa: number | null;
  creditsRegistered: number | null;
  creditsEarned: number | null;
  activeBacklogs: number | null;
  subjectsPassed: number;
  subjectsFailed: number;
  subjectsNotRecorded: number;
  provisionalInternalPct: number | null;
  attendancePct: number | null;
}

export interface SemesterAnalysis {
  semester: DemoSemester;
  offeringCount: number;
  studentRows: SemesterStudentRow[];
  sgpaStats: SummaryStats;
  internalStats: SummaryStats;
  attendanceStats: SummaryStats;
  declaredResultCount: number;
  undeclaredResultCount: number;
  totalCreditsRegistered: number | null;
  totalCreditsEarned: number | null;
  totalSubjectsPassed: number;
  totalSubjectsFailed: number;
  studentsWithBacklogsCount: number | null;
  internalDistribution: DistributionBin[];
}

export function analyzeSemesterPerformance(
  dataset: DemoDataset,
  config: DemoAcademicConfig,
  semesterId: string
): SemesterAnalysis | null {
  const semester = dataset.semesters.find((s) => s.semesterId === semesterId);
  if (!semester) return null;

  const semOfferings = dataset.offerings.filter((o) => o.semesterId === semesterId);
  const offeringAnalyses = semOfferings
    .map((o) => analyzeOfferingPerformance(dataset, config, o.offeringCode))
    .filter((a): a is OfferingAnalysis => a !== null);

  const latestSemResults = selectLatestSemesterResults(dataset.semesterResults);

  const idsWithTermActivity = new Set<string>();
  for (const r of dataset.semesterResults) {
    if (r.semesterId === semesterId) idsWithTermActivity.add(r.anonymousStudentId);
  }
  for (const oa of offeringAnalyses) {
    for (const sr of oa.studentRows) {
      idsWithTermActivity.add(sr.student.anonymousStudentId);
    }
  }

  const termStudents = dataset.students.filter(
    (s) => s.currentSemesterId === semesterId || idsWithTermActivity.has(s.anonymousStudentId)
  );

  let declaredResultCount = 0;
  let undeclaredResultCount = 0;
  let creditsRegSum = 0;
  let creditsEarnedSum = 0;
  let hasCreditData = false;
  let totalSubjectsPassed = 0;
  let totalSubjectsFailed = 0;
  let backlogStudents = 0;
  let hasBacklogData = false;

  const studentRows: SemesterStudentRow[] = termStudents.map((student) => {
    const declared = latestSemResults.get(`${student.anonymousStudentId}::${semesterId}`) ?? null;
    if (declared) {
      declaredResultCount += 1;
      creditsRegSum += declared.creditsRegistered;
      creditsEarnedSum += declared.creditsEarned;
      hasCreditData = true;
      hasBacklogData = true;
      if (declared.activeBacklogsAfterTerm > 0) backlogStudents += 1;
    } else {
      undeclaredResultCount += 1;
    }

    const intVals: number[] = [];
    const attVals: number[] = [];
    let passed = 0;
    let failed = 0;
    let notRecorded = 0;

    for (const oa of offeringAnalyses) {
      const row = oa.studentRows.find((r) => r.student.anonymousStudentId === student.anonymousStudentId);
      if (!row) continue;
      if (row.internalPct !== null) intVals.push(row.internalPct);
      if (row.attendancePct !== null) attVals.push(row.attendancePct);
      if (row.recordedOutcome?.resultStatus === "pass") passed += 1;
      else if (row.recordedOutcome?.resultStatus === "fail") failed += 1;
      else notRecorded += 1;
    }

    totalSubjectsPassed += passed;
    totalSubjectsFailed += failed;

    return {
      student,
      declaredResult: declared,
      sgpa: declared?.sgpa ?? null,
      creditsRegistered: declared?.creditsRegistered ?? null,
      creditsEarned: declared?.creditsEarned ?? null,
      activeBacklogs: declared?.activeBacklogsAfterTerm ?? null,
      subjectsPassed: passed,
      subjectsFailed: failed,
      subjectsNotRecorded: notRecorded,
      provisionalInternalPct:
        intVals.length > 0
          ? Number((intVals.reduce((a, b) => a + b, 0) / intVals.length).toFixed(2))
          : null,
      attendancePct:
        attVals.length > 0
          ? Number((attVals.reduce((a, b) => a + b, 0) / attVals.length).toFixed(2))
          : null,
    };
  });

  return {
    semester,
    offeringCount: semOfferings.length,
    studentRows,
    sgpaStats: computeSummaryStats(studentRows.map((r) => r.sgpa)),
    internalStats: computeSummaryStats(studentRows.map((r) => r.provisionalInternalPct)),
    attendanceStats: computeSummaryStats(studentRows.map((r) => r.attendancePct)),
    declaredResultCount,
    undeclaredResultCount,
    totalCreditsRegistered: hasCreditData ? creditsRegSum : null,
    totalCreditsEarned: hasCreditData ? creditsEarnedSum : null,
    totalSubjectsPassed,
    totalSubjectsFailed,
    studentsWithBacklogsCount: hasBacklogData ? backlogStudents : null,
    internalDistribution: buildPercentageBins(studentRows.map((r) => r.provisionalInternalPct)),
  };
}

export interface CohortOverviewAnalysis {
  cohortSummaries: StudentCohortSummary[];
  totalStudents: number;
  studentsWithAcademicRecords: number;
  internalStats: SummaryStats;
  attendanceStats: SummaryStats;
  studentsWithActiveBacklogs: number;
  performanceDistribution: Array<{ level: AlertLevel; count: number; color: string }>;
  subjectOutcomeCounts: {
    pass: number;
    fail: number;
    absent: number;
    incomplete: number;
    totalRecorded: number;
  };
  subjectComparison: Array<{
    offeringCode: string;
    label: string;
    semesterId: string;
    meanInternalPct: number | null;
    meanAttendancePct: number | null;
    scoredStudents: number;
  }>;
  semesterComparison: Array<{
    semesterId: string;
    label: string;
    meanInternalPct: number | null;
    meanAttendancePct: number | null;
    meanSgpa: number | null;
    declaredResultCount: number;
  }>;
  hasComparableSemesters: boolean;
}

export function analyzeCohortOverview(
  dataset: DemoDataset,
  config: DemoAcademicConfig
): CohortOverviewAnalysis {
  const cohortSummaries = summarizeCohortStudents(dataset, config);

  const studentsWithAcademicRecords = cohortSummaries.filter(
    (s) => s.attendancePct !== null || s.internalPct !== null || s.activeBacklogs > 0
  ).length;

  const studentsWithActiveBacklogs = cohortSummaries.filter((s) => s.activeBacklogs > 0).length;

  const levels: Array<{ level: AlertLevel; color: string }> = [
    { level: "Normal", color: "#059669" },
    { level: "Watch", color: "#D97706" },
    { level: "Attention", color: "#DC2626" },
    { level: "Insufficient Data", color: "#64748B" },
  ];
  const performanceDistribution = levels.map((item) => ({
    level: item.level,
    color: item.color,
    count: cohortSummaries.filter((s) => s.alert.level === item.level).length,
  }));

  const latestOutcomes = Array.from(selectLatestSubjectOutcomes(dataset.subjectOutcomes).values());
  const subjectOutcomeCounts = {
    pass: latestOutcomes.filter((o) => o.resultStatus === "pass").length,
    fail: latestOutcomes.filter((o) => o.resultStatus === "fail").length,
    absent: latestOutcomes.filter((o) => o.resultStatus === "absent").length,
    incomplete: latestOutcomes.filter((o) => o.resultStatus === "incomplete").length,
    totalRecorded: latestOutcomes.length,
  };

  const subjectComparison = dataset.offerings
    .map((off) => {
      const a = analyzeOfferingPerformance(dataset, config, off.offeringCode);
      if (!a) return null;
      return {
        offeringCode: off.offeringCode,
        label: `${a.subject?.subjectCode ?? off.subjectCode} (${off.offeringCode})`,
        semesterId: off.semesterId,
        meanInternalPct: a.internalStats.mean,
        meanAttendancePct: a.attendanceStats.mean,
        scoredStudents: a.internalStats.count,
      };
    })
    .filter((x): x is NonNullable<typeof x> => x !== null && (x.meanInternalPct !== null || x.meanAttendancePct !== null));

  const semesterComparison = dataset.semesters
    .map((sem) => {
      const a = analyzeSemesterPerformance(dataset, config, sem.semesterId);
      if (!a) return null;
      return {
        semesterId: sem.semesterId,
        label: sem.label,
        meanInternalPct: a.internalStats.mean,
        meanAttendancePct: a.attendanceStats.mean,
        meanSgpa: a.sgpaStats.mean,
        declaredResultCount: a.declaredResultCount,
      };
    })
    .filter((x): x is NonNullable<typeof x> => x !== null);

  const semestersWithInternal = semesterComparison.filter((s) => s.meanInternalPct !== null).length;
  const semestersWithSgpa = semesterComparison.filter((s) => s.meanSgpa !== null).length;
  const hasComparableSemesters = semestersWithInternal >= 2 || semestersWithSgpa >= 2;

  return {
    cohortSummaries,
    totalStudents: cohortSummaries.length,
    studentsWithAcademicRecords,
    internalStats: computeSummaryStats(cohortSummaries.map((s) => s.internalPct)),
    attendanceStats: computeSummaryStats(cohortSummaries.map((s) => s.attendancePct)),
    studentsWithActiveBacklogs,
    performanceDistribution,
    subjectOutcomeCounts,
    subjectComparison,
    semesterComparison,
    hasComparableSemesters,
  };
}

// ============================================================================
// FD-7 Transparent Rule-Based Risk Assessment Helpers (pure, no ML/SHAP)
// ============================================================================

export type RiskIndicatorStatus =
  | "within_limit"
  | "watch"
  | "attention"
  | "missing"
  | "config_unavailable";

export type RiskDataSourceType =
  | "recorded_outcome"
  | "calculated_provisional"
  | "missing_info";

export interface RiskIndicator {
  key: string;
  name: string;
  observed: string;
  threshold: string;
  status: RiskIndicatorStatus;
  triggered: boolean;
  sourceType: RiskDataSourceType;
  explanation: string;
}

export interface StudentSubjectProvisionalDetail {
  offeringCode: string;
  subjectCode: string;
  subjectName: string;
  semesterId: string;
  internalPct: number | null;
  scoredCount: number;
  totalInternalCount: number;
  attendancePct: number | null;
  hasZeroConducted: boolean;
  requiresAttention: boolean;
}

export interface StudentRecordedOutcomeDetail {
  offeringCode: string;
  subjectCode: string;
  subjectName: string;
  resultStatus: DemoSubjectOutcome["resultStatus"];
  outcomeType: DemoSubjectOutcome["outcomeType"];
  outcomeAttemptSeq: number;
  externalScore: number | null;
  externalMax: number | null;
  outcomeRecordedDate: string;
}

export interface StudentRiskAssessment {
  student: DemoStudent;
  semesterLabel: string;
  level: AlertLevel;
  indicators: RiskIndicator[];
  triggeredCount: number;
  keyReasons: string[];
  attendancePct: number | null;
  internalPct: number | null;
  activeBacklogs: number | null;
  pendingAssessmentsCount: number;
  enrolledSubjectCodes: string[];
  provisionalSubjects: StudentSubjectProvisionalDetail[];
  recordedOutcomes: StudentRecordedOutcomeDetail[];
  missingDataNotes: string[];
  followUpActions: string[];
}

export interface CohortRiskSummary {
  assessments: StudentRiskAssessment[];
  totalStudents: number;
  normalCount: number;
  watchCount: number;
  attentionCount: number;
  insufficientDataCount: number;
  distribution: Array<{ level: AlertLevel; count: number; color: string }>;
}

function isValidThreshold(value: unknown): value is number {
  return typeof value === "number" && Number.isFinite(value);
}

export function assessStudentRisk(
  dataset: DemoDataset,
  config: Partial<DemoAcademicConfig> | null | undefined,
  student: DemoStudent
): StudentRiskAssessment {
  const thresholds = config?.alertThresholds;
  const attWatch = thresholds?.attendanceWatchPct;
  const attAttn = thresholds?.attendanceAttentionPct;
  const intWatch = thresholds?.internalWatchPct;
  const intAttn = thresholds?.internalAttentionPct;
  const backlogAttn = thresholds?.backlogAttentionCount;

  const semester = dataset.semesters.find((s) => s.semesterId === student.currentSemesterId);
  const semesterLabel = semester?.label ?? student.currentSemesterId;

  const currentOfferings = dataset.offerings.filter((o) => o.semesterId === student.currentSemesterId);
  const currentOfferingCodes = new Set(currentOfferings.map((o) => o.offeringCode));

  // Build subject-offering provisional details (uses latest attempts & latest attendance snapshots)
  const provisionalSubjects: StudentSubjectProvisionalDetail[] = currentOfferings.map((off) => {
    const subj = dataset.subjects.find((s) => s.subjectCode === off.subjectCode);
    const comps = dataset.components.filter((c) => c.offeringCode === off.offeringCode);
    const marks = dataset.assessmentRecords.filter(
      (r) => r.anonymousStudentId === student.anonymousStudentId && r.offeringCode === off.offeringCode
    );
    const intSummary = calculateInternalMarksPct(comps, marks);

    const rawAtt = dataset.attendanceRecords.filter(
      (a) => a.anonymousStudentId === student.anonymousStudentId && a.offeringCode === off.offeringCode
    );
    const latestSnaps = selectLatestAttendanceSnapshots(rawAtt);
    const validAttPcts = latestSnaps
      .map((s) => calculateAttendancePercentage(s))
      .filter((v): v is number => v !== null);
    const attendancePct =
      validAttPcts.length > 0
        ? Number((validAttPcts.reduce((acc, v) => acc + v, 0) / validAttPcts.length).toFixed(2))
        : null;
    const hasZeroConducted = latestSnaps.some((s) => s.classesConducted === 0);

    const belowAtt =
      attendancePct !== null && isValidThreshold(attAttn) && attendancePct < attAttn;
    const belowInt =
      intSummary.internalPct !== null && isValidThreshold(intAttn) && intSummary.internalPct < intAttn;

    return {
      offeringCode: off.offeringCode,
      subjectCode: off.subjectCode,
      subjectName: subj?.subjectName ?? off.subjectCode,
      semesterId: off.semesterId,
      internalPct: intSummary.internalPct,
      scoredCount: intSummary.scoredCount,
      totalInternalCount: intSummary.totalInternalCount,
      attendancePct,
      hasZeroConducted,
      requiresAttention: belowAtt || belowInt,
    };
  });

  // Enrolled subject codes across current offerings + any recorded student history (supports subject filter)
  const subjectCodeSet = new Set<string>(currentOfferings.map((o) => o.subjectCode));
  const offeringSubjectMap = new Map(dataset.offerings.map((o) => [o.offeringCode, o.subjectCode]));
  for (const r of dataset.assessmentRecords) {
    if (r.anonymousStudentId === student.anonymousStudentId) {
      const sc = offeringSubjectMap.get(r.offeringCode);
      if (sc) subjectCodeSet.add(sc);
    }
  }
  for (const a of dataset.attendanceRecords) {
    if (a.anonymousStudentId === student.anonymousStudentId) {
      const sc = offeringSubjectMap.get(a.offeringCode);
      if (sc) subjectCodeSet.add(sc);
    }
  }
  for (const o of dataset.subjectOutcomes) {
    if (o.anonymousStudentId === student.anonymousStudentId) {
      const sc = offeringSubjectMap.get(o.offeringCode);
      if (sc) subjectCodeSet.add(sc);
    }
  }

  // Student-level current-term attendance & internal metrics (identical logic to summarizeCohortStudents)
  const currentAttSnaps = selectLatestAttendanceSnapshots(
    dataset.attendanceRecords.filter(
      (a) => a.anonymousStudentId === student.anonymousStudentId && currentOfferingCodes.has(a.offeringCode)
    )
  );
  const validAttPcts = currentAttSnaps
    .map((a) => calculateAttendancePercentage(a))
    .filter((v): v is number => v !== null);
  const attendancePct =
    validAttPcts.length > 0
      ? Number((validAttPcts.reduce((sum, v) => sum + v, 0) / validAttPcts.length).toFixed(2))
      : null;

  const currentComponents = dataset.components.filter((c) => currentOfferingCodes.has(c.offeringCode));
  const currentMarks = dataset.assessmentRecords.filter(
    (r) => r.anonymousStudentId === student.anonymousStudentId && currentOfferingCodes.has(r.offeringCode)
  );
  const internalSummary = calculateInternalMarksPct(currentComponents, currentMarks);
  const internalPct = internalSummary.internalPct;

  // Count pending / unrecorded latest attempts in current term (never treated as zero)
  const latestMarksByOfferingComp = new Map<string, DemoAssessmentRecord>();
  for (const m of currentMarks) {
    const key = `${m.offeringCode}::${m.componentCode}`;
    const prev = latestMarksByOfferingComp.get(key);
    if (!prev || m.attemptSeq > prev.attemptSeq) {
      latestMarksByOfferingComp.set(key, m);
    }
  }
  let pendingAssessmentsCount = 0;
  for (const rec of latestMarksByOfferingComp.values()) {
    if (rec.attemptStatus === "pending_grading" || rec.attemptStatus === "missing_unrecorded") {
      pendingAssessmentsCount += 1;
    }
  }

  // Recorded subject outcomes (latest attempt per offering — never treats missing as fail)
  const latestSubjectOutcomesMap = selectLatestSubjectOutcomes(
    dataset.subjectOutcomes.filter((o) => o.anonymousStudentId === student.anonymousStudentId)
  );
  const recordedOutcomes: StudentRecordedOutcomeDetail[] = Array.from(
    latestSubjectOutcomesMap.values()
  ).map((o) => {
    const sc = offeringSubjectMap.get(o.offeringCode) ?? o.offeringCode;
    const subj = dataset.subjects.find((s) => s.subjectCode === sc);
    return {
      offeringCode: o.offeringCode,
      subjectCode: sc,
      subjectName: subj?.subjectName ?? sc,
      resultStatus: o.resultStatus,
      outcomeType: o.outcomeType,
      outcomeAttemptSeq: o.outcomeAttemptSeq,
      externalScore: o.externalScore,
      externalMax: o.externalMax,
      outcomeRecordedDate: o.outcomeRecordedDate,
    };
  });
  const recordedFailedCount = recordedOutcomes.filter((o) => o.resultStatus === "fail").length;

  // Declared semester backlogs (latest revision) — avoids duplicating recorded subject fails
  const latestSemRows = Array.from(
    selectLatestSemesterResults(
      dataset.semesterResults.filter((r) => r.anonymousStudentId === student.anonymousStudentId)
    ).values()
  ).sort((a, b) => a.outcomeRecordedDate.localeCompare(b.outcomeRecordedDate));
  const hasDeclaredSemesterResult = latestSemRows.length > 0;
  const activeBacklogs = hasDeclaredSemesterResult
    ? latestSemRows[latestSemRows.length - 1].activeBacklogsAfterTerm
    : recordedFailedCount > 0
    ? recordedFailedCount
    : null;

  // Build non-overlapping, transparent rule-based indicators
  const indicators: RiskIndicator[] = [];
  const missingDataNotes: string[] = [];
  const followUpActions = new Set<string>();

  let hasAttention = false;
  let hasWatch = false;
  let hasMissingCoreMetric = false;
  let hasConfigGap = false;
  let evaluableCoreCount = 0;

  // Indicator 1: Attendance
  if (attendancePct === null) {
    hasMissingCoreMetric = true;
    const zeroNote = currentAttSnaps.some((s) => s.classesConducted === 0)
      ? "One or more snapshots record zero classes conducted and are excluded from percentage calculation."
      : "No valid attendance snapshot is recorded for the current semester.";
    missingDataNotes.push(zeroNote);
    indicators.push({
      key: "attendance",
      name: "Attendance",
      observed: currentAttSnaps.some((s) => s.classesConducted === 0)
        ? "N/A (0 conducted)"
        : "Unavailable",
      threshold: isValidThreshold(attAttn) ? `>= ${attAttn}% (Watch >= ${isValidThreshold(attWatch) ? attWatch : attAttn}%)` : "Not configured",
      status: "missing",
      triggered: false,
      sourceType: "missing_info",
      explanation: zeroNote,
    });
    followUpActions.add("Review attendance records and confirm snapshot completeness.");
  } else if (!isValidThreshold(attAttn)) {
    hasConfigGap = true;
    indicators.push({
      key: "attendance",
      name: "Attendance",
      observed: `${attendancePct}%`,
      threshold: "Not configured",
      status: "config_unavailable",
      triggered: false,
      sourceType: "calculated_provisional",
      explanation: "Attendance attention threshold is not configured; indicator cannot be evaluated.",
    });
  } else {
    evaluableCoreCount += 1;
    const watchLimit = isValidThreshold(attWatch) ? attWatch : attAttn;
    if (attendancePct < attAttn) {
      hasAttention = true;
      indicators.push({
        key: "attendance",
        name: "Attendance",
        observed: `${attendancePct}%`,
        threshold: `Attention < ${attAttn}%`,
        status: "attention",
        triggered: true,
        sourceType: "calculated_provisional",
        explanation: `Current attendance is ${(attAttn - attendancePct).toFixed(2)} percentage points below the configured ${attAttn}% threshold.`,
      });
      followUpActions.add("Review attendance records and schedule a faculty discussion.");
    } else if (isValidThreshold(attWatch) && attendancePct < watchLimit) {
      hasWatch = true;
      indicators.push({
        key: "attendance",
        name: "Attendance",
        observed: `${attendancePct}%`,
        threshold: `Watch < ${watchLimit}%`,
        status: "watch",
        triggered: true,
        sourceType: "calculated_provisional",
        explanation: `Current attendance is between ${attAttn}% and ${watchLimit}%, approaching the configured threshold.`,
      });
      followUpActions.add("Monitor upcoming attendance and check in with the student.");
    } else {
      indicators.push({
        key: "attendance",
        name: "Attendance",
        observed: `${attendancePct}%`,
        threshold: `>= ${watchLimit}%`,
        status: "within_limit",
        triggered: false,
        sourceType: "calculated_provisional",
        explanation: "Meets configured attendance expectations based on latest dated snapshots.",
      });
    }
  }

  // Indicator 2: Internal Assessment Performance
  if (internalPct === null) {
    hasMissingCoreMetric = true;
    const note =
      pendingAssessmentsCount > 0
        ? `${pendingAssessmentsCount} assessment record(s) are pending or unrecorded; pending marks are never treated as zero.`
        : "No scored internal assessment attempts are available for the current semester.";
    missingDataNotes.push(note);
    indicators.push({
      key: "internal_performance",
      name: "Internal Assessment Performance",
      observed: "Unavailable",
      threshold: isValidThreshold(intAttn) ? `>= ${intAttn}% (Watch >= ${isValidThreshold(intWatch) ? intWatch : intAttn}%)` : "Not configured",
      status: "missing",
      triggered: false,
      sourceType: "missing_info",
      explanation: note,
    });
    followUpActions.add("Review pending or missing internal assessment entries.");
  } else if (!isValidThreshold(intAttn)) {
    hasConfigGap = true;
    indicators.push({
      key: "internal_performance",
      name: "Internal Assessment Performance",
      observed: `${internalPct}%`,
      threshold: "Not configured",
      status: "config_unavailable",
      triggered: false,
      sourceType: "calculated_provisional",
      explanation: "Internal performance threshold is not configured; indicator cannot be evaluated.",
    });
  } else {
    evaluableCoreCount += 1;
    const watchLimit = isValidThreshold(intWatch) ? intWatch : intAttn;
    if (internalPct < intAttn) {
      hasAttention = true;
      indicators.push({
        key: "internal_performance",
        name: "Internal Assessment Performance",
        observed: `${internalPct}%`,
        threshold: `Attention < ${intAttn}%`,
        status: "attention",
        triggered: true,
        sourceType: "calculated_provisional",
        explanation: `Provisional internal performance is ${(intAttn - internalPct).toFixed(2)} percentage points below the configured ${intAttn}% threshold (${internalSummary.scoredCount}/${internalSummary.totalInternalCount} scored).`,
      });
      followUpActions.add("Provide subject-level learning support and review recent assessment attempts.");
    } else if (isValidThreshold(intWatch) && internalPct < watchLimit) {
      hasWatch = true;
      indicators.push({
        key: "internal_performance",
        name: "Internal Assessment Performance",
        observed: `${internalPct}%`,
        threshold: `Watch < ${watchLimit}%`,
        status: "watch",
        triggered: true,
        sourceType: "calculated_provisional",
        explanation: `Provisional internal performance is in the watch band (${intAttn}%–${watchLimit}%).`,
      });
      followUpActions.add("Provide targeted practice exercises before upcoming internal assessments.");
    } else {
      indicators.push({
        key: "internal_performance",
        name: "Internal Assessment Performance",
        observed: `${internalPct}%`,
        threshold: `>= ${watchLimit}%`,
        status: "within_limit",
        triggered: false,
        sourceType: "calculated_provisional",
        explanation: `Meets configured internal score expectations (${internalSummary.scoredCount}/${internalSummary.totalInternalCount} internal components scored).`,
      });
    }
  }

  // Indicator 3: Active Backlogs / Recorded Subject Failures (non-overlapping single indicator)
  if (activeBacklogs === null) {
    indicators.push({
      key: "backlogs_failures",
      name: "Active Backlogs / Recorded Failures",
      observed: "No declared backlog data",
      threshold: isValidThreshold(backlogAttn) ? `< ${backlogAttn}` : "Not configured",
      status: "within_limit",
      triggered: false,
      sourceType: "missing_info",
      explanation: "No prior declared semester results or recorded subject failures exist. Missing outcomes are never treated as failures.",
    });
  } else if (!isValidThreshold(backlogAttn)) {
    hasConfigGap = true;
    indicators.push({
      key: "backlogs_failures",
      name: "Active Backlogs / Recorded Failures",
      observed: String(activeBacklogs),
      threshold: "Not configured",
      status: "config_unavailable",
      triggered: false,
      sourceType: "recorded_outcome",
      explanation: "Backlog threshold is not configured; indicator cannot be evaluated.",
    });
  } else {
    const sourceDesc = hasDeclaredSemesterResult
      ? "latest declared semester result"
      : "recorded subject outcome failure count";
    if (activeBacklogs >= backlogAttn) {
      hasAttention = true;
      indicators.push({
        key: "backlogs_failures",
        name: "Active Backlogs / Recorded Failures",
        observed: String(activeBacklogs),
        threshold: `Attention >= ${backlogAttn}`,
        status: "attention",
        triggered: true,
        sourceType: "recorded_outcome",
        explanation: `${activeBacklogs} active backlog(s) from ${sourceDesc} meet or exceed the configured threshold (${backlogAttn}).`,
      });
      followUpActions.add("Review prior backlog recovery plan and supplementary exam timeline.");
    } else if (activeBacklogs > 0) {
      hasWatch = true;
      indicators.push({
        key: "backlogs_failures",
        name: "Active Backlogs / Recorded Failures",
        observed: String(activeBacklogs),
        threshold: `Watch > 0, Attention >= ${backlogAttn}`,
        status: "watch",
        triggered: true,
        sourceType: "recorded_outcome",
        explanation: `${activeBacklogs} unresolved backlog/failure from ${sourceDesc}.`,
      });
      followUpActions.add("Monitor progress on unresolved prior backlog during faculty check-ins.");
    } else {
      indicators.push({
        key: "backlogs_failures",
        name: "Active Backlogs / Recorded Failures",
        observed: "0",
        threshold: `< ${backlogAttn}`,
        status: "within_limit",
        triggered: false,
        sourceType: "recorded_outcome",
        explanation: `No active backlogs recorded in ${sourceDesc}.`,
      });
    }
  }

  // Indicator 4: Multiple Current-Term Subjects Requiring Attention (only triggers at >= 2 to avoid duplicating single-subject issues)
  const subjectsFlagged = provisionalSubjects.filter((s) => s.requiresAttention);
  if (provisionalSubjects.length >= 2 && isValidThreshold(attAttn) && isValidThreshold(intAttn)) {
    if (subjectsFlagged.length >= 2) {
      hasAttention = true;
      indicators.push({
        key: "multi_subject_attention",
        name: "Multiple Subjects Below Threshold",
        observed: `${subjectsFlagged.length} of ${provisionalSubjects.length} offerings`,
        threshold: "Attention >= 2 offerings",
        status: "attention",
        triggered: true,
        sourceType: "calculated_provisional",
        explanation: `Below-threshold attendance or internal marks appear across ${subjectsFlagged.map((s) => s.subjectCode).join(", ")}.`,
      });
      followUpActions.add("Coordinate a joint review across affected subject instructors.");
    } else {
      indicators.push({
        key: "multi_subject_attention",
        name: "Multiple Subjects Below Threshold",
        observed: `${subjectsFlagged.length} of ${provisionalSubjects.length} offerings`,
        threshold: "Attention >= 2 offerings",
        status: "within_limit",
        triggered: false,
        sourceType: "calculated_provisional",
        explanation: "Fewer than two current-term offerings are currently below configured thresholds.",
      });
    }
  }

  if (pendingAssessmentsCount > 0 && internalPct !== null) {
    missingDataNotes.push(
      `${pendingAssessmentsCount} assessment component attempt(s) remain pending grading or unrecorded (excluded from internal average).`
    );
    followUpActions.add("Review pending assessments to complete the student's current-term picture.");
  }

  for (const ps of provisionalSubjects) {
    if (ps.hasZeroConducted) {
      missingDataNotes.push(
        `${ps.offeringCode} (${ps.subjectCode}) has an attendance snapshot with 0 classes conducted (excluded from attendance %).`
      );
    }
  }

  if (recordedOutcomes.length === 0) {
    missingDataNotes.push(
      "No final subject outcomes are recorded yet for this student; missing outcomes are not treated as failures."
    );
  }

  if (followUpActions.size === 0) {
    followUpActions.add("Continue standard academic monitoring during the semester.");
  }

  // Final category rules:
  // - Never hide triggered risk behind Insufficient Data.
  // - Never label Insufficient Data or missing config as Normal.
  let level: AlertLevel;
  if (hasAttention) {
    level = "Attention";
  } else if (hasWatch) {
    level = "Watch";
  } else if (hasMissingCoreMetric || evaluableCoreCount === 0 || hasConfigGap) {
    level = "Insufficient Data";
  } else {
    level = "Normal";
  }

  const triggeredIndicators = indicators.filter((i) => i.triggered);
  const keyReasons =
    triggeredIndicators.length > 0
      ? triggeredIndicators.map((i) => `${i.name}: ${i.observed}`)
      : level === "Insufficient Data"
      ? [
          hasConfigGap
            ? "Required threshold configuration unavailable"
            : "Insufficient valid attendance or assessment records",
        ]
      : ["All evaluated rules within configured limits"];

  return {
    student,
    semesterLabel,
    level,
    indicators,
    triggeredCount: triggeredIndicators.length,
    keyReasons,
    attendancePct,
    internalPct,
    activeBacklogs,
    pendingAssessmentsCount,
    enrolledSubjectCodes: Array.from(subjectCodeSet).sort(),
    provisionalSubjects,
    recordedOutcomes,
    missingDataNotes,
    followUpActions: Array.from(followUpActions),
  };
}

export function assessCohortRisk(
  dataset: DemoDataset,
  config: Partial<DemoAcademicConfig> | null | undefined
): CohortRiskSummary {
  const assessments = dataset.students.map((student) =>
    assessStudentRisk(dataset, config, student)
  );
  const normalCount = assessments.filter((a) => a.level === "Normal").length;
  const watchCount = assessments.filter((a) => a.level === "Watch").length;
  const attentionCount = assessments.filter((a) => a.level === "Attention").length;
  const insufficientDataCount = assessments.filter((a) => a.level === "Insufficient Data").length;

  return {
    assessments,
    totalStudents: assessments.length,
    normalCount,
    watchCount,
    attentionCount,
    insufficientDataCount,
    distribution: [
      { level: "Normal", count: normalCount, color: "#059669" },
      { level: "Watch", count: watchCount, color: "#D97706" },
      { level: "Attention", count: attentionCount, color: "#DC2626" },
      { level: "Insufficient Data", count: insufficientDataCount, color: "#64748B" },
    ],
  };
}

