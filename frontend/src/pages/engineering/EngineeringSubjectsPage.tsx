import { Fragment, useMemo, useState, type FormEvent } from "react";
import { ChevronDown, ChevronRight, Pencil, Plus, Search, X } from "lucide-react";
import { useDemo } from "../../demo/DemoContext";
import type {
  ComponentCategory,
  DemoAssessmentComponent,
  DemoSubject,
  SubjectType,
} from "../../demo/demoData";

const SUBJECT_TYPES: SubjectType[] = ["theory", "laboratory", "hybrid"];
const COMPONENT_CATEGORIES: ComponentCategory[] = [
  "internal_exam",
  "assignment",
  "quiz",
  "lab",
  "external_exam",
];

export function EngineeringSubjectsPage() {
  const { config, dataset, addSubject, updateSubject, addOffering, upsertComponent } = useDemo();
  const [search, setSearch] = useState("");
  const [semesterFilter, setSemesterFilter] = useState("all");
  const [typeFilter, setTypeFilter] = useState("all");
  const [expandedCode, setExpandedCode] = useState<string | null>(null);

  // Subject modal
  const [subjectModalOpen, setSubjectModalOpen] = useState(false);
  const [editingSubjectCode, setEditingSubjectCode] = useState<string | null>(null);
  const [subjectError, setSubjectError] = useState<string | null>(null);
  const [subjectForm, setSubjectForm] = useState<DemoSubject>({
    subjectCode: "",
    subjectName: "",
    departmentCode: "DEPT_A",
    subjectType: "theory",
    credits: 3,
    isCreditBearing: true,
  });

  // Offering modal (distinct from subject catalog definition!)
  const [offeringModalOpen, setOfferingModalOpen] = useState(false);
  const [offeringSubjectCode, setOfferingSubjectCode] = useState("");
  const [offeringError, setOfferingError] = useState<string | null>(null);
  const [offeringForm, setOfferingForm] = useState({
    offeringCode: "",
    semesterId: dataset.semesters[dataset.semesters.length - 1]?.semesterId ?? "SEM_1",
    sectionCode: "A",
    internalWeightPct: "",
    externalWeightPct: "",
  });

  // Component modal
  const [compModalOpen, setCompModalOpen] = useState(false);
  const [editingCompKey, setEditingCompKey] = useState<string | null>(null);
  const [compError, setCompError] = useState<string | null>(null);
  const [compForm, setCompForm] = useState<DemoAssessmentComponent>({
    offeringCode: "",
    componentCode: "",
    label: "",
    category: "internal_exam",
    maxScore: 25,
    weightWithinInternalPct: 50,
    isExternalFinal: false,
    scheduledDate: "2026-03-01",
  });

  const semesterMap = useMemo(
    () => new Map(dataset.semesters.map((s) => [s.semesterId, s.label])),
    [dataset.semesters]
  );

  const filteredSubjects = useMemo(() => {
    const q = search.trim().toLowerCase();
    return dataset.subjects.filter((subj) => {
      if (q && !subj.subjectCode.toLowerCase().includes(q) && !subj.subjectName.toLowerCase().includes(q)) {
        return false;
      }
      if (typeFilter !== "all" && subj.subjectType !== typeFilter) return false;
      if (semesterFilter !== "all") {
        const hasOfferingInSem = dataset.offerings.some(
          (o) => o.subjectCode === subj.subjectCode && o.semesterId === semesterFilter
        );
        if (!hasOfferingInSem) return false;
      }
      return true;
    });
  }, [dataset.subjects, dataset.offerings, search, semesterFilter, typeFilter]);

  const openAddSubject = () => {
    setEditingSubjectCode(null);
    setSubjectError(null);
    setSubjectForm({
      subjectCode: "",
      subjectName: "",
      departmentCode: "DEPT_A",
      subjectType: "theory",
      credits: 3,
      isCreditBearing: true,
    });
    setSubjectModalOpen(true);
  };

  const openEditSubject = (subj: DemoSubject) => {
    setEditingSubjectCode(subj.subjectCode);
    setSubjectError(null);
    setSubjectForm({ ...subj });
    setSubjectModalOpen(true);
  };

  const handleSubjectSubmit = (e: FormEvent) => {
    e.preventDefault();
    setSubjectError(null);
    const res = editingSubjectCode
      ? updateSubject(editingSubjectCode, {
          subjectName: subjectForm.subjectName,
          departmentCode: subjectForm.departmentCode,
          subjectType: subjectForm.subjectType,
          credits: Number(subjectForm.credits),
          isCreditBearing: subjectForm.isCreditBearing,
        })
      : addSubject({
          ...subjectForm,
          credits: Number(subjectForm.credits),
        });
    if (!res.ok) {
      setSubjectError(res.error ?? "Unable to save subject.");
      return;
    }
    setSubjectModalOpen(false);
  };

  const openAddOffering = (subjectCode: string) => {
    setOfferingSubjectCode(subjectCode);
    setOfferingError(null);
    setOfferingForm({
      offeringCode: "",
      semesterId: dataset.semesters[dataset.semesters.length - 1]?.semesterId ?? "SEM_1",
      sectionCode: "A",
      internalWeightPct: "",
      externalWeightPct: "",
    });
    setOfferingModalOpen(true);
  };

  const handleOfferingSubmit = (e: FormEvent) => {
    e.preventDefault();
    setOfferingError(null);
    const intRaw = offeringForm.internalWeightPct.trim();
    const extRaw = offeringForm.externalWeightPct.trim();
    const res = addOffering({
      offeringCode: offeringForm.offeringCode,
      subjectCode: offeringSubjectCode,
      semesterId: offeringForm.semesterId,
      sectionCode: offeringForm.sectionCode,
      internalWeightPct: intRaw !== "" ? Number(intRaw) : undefined,
      externalWeightPct: extRaw !== "" ? Number(extRaw) : undefined,
    });
    if (!res.ok) {
      setOfferingError(res.error ?? "Unable to add offering.");
      return;
    }
    setOfferingModalOpen(false);
  };

  const openAddComp = (offeringCode: string) => {
    setEditingCompKey(null);
    setCompError(null);
    setCompForm({
      offeringCode,
      componentCode: "",
      label: "",
      category: "internal_exam",
      maxScore: 20,
      weightWithinInternalPct: 25,
      isExternalFinal: false,
      scheduledDate: "2026-03-15",
    });
    setCompModalOpen(true);
  };

  const openEditComp = (comp: DemoAssessmentComponent) => {
    setEditingCompKey(`${comp.offeringCode}:${comp.componentCode}`);
    setCompError(null);
    setCompForm({ ...comp });
    setCompModalOpen(true);
  };

  const handleCompSubmit = (e: FormEvent) => {
    e.preventDefault();
    setCompError(null);
    const res = upsertComponent({
      ...compForm,
      maxScore: Number(compForm.maxScore),
      weightWithinInternalPct: Number(compForm.weightWithinInternalPct),
    });
    if (!res.ok) {
      setCompError(res.error ?? "Unable to save assessment component.");
      return;
    }
    setCompModalOpen(false);
  };

  return (
    <div className="space-y-5">
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-[#0F2747]">Subjects</h1>
          <p className="text-sm text-slate-600 mt-0.5">
            Subject catalog definitions remain distinct from semester-specific course offerings and assessment components.
          </p>
        </div>
        <button
          type="button"
          onClick={openAddSubject}
          className="inline-flex items-center justify-center gap-1.5 rounded-lg bg-[#0F2747] px-3.5 py-2 text-xs font-medium text-white hover:bg-[#1E3A5F] transition-colors shrink-0"
        >
          <Plus className="h-3.5 w-3.5" />
          Add Subject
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
            placeholder="Search by subject code or name..."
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
          aria-label="Filter by subject type"
          value={typeFilter}
          onChange={(e) => setTypeFilter(e.target.value)}
          className="rounded-md border border-slate-200 bg-white px-3 py-1.5 text-sm text-slate-700 focus:border-blue-500 focus:outline-none"
        >
          <option value="all">All Types</option>
          {SUBJECT_TYPES.map((t) => (
            <option key={t} value={t}>
              {t.charAt(0).toUpperCase() + t.slice(1)}
            </option>
          ))}
        </select>
      </div>

      {/* Subjects & Offerings Table */}
      <div className="rounded-lg border border-slate-200 bg-white overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="bg-slate-50 border-b border-slate-200 text-slate-600">
              <tr>
                <th className="w-9 px-3 py-2.5" />
                <th className="px-4 py-2.5 font-medium">Subject Code</th>
                <th className="px-4 py-2.5 font-medium">Subject Name</th>
                <th className="px-4 py-2.5 font-medium">Type</th>
                <th className="px-4 py-2.5 font-medium">Credits</th>
                <th className="px-4 py-2.5 font-medium">Offerings</th>
                <th className="px-4 py-2.5 font-medium text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {filteredSubjects.length === 0 ? (
                <tr>
                  <td colSpan={7} className="px-5 py-8 text-center text-slate-500">
                    No subjects match the current search and filter criteria.
                  </td>
                </tr>
              ) : (
                filteredSubjects.map((subj) => {
                  const subjOfferings = dataset.offerings.filter((o) => o.subjectCode === subj.subjectCode);
                  const isOpen = expandedCode === subj.subjectCode;
                  return (
                    <Fragment key={subj.subjectCode}>
                      <tr className="hover:bg-slate-50/70">
                        <td className="px-3 py-3">
                          <button
                            type="button"
                            aria-label={isOpen ? "Collapse offerings" : "Expand offerings"}
                            onClick={() => setExpandedCode(isOpen ? null : subj.subjectCode)}
                            className="text-slate-400 hover:text-slate-700"
                          >
                            {isOpen ? <ChevronDown className="h-4 w-4" /> : <ChevronRight className="h-4 w-4" />}
                          </button>
                        </td>
                        <td className="px-4 py-3 font-mono text-[11px] font-medium text-slate-900 whitespace-nowrap">
                          {subj.subjectCode}
                        </td>
                        <td className="px-4 py-3 text-slate-800 font-medium">{subj.subjectName}</td>
                        <td className="px-4 py-3 capitalize text-slate-700 whitespace-nowrap">
                          {subj.subjectType}
                        </td>
                        <td className="px-4 py-3 tabular-nums text-slate-700 whitespace-nowrap">
                          {subj.credits} {!subj.isCreditBearing && "(non-credit)"}
                        </td>
                        <td className="px-4 py-3 tabular-nums text-slate-700 whitespace-nowrap">
                          {subjOfferings.length}
                        </td>
                        <td className="px-4 py-3 text-right whitespace-nowrap space-x-2">
                          <button
                            type="button"
                            onClick={() => openAddOffering(subj.subjectCode)}
                            className="inline-flex items-center gap-1 rounded border border-slate-200 bg-white px-2.5 py-1 text-[11px] font-medium text-slate-700 hover:bg-slate-50"
                          >
                            <Plus className="h-3 w-3" />
                            Offering
                          </button>
                          <button
                            type="button"
                            onClick={() => openEditSubject(subj)}
                            className="inline-flex items-center gap-1 rounded border border-slate-200 bg-white px-2.5 py-1 text-[11px] font-medium text-slate-700 hover:bg-slate-50"
                          >
                            <Pencil className="h-3 w-3" />
                            Edit
                          </button>
                        </td>
                      </tr>
                      {isOpen && (
                        <tr className="bg-slate-50/70">
                          <td colSpan={7} className="px-6 py-4 space-y-3">
                            {subjOfferings.length === 0 ? (
                              <div className="text-xs text-slate-500">
                                No semester offerings configured for this subject yet. Click <span className="font-medium">+ Offering</span> to create one.
                              </div>
                            ) : (
                              subjOfferings.map((off) => {
                                const comps = dataset.components.filter((c) => c.offeringCode === off.offeringCode);
                                const internalWeightSum = comps
                                  .filter((c) => !c.isExternalFinal)
                                  .reduce((acc, c) => acc + c.weightWithinInternalPct, 0);
                                const effIntW = off.internalWeightPct ?? config.internalWeightPct;
                                const effExtW = off.externalWeightPct ?? config.externalWeightPct;
                                return (
                                  <div key={off.offeringCode} className="rounded-md border border-slate-200 bg-white overflow-hidden">
                                    <div className="px-4 py-2.5 border-b border-slate-100 flex flex-wrap items-center justify-between gap-2">
                                      <div className="text-xs text-slate-700">
                                        <span className="font-mono font-semibold text-[#0F2747]">{off.offeringCode}</span>
                                        {" · "}
                                        {semesterMap.get(off.semesterId) ?? off.semesterId}
                                        {" · Section "}
                                        {off.sectionCode}
                                        {" · Weights: "}
                                        {effIntW}% internal / {effExtW}% external
                                      </div>
                                      <button
                                        type="button"
                                        onClick={() => openAddComp(off.offeringCode)}
                                        className="inline-flex items-center gap-1 rounded border border-slate-200 px-2 py-1 text-[11px] font-medium text-slate-700 hover:bg-slate-50"
                                      >
                                        <Plus className="h-3 w-3" />
                                        Component
                                      </button>
                                    </div>
                                    {comps.length === 0 ? (
                                      <div className="px-4 py-3 text-xs text-slate-500">
                                        No assessment components configured for this offering.
                                      </div>
                                    ) : (
                                      <div className="overflow-x-auto">
                                        <table className="w-full text-left text-[11px]">
                                          <thead className="bg-slate-50 text-slate-500 border-b border-slate-100">
                                            <tr>
                                              <th className="px-4 py-1.5 font-medium">Code</th>
                                              <th className="px-3 py-1.5 font-medium">Label</th>
                                              <th className="px-3 py-1.5 font-medium">Category</th>
                                              <th className="px-3 py-1.5 font-medium">Max Marks</th>
                                              <th className="px-3 py-1.5 font-medium">Internal Weight %</th>
                                              <th className="px-3 py-1.5 font-medium">Scheduled</th>
                                              <th className="px-4 py-1.5 font-medium text-right">Edit</th>
                                            </tr>
                                          </thead>
                                          <tbody className="divide-y divide-slate-100">
                                            {comps.map((c) => (
                                              <tr key={`${c.offeringCode}:${c.componentCode}`}>
                                                <td className="px-4 py-2 font-mono text-slate-800">{c.componentCode}</td>
                                                <td className="px-3 py-2 text-slate-700">{c.label}</td>
                                                <td className="px-3 py-2 capitalize text-slate-600">{c.category.replace(/_/g, " ")}</td>
                                                <td className="px-3 py-2 tabular-nums text-slate-700">{c.maxScore}</td>
                                                <td className="px-3 py-2 tabular-nums text-slate-700">{c.weightWithinInternalPct}%</td>
                                                <td className="px-3 py-2 font-mono text-slate-600">{c.scheduledDate}</td>
                                                <td className="px-4 py-2 text-right">
                                                  <button
                                                    type="button"
                                                    onClick={() => openEditComp(c)}
                                                    className="text-blue-700 hover:underline font-medium"
                                                  >
                                                    Edit
                                                  </button>
                                                </td>
                                              </tr>
                                            ))}
                                          </tbody>
                                        </table>
                                        <div className="px-4 py-1.5 bg-slate-50 border-t border-slate-100 text-[11px] text-slate-600">
                                          Internal component weight sum:{" "}
                                          <span className={Math.abs(internalWeightSum - 100) <= 0.01 ? "font-semibold text-emerald-700" : "font-semibold text-amber-700"}>
                                            {internalWeightSum}%
                                          </span>
                                          {Math.abs(internalWeightSum - 100) > 0.01 && " (expected 100% when complete)"}
                                        </div>
                                      </div>
                                    )}
                                  </div>
                                );
                              })
                            )}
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

      {/* Add / Edit Subject Modal */}
      {subjectModalOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/40 p-4">
          <form onSubmit={handleSubjectSubmit} className="w-full max-w-md rounded-lg border border-slate-200 bg-white p-5 space-y-4">
            <div className="flex items-center justify-between border-b border-slate-100 pb-3">
              <h2 className="text-sm font-semibold text-[#0F2747]">
                {editingSubjectCode ? `Edit Subject (${editingSubjectCode})` : "Add Subject"}
              </h2>
              <button type="button" onClick={() => setSubjectModalOpen(false)} className="text-slate-400 hover:text-slate-700">
                <X className="h-4 w-4" />
              </button>
            </div>
            {subjectError && <div className="rounded-md border border-red-200 bg-red-50 px-3 py-2 text-xs text-red-800">{subjectError}</div>}
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 text-xs">
              <label className="space-y-1">
                <span className="font-medium text-slate-700">Subject Code *</span>
                <input type="text" required disabled={Boolean(editingSubjectCode)} value={subjectForm.subjectCode} onChange={(e) => setSubjectForm((f) => ({ ...f, subjectCode: e.target.value }))} placeholder="CS_201" className="w-full rounded-md border border-slate-200 px-3 py-1.5 font-mono text-xs disabled:bg-slate-50" />
              </label>
              <label className="space-y-1">
                <span className="font-medium text-slate-700">Department Code *</span>
                <input type="text" required value={subjectForm.departmentCode} onChange={(e) => setSubjectForm((f) => ({ ...f, departmentCode: e.target.value }))} className="w-full rounded-md border border-slate-200 px-3 py-1.5 text-xs" />
              </label>
              <label className="sm:col-span-2 space-y-1">
                <span className="font-medium text-slate-700">Subject Name *</span>
                <input type="text" required value={subjectForm.subjectName} onChange={(e) => setSubjectForm((f) => ({ ...f, subjectName: e.target.value }))} className="w-full rounded-md border border-slate-200 px-3 py-1.5 text-xs" />
              </label>
              <label className="space-y-1">
                <span className="font-medium text-slate-700">Subject Type</span>
                <select value={subjectForm.subjectType} onChange={(e) => setSubjectForm((f) => ({ ...f, subjectType: e.target.value as SubjectType }))} className="w-full rounded-md border border-slate-200 bg-white px-2.5 py-1.5 text-xs">
                  {SUBJECT_TYPES.map((t) => <option key={t} value={t}>{t.charAt(0).toUpperCase() + t.slice(1)}</option>)}
                </select>
              </label>
              <label className="space-y-1">
                <span className="font-medium text-slate-700">Credits *</span>
                <input type="number" step="0.5" min="0" required value={subjectForm.credits} onChange={(e) => setSubjectForm((f) => ({ ...f, credits: Number(e.target.value) }))} className="w-full rounded-md border border-slate-200 px-3 py-1.5 text-xs" />
              </label>
              <label className="sm:col-span-2 inline-flex items-center gap-2 text-slate-700">
                <input type="checkbox" checked={subjectForm.isCreditBearing} onChange={(e) => setSubjectForm((f) => ({ ...f, isCreditBearing: e.target.checked }))} />
                Count toward SGPA / credit calculations
              </label>
            </div>
            <div className="flex justify-end gap-2 pt-2 border-t border-slate-100">
              <button type="button" onClick={() => setSubjectModalOpen(false)} className="rounded-md border border-slate-200 px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50">Cancel</button>
              <button type="submit" className="rounded-md bg-[#0F2747] px-3.5 py-1.5 text-xs font-medium text-white hover:bg-[#1E3A5F]">Save</button>
            </div>
          </form>
        </div>
      )}

      {/* Add Offering Modal */}
      {offeringModalOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/40 p-4">
          <form onSubmit={handleOfferingSubmit} className="w-full max-w-md rounded-lg border border-slate-200 bg-white p-5 space-y-4">
            <div className="flex items-center justify-between border-b border-slate-100 pb-3">
              <h2 className="text-sm font-semibold text-[#0F2747]">Add Course Offering ({offeringSubjectCode})</h2>
              <button type="button" onClick={() => setOfferingModalOpen(false)} className="text-slate-400 hover:text-slate-700"><X className="h-4 w-4" /></button>
            </div>
            {offeringError && <div className="rounded-md border border-red-200 bg-red-50 px-3 py-2 text-xs text-red-800">{offeringError}</div>}
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 text-xs">
              <label className="sm:col-span-2 space-y-1">
                <span className="font-medium text-slate-700">Offering Code *</span>
                <input type="text" required value={offeringForm.offeringCode} onChange={(e) => setOfferingForm((f) => ({ ...f, offeringCode: e.target.value }))} placeholder="OFF_S2_CS201" className="w-full rounded-md border border-slate-200 px-3 py-1.5 font-mono text-xs" />
              </label>
              <label className="space-y-1">
                <span className="font-medium text-slate-700">Semester</span>
                <select value={offeringForm.semesterId} onChange={(e) => setOfferingForm((f) => ({ ...f, semesterId: e.target.value }))} className="w-full rounded-md border border-slate-200 bg-white px-2.5 py-1.5 text-xs">
                  {dataset.semesters.map((s) => <option key={s.semesterId} value={s.semesterId}>{s.label}</option>)}
                </select>
              </label>
              <label className="space-y-1">
                <span className="font-medium text-slate-700">Section</span>
                <input type="text" value={offeringForm.sectionCode} onChange={(e) => setOfferingForm((f) => ({ ...f, sectionCode: e.target.value }))} className="w-full rounded-md border border-slate-200 px-3 py-1.5 text-xs" />
              </label>
              <label className="space-y-1">
                <span className="font-medium text-slate-700">Internal Weight % (optional)</span>
                <input type="number" min="0" max="100" value={offeringForm.internalWeightPct} onChange={(e) => setOfferingForm((f) => ({ ...f, internalWeightPct: e.target.value }))} placeholder={String(config.internalWeightPct)} className="w-full rounded-md border border-slate-200 px-3 py-1.5 text-xs" />
              </label>
              <label className="space-y-1">
                <span className="font-medium text-slate-700">External Weight % (optional)</span>
                <input type="number" min="0" max="100" value={offeringForm.externalWeightPct} onChange={(e) => setOfferingForm((f) => ({ ...f, externalWeightPct: e.target.value }))} placeholder={String(config.externalWeightPct)} className="w-full rounded-md border border-slate-200 px-3 py-1.5 text-xs" />
              </label>
            </div>
            <div className="flex justify-end gap-2 pt-2 border-t border-slate-100">
              <button type="button" onClick={() => setOfferingModalOpen(false)} className="rounded-md border border-slate-200 px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50">Cancel</button>
              <button type="submit" className="rounded-md bg-[#0F2747] px-3.5 py-1.5 text-xs font-medium text-white hover:bg-[#1E3A5F]">Add Offering</button>
            </div>
          </form>
        </div>
      )}

      {/* Add / Edit Assessment Component Modal */}
      {compModalOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/40 p-4">
          <form onSubmit={handleCompSubmit} className="w-full max-w-md rounded-lg border border-slate-200 bg-white p-5 space-y-4">
            <div className="flex items-center justify-between border-b border-slate-100 pb-3">
              <h2 className="text-sm font-semibold text-[#0F2747]">
                {editingCompKey ? `Edit Component (${editingCompKey})` : `Add Component (${compForm.offeringCode})`}
              </h2>
              <button type="button" onClick={() => setCompModalOpen(false)} className="text-slate-400 hover:text-slate-700"><X className="h-4 w-4" /></button>
            </div>
            {compError && <div className="rounded-md border border-red-200 bg-red-50 px-3 py-2 text-xs text-red-800">{compError}</div>}
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 text-xs">
              <label className="space-y-1">
                <span className="font-medium text-slate-700">Component Code *</span>
                <input type="text" required disabled={Boolean(editingCompKey)} value={compForm.componentCode} onChange={(e) => setCompForm((f) => ({ ...f, componentCode: e.target.value }))} placeholder="IA2" className="w-full rounded-md border border-slate-200 px-3 py-1.5 font-mono text-xs disabled:bg-slate-50" />
              </label>
              <label className="space-y-1">
                <span className="font-medium text-slate-700">Category</span>
                <select value={compForm.category} onChange={(e) => setCompForm((f) => ({ ...f, category: e.target.value as ComponentCategory }))} className="w-full rounded-md border border-slate-200 bg-white px-2.5 py-1.5 text-xs">
                  {COMPONENT_CATEGORIES.map((c) => <option key={c} value={c}>{c.replace(/_/g, " ")}</option>)}
                </select>
              </label>
              <label className="sm:col-span-2 space-y-1">
                <span className="font-medium text-slate-700">Label *</span>
                <input type="text" required value={compForm.label} onChange={(e) => setCompForm((f) => ({ ...f, label: e.target.value }))} className="w-full rounded-md border border-slate-200 px-3 py-1.5 text-xs" />
              </label>
              <label className="space-y-1">
                <span className="font-medium text-slate-700">Max Marks *</span>
                <input type="number" step="0.5" min="0.5" required value={compForm.maxScore} onChange={(e) => setCompForm((f) => ({ ...f, maxScore: Number(e.target.value) }))} className="w-full rounded-md border border-slate-200 px-3 py-1.5 text-xs" />
              </label>
              <label className="space-y-1">
                <span className="font-medium text-slate-700">Internal Weight % *</span>
                <input type="number" step="1" min="0" max="100" required value={compForm.weightWithinInternalPct} onChange={(e) => setCompForm((f) => ({ ...f, weightWithinInternalPct: Number(e.target.value) }))} className="w-full rounded-md border border-slate-200 px-3 py-1.5 text-xs" />
              </label>
              <label className="space-y-1">
                <span className="font-medium text-slate-700">Scheduled Date</span>
                <input type="date" value={compForm.scheduledDate} onChange={(e) => setCompForm((f) => ({ ...f, scheduledDate: e.target.value }))} className="w-full rounded-md border border-slate-200 px-3 py-1.5 text-xs" />
              </label>
              <label className="inline-flex items-center gap-2 self-end pb-1.5 text-slate-700">
                <input type="checkbox" checked={compForm.isExternalFinal} onChange={(e) => setCompForm((f) => ({ ...f, isExternalFinal: e.target.checked, weightWithinInternalPct: e.target.checked ? 0 : f.weightWithinInternalPct }))} />
                External final exam
              </label>
            </div>
            <div className="flex justify-end gap-2 pt-2 border-t border-slate-100">
              <button type="button" onClick={() => setCompModalOpen(false)} className="rounded-md border border-slate-200 px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50">Cancel</button>
              <button type="submit" className="rounded-md bg-[#0F2747] px-3.5 py-1.5 text-xs font-medium text-white hover:bg-[#1E3A5F]">Save</button>
            </div>
          </form>
        </div>
      )}
    </div>
  );
}
