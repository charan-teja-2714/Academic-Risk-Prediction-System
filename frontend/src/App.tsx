import { BrowserRouter, Link, Navigate, Route, Routes } from "react-router-dom";
import { AppShell } from "./components/layout/AppShell";
import { OuladResearchBanner } from "./components/layout/OuladResearchBanner";
import { DemoDataBanner } from "./demo/DemoDataBanner";
import { DemoProvider } from "./demo/DemoContext";
import { AboutModelPage } from "./pages/AboutModelPage";
import { BulkPredictionPage } from "./pages/BulkPredictionPage";
import { DashboardPage } from "./pages/DashboardPage";
import { EngineeringAnalysisPage } from "./pages/engineering/EngineeringAnalysisPage";
import { EngineeringEntryPage } from "./pages/engineering/EngineeringEntryPage";
import { EngineeringOverviewPage } from "./pages/engineering/EngineeringOverviewPage";
import { EngineeringReportsPage } from "./pages/engineering/EngineeringReportsPage";
import { EngineeringResourcesPage } from "./pages/engineering/EngineeringResourcesPage";
import { EngineeringRiskPage } from "./pages/engineering/EngineeringRiskPage";
import { EngineeringStudentsPage } from "./pages/engineering/EngineeringStudentsPage";
import { EngineeringSubjectsPage } from "./pages/engineering/EngineeringSubjectsPage";
import { EngineeringUploadPage } from "./pages/engineering/EngineeringUploadPage";
import { HistoryPage } from "./pages/HistoryPage";
import { IndividualPredictionPage } from "./pages/IndividualPredictionPage";

function EngineeringShell({ children }: { children: React.ReactNode }) {
  return <DemoDataBanner>{children}</DemoDataBanner>;
}

export default function App() {
  return (
    <DemoProvider>
      <BrowserRouter>
        <AppShell>
          <Routes>
            {/* Default landing workspace: Engineering College Academic Management */}
            <Route path="/" element={<Navigate to="/engineering" replace />} />
            <Route
              path="/engineering"
              element={
                <EngineeringShell>
                  <EngineeringOverviewPage />
                </EngineeringShell>
              }
            />
            <Route
              path="/engineering/students"
              element={
                <EngineeringShell>
                  <EngineeringStudentsPage />
                </EngineeringShell>
              }
            />
            <Route
              path="/engineering/subjects"
              element={
                <EngineeringShell>
                  <EngineeringSubjectsPage />
                </EngineeringShell>
              }
            />
            <Route
              path="/engineering/upload"
              element={
                <EngineeringShell>
                  <EngineeringUploadPage />
                </EngineeringShell>
              }
            />
            <Route
              path="/engineering/entry"
              element={
                <EngineeringShell>
                  <EngineeringEntryPage />
                </EngineeringShell>
              }
            />
            <Route
              path="/engineering/analysis"
              element={
                <EngineeringShell>
                  <EngineeringAnalysisPage />
                </EngineeringShell>
              }
            />
            <Route
              path="/engineering/risk"
              element={
                <EngineeringShell>
                  <EngineeringRiskPage />
                </EngineeringShell>
              }
            />
            <Route
              path="/engineering/resources"
              element={
                <EngineeringShell>
                  <EngineeringResourcesPage />
                </EngineeringShell>
              }
            />
            <Route
              path="/engineering/reports"
              element={
                <EngineeringShell>
                  <EngineeringReportsPage />
                </EngineeringShell>
              }
            />

            {/* Compatibility redirects for previous /engineering placeholder routes */}
            <Route path="/engineering/overview" element={<Navigate to="/engineering" replace />} />
            <Route path="/engineering/subject" element={<Navigate to="/engineering/analysis" replace />} />
            <Route path="/engineering/semester" element={<Navigate to="/engineering/analysis" replace />} />
            <Route path="/engineering/combined" element={<Navigate to="/engineering/analysis" replace />} />
            <Route path="/engineering/bulk" element={<Navigate to="/engineering/upload" replace />} />

            {/* Isolated OULAD Research Prototype (unchanged) */}
            <Route
              path="/research/oulad"
              element={
                <OuladResearchBanner>
                  <DashboardPage />
                </OuladResearchBanner>
              }
            />
            <Route
              path="/research/oulad/predict"
              element={
                <OuladResearchBanner>
                  <IndividualPredictionPage />
                </OuladResearchBanner>
              }
            />
            <Route
              path="/research/oulad/bulk"
              element={
                <OuladResearchBanner>
                  <BulkPredictionPage />
                </OuladResearchBanner>
              }
            />
            <Route
              path="/research/oulad/history"
              element={
                <OuladResearchBanner>
                  <HistoryPage />
                </OuladResearchBanner>
              }
            />
            <Route
              path="/research/oulad/about"
              element={
                <OuladResearchBanner>
                  <AboutModelPage />
                </OuladResearchBanner>
              }
            />

            {/* Legacy bookmark compatibility redirects */}
            <Route path="/predict" element={<Navigate to="/research/oulad/predict" replace />} />
            <Route path="/bulk" element={<Navigate to="/research/oulad/bulk" replace />} />
            <Route path="/history" element={<Navigate to="/research/oulad/history" replace />} />
            <Route path="/about" element={<Navigate to="/research/oulad/about" replace />} />

            {/* Fallback for unknown routes */}
            <Route
              path="*"
              element={
                <div className="rounded-lg border border-slate-200 bg-white px-6 py-12 text-center space-y-3">
                  <h1 className="text-xl font-semibold text-[#0F2747]">Page not found</h1>
                  <p className="text-sm text-slate-600">
                    The requested URL does not match an available route in this portal.
                  </p>
                  <Link
                    to="/engineering"
                    className="inline-flex items-center rounded-md bg-[#0F2747] px-4 py-2 text-xs font-medium text-white hover:bg-[#1E3A5F]"
                  >
                    Return to Engineering Overview
                  </Link>
                </div>
              }
            />
          </Routes>
        </AppShell>
      </BrowserRouter>
    </DemoProvider>
  );
}
