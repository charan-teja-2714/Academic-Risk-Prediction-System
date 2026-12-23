import { AlertTriangle, CheckCircle2, HelpCircle, ShieldAlert, Users } from "lucide-react";

export function AboutModelPage() {
  return (
    <div className="space-y-6 max-w-4xl">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight text-[#0F2747]">
          About the System
        </h1>
        <p className="mt-1 text-sm text-slate-600">
          A plain-language guide to what this academic support portal does, what information it uses, and how to interpret its results responsibly.
        </p>
      </div>

      {/* What it does */}
      <section className="rounded-xl border border-slate-200 bg-white p-6 space-y-2.5">
        <div className="flex items-center gap-2 text-[#0F2747] font-semibold">
          <HelpCircle className="h-5 w-5 text-blue-700" />
          <h2>What This System Does</h2>
        </div>
        <p className="text-sm leading-relaxed text-slate-600">
          This application helps faculty members and students review academic progress at four points during a course: <strong>Day 28, Day 60, Day 90, and Day 120</strong>. You can check one student at a time or upload a class spreadsheet to receive early risk indicators and estimated academic outcomes.
        </p>
      </section>

      {/* What information it considers */}
      <section className="rounded-xl border border-slate-200 bg-white p-6 space-y-3">
        <div className="flex items-center gap-2 text-[#0F2747] font-semibold">
          <Users className="h-5 w-5 text-blue-700" />
          <h2>What Student Information It Considers</h2>
        </div>
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-3 text-sm">
          <div className="rounded-lg border border-slate-200 bg-slate-50 p-4 space-y-1">
            <div className="font-semibold text-[#0F2747]">Student Information</div>
            <p className="text-xs text-slate-600 leading-relaxed">
              Age group, previous attempts, credits enrolled, and optional background details. Your Student ID is used only to label the report.
            </p>
          </div>
          <div className="rounded-lg border border-slate-200 bg-slate-50 p-4 space-y-1">
            <div className="font-semibold text-[#0F2747]">Academic Performance</div>
            <p className="text-xs text-slate-600 leading-relaxed">
              Assignments due, assignments submitted, average score, latest score, and optional timing or grading details up to the chosen checkpoint.
            </p>
          </div>
          <div className="rounded-lg border border-slate-200 bg-slate-50 p-4 space-y-1">
            <div className="font-semibold text-[#0F2747]">Learning Activity</div>
            <p className="text-xs text-slate-600 leading-relaxed">
              Total online course platform activities, active days, and recent activity over the past 14 days. This is <strong>not</strong> classroom attendance.
            </p>
          </div>
        </div>
        <p className="text-xs text-slate-500">
          Optional fields can be left blank when unavailable. However, missing information reduces how complete a record is and can affect prediction quality.
        </p>
      </section>

      {/* What At Risk / Not At Risk mean */}
      <section className="rounded-xl border border-slate-200 bg-white p-6 space-y-3">
        <h2 className="text-base font-semibold text-[#0F2747]">
          Understanding the Results
        </h2>
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
          <div className="rounded-lg border border-red-200 bg-red-50 p-4 space-y-1.5">
            <div className="flex items-center gap-2 font-semibold text-red-800 text-sm">
              <ShieldAlert className="h-4 w-4" />
              At Risk
            </div>
            <p className="text-xs text-red-900 leading-relaxed">
              The student&apos;s current pattern resembles historical cases that later ended in <strong>Fail</strong> or <strong>Withdrawn</strong>. This is an early prompt to check in — not a prediction that the student will fail.
            </p>
          </div>

          <div className="rounded-lg border border-emerald-200 bg-emerald-50 p-4 space-y-1.5">
            <div className="flex items-center gap-2 font-semibold text-emerald-800 text-sm">
              <CheckCircle2 className="h-4 w-4" />
              Not At Risk
            </div>
            <p className="text-xs text-emerald-900 leading-relaxed">
              The student&apos;s current pattern resembles historical cases that later ended in <strong>Pass</strong> or <strong>Distinction</strong>. Continued encouragement and regular feedback remain important.
            </p>
          </div>
        </div>
        <p className="text-xs text-slate-600 leading-relaxed">
          Alongside the risk status, the portal also displays an estimated final outcome (<strong>Distinction</strong>, <strong>Pass</strong>, <strong>Fail</strong>, or <strong>Withdrawn</strong>) and a <strong>risk score</strong>. The risk score is an uncalibrated estimate rather than a guaranteed probability of failure.
        </p>
      </section>

      {/* How faculty can use predictions */}
      <section className="rounded-xl border border-slate-200 bg-white p-6 space-y-2.5">
        <h2 className="text-base font-semibold text-[#0F2747]">
          How Faculty Can Use Predictions Supportively
        </h2>
        <ul className="list-disc pl-5 space-y-1.5 text-sm text-slate-600">
          <li>Reach out privately to students flagged as At Risk to ask whether they are facing deadlines, workload, or access challenges.</li>
          <li>Use checkpoint checks early in the term to offer tutoring, study planning, or advising while there is still time to improve.</li>
          <li>Verify whether missing submissions or low online activity simply reflect delayed grading or offline study habits.</li>
          <li>Pair these insights with classroom observations, conversations, and actual coursework performance.</li>
        </ul>
      </section>

      {/* Why predictions are not definitive */}
      <section className="rounded-xl border border-amber-200 bg-amber-50 p-6 space-y-2.5 text-amber-950">
        <div className="flex items-center gap-2 font-semibold text-sm">
          <AlertTriangle className="h-5 w-5 text-amber-700" />
          Why Predictions Are Not Definitive Academic Judgments
        </div>
        <ul className="list-disc pl-5 space-y-1.5 text-xs leading-relaxed">
          <li>Every estimate reflects patterns in historical online-learning records and has not yet been validated on every institution or classroom setting.</li>
          <li>The system cannot see personal circumstances, classroom participation, offline studying, or the reasons behind a student&apos;s scores.</li>
          <li>Online learning activity measures digital platform engagement only — it is never classroom attendance.</li>
          <li>The risk score is uncalibrated and should never be read as a guaranteed probability of passing or failing.</li>
          <li>Never use these results alone to assign grades, penalize students, or make progression decisions.</li>
        </ul>
      </section>
    </div>
  );
}
