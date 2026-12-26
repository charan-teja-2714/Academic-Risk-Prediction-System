/**
 * Read-only illustrative learning resource catalogue and pure student-matching helper (FD-8).
 *
 * - Contains ZERO external URLs and makes ZERO claims of external verification.
 * - Matches strictly on subject-level evidence (recorded outcomes & provisional calculated metrics)
 *   reusing FD-7 `assessStudentRisk()` and FD-1 `recommendLearningResources()`.
 * - Never invents topic-level mark weaknesses (topic marks do not exist in this dataset).
 */

import {
  assessStudentRisk,
  recommendLearningResources,
  type RiskDataSourceType,
  type StudentRiskAssessment,
} from "./demoCalculations";
import type { DemoAcademicConfig } from "./demoConfig";
import type { DemoDataset, DemoStudent } from "./demoData";

export type ResourceType =
  | "Revision Guide"
  | "Practice Set"
  | "Lab Walkthrough"
  | "Backlog Plan"
  | "Attendance Plan";

export type ResourceDifficulty = "Foundational" | "Intermediate" | "Extension";

export interface LearningResourceItem {
  resourceId: string;
  title: string;
  subjectCode: string | null; // null = cross-subject / general academic support
  topic: string | null; // null = no specific topic metadata available
  resourceType: ResourceType;
  difficulty: ResourceDifficulty;
  description: string;
  sourceLabel: string;
  url: string | null;
}

export interface ResourceRecommendation {
  resource: LearningResourceItem;
  studentId: string;
  relatedSubjectCode: string | null;
  relatedSubjectLabel: string;
  reason: string;
  evidenceSummary: string;
  sourceType: RiskDataSourceType;
}

export interface StudentResourceRecommendationResult {
  student: DemoStudent;
  assessment: StudentRiskAssessment;
  recommendations: ResourceRecommendation[];
  generalFollowUpSuggestions: ReturnType<typeof recommendLearningResources>;
  limitations: string[];
}

export const DEMO_RESOURCE_CATALOGUE: readonly LearningResourceItem[] = [
  {
    resourceId: "RES_DS_01",
    title: "Data Structures Core Concept Revision Pack",
    subjectCode: "CS_101",
    topic: "Linear & Non-Linear Structures",
    resourceType: "Revision Guide",
    difficulty: "Foundational",
    description:
      "Faculty-authored summary sheet covering foundational concepts and worked examples for Data Structures review sessions.",
    sourceLabel: "Illustrative Department Catalogue (no external URL)",
    url: null,
  },
  {
    resourceId: "RES_DS_02",
    title: "Data Structures Backlog Recovery Problem Set",
    subjectCode: "CS_101",
    topic: null,
    resourceType: "Backlog Plan",
    difficulty: "Foundational",
    description:
      "Structured weekly practice milestones designed for students preparing for a supplementary attempt or backlog clearance.",
    sourceLabel: "Illustrative Department Catalogue (no external URL)",
    url: null,
  },
  {
    resourceId: "RES_DB_01",
    title: "Database Systems Guided Query Exercises",
    subjectCode: "CS_102",
    topic: "Relational Modelling & SQL",
    resourceType: "Practice Set",
    difficulty: "Intermediate",
    description:
      "Step-by-step schema design and query practice exercises suitable for assignment and internal assessment preparation.",
    sourceLabel: "Illustrative Department Catalogue (no external URL)",
    url: null,
  },
  {
    resourceId: "RES_CN_01",
    title: "Computer Networks Foundational Review Sheet",
    subjectCode: "CS_103",
    topic: "Addressing & Layering",
    resourceType: "Revision Guide",
    difficulty: "Foundational",
    description:
      "Concise concept checklist and short worked examples aligned with introductory internal assessment review.",
    sourceLabel: "Illustrative Department Catalogue (no external URL)",
    url: null,
  },
  {
    resourceId: "RES_CN_02",
    title: "Computer Networks Timed Practice Quiz Set",
    subjectCode: "CS_103",
    topic: null,
    resourceType: "Practice Set",
    difficulty: "Intermediate",
    description:
      "Optional timed self-check problem set intended for faculty-guided tutorial practice ahead of upcoming assessments.",
    sourceLabel: "Illustrative Department Catalogue (no external URL)",
    url: null,
  },
  {
    resourceId: "RES_LAB_01",
    title: "Programming Laboratory Supervised Walkthrough Guide",
    subjectCode: "CS_104",
    topic: "Practical Implementation",
    resourceType: "Lab Walkthrough",
    difficulty: "Foundational",
    description:
      "Checklist of common lab milestones and peer-review checkpoints for supervised practical evaluation prep.",
    sourceLabel: "Illustrative Department Catalogue (no external URL)",
    url: null,
  },
  {
    resourceId: "RES_GEN_01",
    title: "Weekly Attendance & Study-Schedule Template",
    subjectCode: null,
    topic: null,
    resourceType: "Attendance Plan",
    difficulty: "Foundational",
    description:
      "Non-subject follow-up planning sheet to support faculty mentoring check-ins when attendance falls below configured thresholds.",
    sourceLabel: "Illustrative Department Catalogue (no external URL)",
    url: null,
  },
  {
    resourceId: "RES_GEN_02",
    title: "Optional Extension Reading & Problem Challenges",
    subjectCode: null,
    topic: null,
    resourceType: "Practice Set",
    difficulty: "Extension",
    description:
      "Optional independent challenges for students currently meeting all configured attendance and internal assessment thresholds.",
    sourceLabel: "Illustrative Department Catalogue (no external URL)",
    url: null,
  },
];

