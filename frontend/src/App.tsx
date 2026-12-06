import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { Layout } from "./components/Layout";
import { AnalyticsPage } from "./pages/AnalyticsPage";
import { CallDetailPage } from "./pages/CallDetailPage";
import { CallExplorerPage } from "./pages/CallExplorerPage";
import { OverviewPage } from "./pages/OverviewPage";
import { ReviewQueuePage } from "./pages/ReviewQueuePage";
import { SettingsPage } from "./pages/SettingsPage";
import { ViolationsPage } from "./pages/ViolationsPage";

export function App() {
  return (
    <BrowserRouter>
      <Layout>
        <Routes>
          <Route path="/" element={<OverviewPage />} />
          <Route path="/calls" element={<CallExplorerPage />} />
          <Route path="/calls/:callId" element={<CallDetailPage />} />
          <Route path="/violations" element={<ViolationsPage />} />
          <Route path="/reviews" element={<ReviewQueuePage />} />
          <Route path="/analytics" element={<AnalyticsPage />} />
          <Route path="/settings" element={<SettingsPage />} />
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </Layout>
    </BrowserRouter>
  );
}

export default App;
