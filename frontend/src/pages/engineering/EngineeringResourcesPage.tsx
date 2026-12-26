import { useMemo, useState } from "react";
import { BookOpen, Info } from "lucide-react";
import { useDemo } from "../../demo/DemoContext";
import {
  DEMO_RESOURCE_CATALOGUE,
  filterResourceCatalogue,
  findMatchingLearningResources,
  type ResourceDifficulty,
  type ResourceType,
} from "../../demo/demoResources";
import type { AlertLevel, RiskDataSourceType } from "../../demo/demoCalculations";

const LEVEL_BADGE: Record<AlertLevel, string> = {
  Normal: "border-emerald-200 bg-emerald-50 text-emerald-800",
  Watch: "border-amber-200 bg-amber-50 text-amber-800",
  Attention: "border-red-200 bg-red-50 text-red-800",
  "Insufficient Data": "border-slate-200 bg-slate-100 text-slate-700",
};

const SOURCE_BADGE: Record<RiskDataSourceType, { label: string; className: string }> = {
  recorded_outcome: {
    label: "Recorded Outcome",
    className: "border-indigo-200 bg-indigo-50 text-indigo-800",
  },
  calculated_provisional: {
    label: "Provisional Calculation",
    className: "border-blue-200 bg-blue-50 text-blue-800",
  },
  missing_info: {
    label: "Missing / Unavailable",
    className: "border-slate-200 bg-slate-100 text-slate-700",
  },
};

const RESOURCE_TYPES: ResourceType[] = [
  "Revision Guide",
  "Practice Set",
  "Lab Walkthrough",
  "Backlog Plan",
  "Attendance Plan",
];

const DIFFICULTIES: ResourceDifficulty[] = ["Foundational", "Intermediate", "Extension"];