export function filterResourceCatalogue(
  catalogue: readonly LearningResourceItem[],
  filters: {
    subjectCode?: string;
    topic?: string;
    resourceType?: string;
    difficulty?: string;
  }
): LearningResourceItem[] {
  return catalogue.filter((item) => {
    if (filters.subjectCode && filters.subjectCode !== "all") {
      if (filters.subjectCode === "general") {
        if (item.subjectCode !== null) return false;
      } else if (item.subjectCode !== filters.subjectCode) {
        return false;
      }
    }
    if (filters.topic && filters.topic !== "all") {
      if (filters.topic === "unspecified") {
        if (item.topic !== null) return false;
      } else if (item.topic !== filters.topic) {
        return false;
      }
    }
    if (filters.resourceType && filters.resourceType !== "all" && item.resourceType !== filters.resourceType) {
      return false;
    }
    if (filters.difficulty && filters.difficulty !== "all" && item.difficulty !== filters.difficulty) {
      return false;
    }
    return true;
  });
}

/**
 * Matches subject-level academic evidence to available catalogue entries.
 * Never fabricates topic weaknesses and never implies guaranteed grade improvement.
 */
export function findMatchingLearningResources(
  dataset: DemoDataset,
  config: DemoAcademicConfig,
  student: DemoStudent,
  catalogue: readonly LearningResourceItem[] = DEMO_RESOURCE_CATALOGUE
): StudentResourceRecommendationResult {
  const assessment = assessStudentRisk(dataset, config, student);
  const limitations: string[] = [
    "Topic-level assessment marks are not recorded in this demonstration; recommendations are matched at subject level only.",
    "Resources are illustrative placeholders without verified external URLs and are not validated AI recommendations.",
  ];

  const recommendations: ResourceRecommendation[] = [];
  const seenKeys = new Set<string>();
  const weakCategories: string[] = [];

  const pushRec = (rec: ResourceRecommendation) => {
    const key = `${rec.resource.resourceId}::${rec.relatedSubjectCode ?? "general"}::${rec.sourceType}`;
    if (seenKeys.has(key)) return;
    seenKeys.add(key);
    recommendations.push(rec);
  };

  const watchIntThreshold = config.alertThresholds?.internalWatchPct;
  const watchAttThreshold = config.alertThresholds?.attendanceWatchPct;

  // 1. Recorded subject outcome failures (historical recorded evidence)
  for (const outcome of assessment.recordedOutcomes) {
    if (outcome.resultStatus !== "fail") continue;
    const matched = catalogue.filter((r) => r.subjectCode === outcome.subjectCode);
    for (const resource of matched) {
      pushRec({
        resource,
        studentId: student.anonymousStudentId,
        relatedSubjectCode: outcome.subjectCode,
        relatedSubjectLabel: `${outcome.subjectCode} — ${outcome.subjectName}`,
        reason: "Matched to a recorded prior subject failure for optional backlog review.",
        evidenceSummary: `Recorded outcome: fail (${outcome.outcomeType.replace(/_/g, " ")}, #${outcome.outcomeAttemptSeq}, ${outcome.outcomeRecordedDate}).`,
        sourceType: "recorded_outcome",
      });
    }
  }

  // 2. Provisional subject-level internal assessment gaps
  for (const ps of assessment.provisionalSubjects) {
    const isIntBelowWatch =
      ps.internalPct !== null &&
      typeof watchIntThreshold === "number" &&
      Number.isFinite(watchIntThreshold) &&
      ps.internalPct < watchIntThreshold;

    if (isIntBelowWatch) {
      const subj = dataset.subjects.find((s) => s.subjectCode === ps.subjectCode);
      if (subj?.subjectType === "laboratory") {
        weakCategories.push("lab");
      }
      const matched = catalogue.filter((r) => r.subjectCode === ps.subjectCode);
      for (const resource of matched) {
        pushRec({
          resource,
          studentId: student.anonymousStudentId,
          relatedSubjectCode: ps.subjectCode,
          relatedSubjectLabel: `${ps.subjectCode} — ${ps.subjectName}`,
          reason: "Provisional internal performance is below the configured watch threshold.",
          evidenceSummary: `Calculated provisional internal: ${ps.internalPct}% (${ps.scoredCount}/${ps.totalInternalCount} scored; watch threshold ${watchIntThreshold}%).`,
          sourceType: "calculated_provisional",
        });
      }
    }
  }

  // 3. Attendance follow-up support (non-content resource, clearly distinct from subject gaps)
  const lowAttIndicator = assessment.indicators.find(
    (i) => i.key === "attendance" && (i.status === "watch" || i.status === "attention")
  );
  if (lowAttIndicator) {
    const attResources = catalogue.filter((r) => r.resourceType === "Attendance Plan");
    for (const resource of attResources) {
      pushRec({
        resource,
        studentId: student.anonymousStudentId,
        relatedSubjectCode: null,
        relatedSubjectLabel: "General Academic Follow-Up",
        reason: "Attendance falls below the configured threshold; intended for mentoring follow-up rather than subject content.",
        evidenceSummary: `Attendance: ${lowAttIndicator.observed} (rule: ${lowAttIndicator.threshold}; watch < ${watchAttThreshold}%).`,
        sourceType: "calculated_provisional",
      });
    }
  }

  // 4. Insufficient data note (do not fabricate subject recommendations)
  if (assessment.level === "Insufficient Data") {
    limitations.push(
      "Student currently has insufficient valid records to identify subject-level performance gaps. Review pending assessments or attendance snapshots first."
    );
  }

  // Reuse FD-1 rule-based follow-up helper (no duplicated logic)
  const generalFollowUpSuggestions = recommendLearningResources(
    {
      level: assessment.level,
      reasons: assessment.keyReasons,
      factors: assessment.indicators.map((i) => ({
        metric: i.name,
        observed: i.observed,
        threshold: i.threshold,
        status:
          i.status === "attention"
            ? "below_threshold"
            : i.status === "watch"
            ? "watch"
            : i.status === "within_limit"
            ? "within_limit"
            : "missing",
        note: i.explanation,
      })),
    },
    weakCategories
  );

  return {
    student,
    assessment,
    recommendations,
    generalFollowUpSuggestions,
    limitations,
  };
}

