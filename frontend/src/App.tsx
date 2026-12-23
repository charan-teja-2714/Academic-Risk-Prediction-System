import { BrowserRouter, Route, Routes } from "react-router-dom";
import { AppShell } from "./components/layout/AppShell";
import { AboutModelPage } from "./pages/AboutModelPage";
import { BulkPredictionPage } from "./pages/BulkPredictionPage";
import { DashboardPage } from "./pages/DashboardPage";
import { HistoryPage } from "./pages/HistoryPage";
import { IndividualPredictionPage } from "./pages/IndividualPredictionPage";

export default function App() {
  return (
    <BrowserRouter>
      <AppShell>
        <Routes>
          <Route path="/" element={<DashboardPage />} />
          <Route path="/predict" element={<IndividualPredictionPage />} />
          <Route path="/bulk" element={<BulkPredictionPage />} />
          <Route path="/history" element={<HistoryPage />} />
          <Route path="/about" element={<AboutModelPage />} />
        </Routes>
      </AppShell>
    </BrowserRouter>
  );
}