export function EngineeringResourcesPage() {
  const { config, dataset } = useDemo();

  const [selectedStudentId, setSelectedStudentId] = useState<string>(
    () => dataset.students[0]?.anonymousStudentId ?? ""
  );
  const [subjectFilter, setSubjectFilter] = useState<string>("all");
  const [topicFilter, setTopicFilter] = useState<string>("all");
  const [typeFilter, setTypeFilter] = useState<string>("all");
  const [difficultyFilter, setDifficultyFilter] = useState<string>("all");

  const availableTopics = useMemo(() => {
    const set = new Set<string>();
    for (const r of DEMO_RESOURCE_CATALOGUE) {
      if (r.topic) set.add(r.topic);
    }
    return Array.from(set).sort();
  }, []);

  const filteredCatalogue = useMemo(
    () =>
      filterResourceCatalogue(DEMO_RESOURCE_CATALOGUE, {
        subjectCode: subjectFilter,
        topic: topicFilter,
        resourceType: typeFilter,
        difficulty: difficultyFilter,
      }),
    [subjectFilter, topicFilter, typeFilter, difficultyFilter]
  );

  const selectedStudent = useMemo(
    () => dataset.students.find((s) => s.anonymousStudentId === selectedStudentId) ?? null,
    [dataset.students, selectedStudentId]
  );

  const recommendationResult = useMemo(
    () =>
      selectedStudent
        ? findMatchingLearningResources(dataset, config, selectedStudent, DEMO_RESOURCE_CATALOGUE)
        : null,
    [dataset, config, selectedStudent]
  );

  const subjectLabelMap = useMemo(
    () => new Map(dataset.subjects.map((s) => [s.subjectCode, `${s.subjectCode} — ${s.subjectName}`])),
    [dataset.subjects]
  );

  const hasCatalogueFilters =
    subjectFilter !== "all" ||
    topicFilter !== "all" ||
    typeFilter !== "all" ||
    difficultyFilter !== "all";

  return (
    <div className="space-y-6">
      {/* Header */}
      <div>
        <h1 className="text-2xl font-semibold tracking-tight text-[#0F2747]">
          Learning Resources
        </h1>
        <p className="text-sm text-slate-600 mt-0.5">
          Rule-based study support matched to subject-level demonstration evidence and a read-only illustrative resource catalogue.
        </p>
      </div>

      {/* Disclosure */}
      <div className="rounded-lg border border-blue-200 bg-blue-50/60 px-4 py-3 flex items-start gap-2.5 text-xs text-blue-900">
        <Info className="h-4 w-4 text-blue-700 shrink-0 mt-0.5" />
        <p>
          <strong>Illustrative Demonstration Catalogue (Read-Only):</strong> Resource entries do not include external URLs and have not been verified for a specific institution. Suggestions are rule-based starting points for faculty review, not validated recommendations and not guarantees of improved academic performance.
        </p>
      </div>

      {/* Section A: Student-Focused Recommendations */}
      <div className="rounded-lg border border-slate-200 bg-white overflow-hidden">
        <div className="px-5 py-4 border-b border-slate-200 flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
          <div>
            <h2 className="text-sm font-semibold text-[#0F2747]">
              Student-Focused Resource Suggestions
            </h2>
            <p className="text-xs text-slate-500 mt-0.5">
              Select a student to inspect rule-based suggestions grounded in recorded failures and provisional subject-level metrics.
            </p>
          </div>
          <label className="flex items-center gap-2 text-xs shrink-0">
            <span className="font-medium text-slate-700">Student:</span>
            <select
              aria-label="Select student for resource suggestions"
              value={selectedStudentId}
              onChange={(e) => setSelectedStudentId(e.target.value)}
              disabled={dataset.students.length === 0}
              className="rounded-md border border-slate-200 bg-white px-3 py-1.5 text-xs text-slate-800 focus:border-blue-500 focus:outline-none disabled:bg-slate-50"
            >
              {dataset.students.length === 0 ? (
                <option value="">No students available</option>
              ) : (
                dataset.students.map((s) => (
                  <option key={s.anonymousStudentId} value={s.anonymousStudentId}>
                    {s.anonymousStudentId}
                  </option>
                ))
              )}
            </select>
          </label>
        </div>

        <div className="p-5 space-y-4">
          {!recommendationResult ? (
            <div className="rounded-md border border-dashed border-slate-200 px-4 py-8 text-center text-xs text-slate-500">
              No student is currently selected or available in the demonstration dataset.
            </div>
          ) : (
            <>
              <div className="flex flex-wrap items-center gap-2 text-xs">
                <span className="font-mono font-semibold text-[#0F2747]">
                  {recommendationResult.student.anonymousStudentId}
                </span>
                <span className={`inline-flex rounded-full border px-2 py-0.5 text-[11px] font-medium ${LEVEL_BADGE[recommendationResult.assessment.level]}`}>
                  {recommendationResult.assessment.level}
                </span>
                <span className="text-slate-500">
                  {recommendationResult.assessment.semesterLabel} · {recommendationResult.recommendations.length} matched resource{recommendationResult.recommendations.length === 1 ? "" : "s"}
                </span>
              </div>

              {recommendationResult.recommendations.length === 0 ? (
                <div className="rounded-md border border-slate-200 bg-slate-50 px-4 py-5 text-xs text-slate-600">
                  No subject-level or attendance-based resource rules were triggered for this student based on available records.
                </div>
              ) : (
                <div className="overflow-x-auto rounded-md border border-slate-200">
                  <table className="w-full text-left text-xs">
                    <thead className="bg-slate-50 border-b border-slate-200 text-slate-600">
                      <tr>
                        <th className="px-3 py-2 font-medium">Student ID</th>
                        <th className="px-3 py-2 font-medium">Related Subject</th>
                        <th className="px-3 py-2 font-medium">Resource Title</th>
                        <th className="px-3 py-2 font-medium">Source Evidence</th>
                        <th className="px-3 py-2 font-medium">Why Suggested &amp; Academic Evidence</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100">
                      {recommendationResult.recommendations.map((rec, idx) => {
                        const badge = SOURCE_BADGE[rec.sourceType];
                        return (
                          <tr key={`${rec.resource.resourceId}-${idx}`} className="align-top">
                            <td className="px-3 py-2.5 font-mono text-[11px] text-slate-800 whitespace-nowrap">
                              {rec.studentId}
                            </td>
                            <td className="px-3 py-2.5 text-slate-700 whitespace-nowrap">
                              {rec.relatedSubjectLabel}
                            </td>
                            <td className="px-3 py-2.5 font-medium text-slate-900">
                              {rec.resource.title}
                              <div className="text-[10px] font-normal text-slate-500 mt-0.5">
                                {rec.resource.resourceType} · {rec.resource.difficulty}
                              </div>
                            </td>
                            <td className="px-3 py-2.5 whitespace-nowrap">
                              <span className={`inline-flex rounded border px-1.5 py-0.5 text-[10px] font-medium ${badge.className}`}>
                                {badge.label}
                              </span>
                            </td>
                            <td className="px-3 py-2.5 space-y-0.5 text-slate-700">
                              <div>{rec.reason}</div>
                              <div className="text-[11px] text-slate-500">{rec.evidenceSummary}</div>
                            </td>
                          </tr>
                        );
                      })}
                    </tbody>
                  </table>
                </div>
              )}

              {/* General follow-up suggestions from FD-1 helper */}
              {recommendationResult.generalFollowUpSuggestions.length > 0 && (
                <div className="rounded-md border border-slate-200 bg-slate-50/70 p-4 space-y-2 text-xs">
                  <div className="font-semibold text-[#0F2747]">General Academic Follow-Up Notes</div>
                  <ul className="space-y-1.5 text-slate-700">
                    {recommendationResult.generalFollowUpSuggestions.map((s) => (
                      <li key={s.title}>
                        <span className="font-medium text-slate-900">{s.title}:</span> {s.description}{" "}
                        <span className="text-slate-500">({s.triggerReason})</span>
                      </li>
                    ))}
                  </ul>
                </div>
              )}

              <ul className="list-disc pl-4 space-y-1 text-[11px] text-slate-500">
                {recommendationResult.limitations.map((lim, idx) => (
                  <li key={idx}>{lim}</li>
                ))}
              </ul>
            </>
          )}
        </div>
      </div>

      {/* Section B: Resource Catalogue */}
      <div className="rounded-lg border border-slate-200 bg-white overflow-hidden">
        <div className="px-5 py-4 border-b border-slate-200 space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <h2 className="text-sm font-semibold text-[#0F2747] flex items-center gap-2">
                <BookOpen className="h-4 w-4 text-[#0F2747]" />
                Resource Catalogue
              </h2>
              <p className="text-xs text-slate-500 mt-0.5">
                Read-only illustrative catalogue ({filteredCatalogue.length} of {DEMO_RESOURCE_CATALOGUE.length} items shown). Resource editing requires a dedicated backend resource repository.
              </p>
            </div>
            {hasCatalogueFilters && (
              <button
                type="button"
                onClick={() => {
                  setSubjectFilter("all");
                  setTopicFilter("all");
                  setTypeFilter("all");
                  setDifficultyFilter("all");
                }}
                className="rounded-md border border-slate-200 px-3 py-1 text-xs font-medium text-slate-700 hover:bg-slate-50"
              >
                Clear Filters
              </button>
            )}
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-2.5 text-xs">
            <select
              aria-label="Filter resources by subject"
              value={subjectFilter}
              onChange={(e) => setSubjectFilter(e.target.value)}
              className="rounded-md border border-slate-200 bg-white px-2.5 py-1.5 text-slate-700 focus:border-blue-500 focus:outline-none"
            >
              <option value="all">All Subjects</option>
              <option value="general">General / Cross-Subject</option>
              {dataset.subjects.map((s) => (
                <option key={s.subjectCode} value={s.subjectCode}>
                  {s.subjectCode} — {s.subjectName}
                </option>
              ))}
            </select>
            <select
              aria-label="Filter resources by topic"
              value={topicFilter}
              onChange={(e) => setTopicFilter(e.target.value)}
              className="rounded-md border border-slate-200 bg-white px-2.5 py-1.5 text-slate-700 focus:border-blue-500 focus:outline-none"
            >
              <option value="all">All Topics</option>
              <option value="unspecified">No Specific Topic</option>
              {availableTopics.map((t) => (
                <option key={t} value={t}>
                  {t}
                </option>
              ))}
            </select>
            <select
              aria-label="Filter resources by type"
              value={typeFilter}
              onChange={(e) => setTypeFilter(e.target.value)}
              className="rounded-md border border-slate-200 bg-white px-2.5 py-1.5 text-slate-700 focus:border-blue-500 focus:outline-none"
            >
              <option value="all">All Resource Types</option>
              {RESOURCE_TYPES.map((rt) => (
                <option key={rt} value={rt}>
                  {rt}
                </option>
              ))}
            </select>
            <select
              aria-label="Filter resources by difficulty"
              value={difficultyFilter}
              onChange={(e) => setDifficultyFilter(e.target.value)}
              className="rounded-md border border-slate-200 bg-white px-2.5 py-1.5 text-slate-700 focus:border-blue-500 focus:outline-none"
            >
              <option value="all">All Difficulty Levels</option>
              {DIFFICULTIES.map((d) => (
                <option key={d} value={d}>
                  {d}
                </option>
              ))}
            </select>
          </div>
        </div>

        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="bg-slate-50 border-b border-slate-200 text-slate-600">
              <tr>
                <th className="px-4 py-2.5 font-medium">Resource Title</th>
                <th className="px-3 py-2.5 font-medium">Subject</th>
                <th className="px-3 py-2.5 font-medium">Topic</th>
                <th className="px-3 py-2.5 font-medium">Type</th>
                <th className="px-3 py-2.5 font-medium">Difficulty</th>
                <th className="px-4 py-2.5 font-medium">Source</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {filteredCatalogue.length === 0 ? (
                <tr>
                  <td colSpan={6} className="px-5 py-8 text-center text-slate-500">
                    No learning resources match the selected filters.
                  </td>
                </tr>
              ) : (
                filteredCatalogue.map((item) => (
                  <tr key={item.resourceId} className="align-top hover:bg-slate-50/60">
                    <td className="px-4 py-3 max-w-[300px]">
                      <div className="font-medium text-slate-900">{item.title}</div>
                      <div className="text-[11px] text-slate-500 mt-0.5">{item.description}</div>
                    </td>
                    <td className="px-3 py-3 text-slate-700 whitespace-nowrap">
                      {item.subjectCode
                        ? subjectLabelMap.get(item.subjectCode) ?? item.subjectCode
                        : "General"}
                    </td>
                    <td className="px-3 py-3 text-slate-600">
                      {item.topic ?? <span className="italic text-slate-400">Not specified</span>}
                    </td>
                    <td className="px-3 py-3 text-slate-700 whitespace-nowrap">{item.resourceType}</td>
                    <td className="px-3 py-3 text-slate-700 whitespace-nowrap">{item.difficulty}</td>
                    <td className="px-4 py-3 text-[11px] text-slate-500">
                      {item.url ? item.url : item.sourceLabel}
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}

