/**
 * Institution-neutral configurable academic rule profile (illustrative demonstration defaults).
 *
 * Zero Vignan-specific, JNTU-specific, or hardcoded university regulations.
 * Faculty can adjust these values during a demonstration without modifying source code.
 */

export interface GradeBand {
  label: string;
  minPct: number;
  maxPct: number;
  gradePoint: number;
}

export interface AlertThresholds {
  /** Flag Watch if attendance drops below this percentage. */
  attendanceWatchPct: number;
  /** Flag Attention if attendance drops below this percentage (or eligibility minimum). */
  attendanceAttentionPct: number;
  /** Flag Watch if conducted internal percentage drops below this value. */
  internalWatchPct: number;
  /** Flag Attention if conducted internal percentage drops below this value. */
  internalAttentionPct: number;
  /** Flag Attention when active backlogs meet or exceed this count. */
  backlogAttentionCount: number;
}

export interface DemoAcademicConfig {
  profileLabel: string;
  isIllustrativeDefault: boolean;
  scaleType: "gpa_10" | "gpa_4" | "percentage_100";
  scaleMax: number;
  attendanceEligibilityPct: number;
  internalWeightPct: number;
  externalWeightPct: number;
  defaultComponentPassPct: number;
  defaultInternalMax: number;
  defaultExternalMax: number;
  alertThresholds: AlertThresholds;
  gradeBands: GradeBand[];
}

export const DEFAULT_DEMO_CONFIG: DemoAcademicConfig = {
  profileLabel: "Illustrative Generic Profile (Not Institution-Approved)",
  isIllustrativeDefault: true,
  scaleType: "gpa_10",
  scaleMax: 10,
  attendanceEligibilityPct: 75,
  internalWeightPct: 40,
  externalWeightPct: 60,
  defaultComponentPassPct: 40,
  defaultInternalMax: 40,
  defaultExternalMax: 60,
  alertThresholds: {
    attendanceWatchPct: 80,
    attendanceAttentionPct: 75,
    internalWatchPct: 55,
    internalAttentionPct: 40,
    backlogAttentionCount: 2,
  },
  gradeBands: [
    { label: "O", minPct: 90, maxPct: 100, gradePoint: 10 },
    { label: "A+", minPct: 80, maxPct: 89.99, gradePoint: 9 },
    { label: "A", minPct: 70, maxPct: 79.99, gradePoint: 8 },
    { label: "B+", minPct: 60, maxPct: 69.99, gradePoint: 7 },
    { label: "B", minPct: 50, maxPct: 59.99, gradePoint: 6 },
    { label: "C", minPct: 40, maxPct: 49.99, gradePoint: 5 },
    { label: "F", minPct: 0, maxPct: 39.99, gradePoint: 0 },
  ],
};

