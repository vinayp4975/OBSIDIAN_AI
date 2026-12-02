import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom';
import { AppLayout } from './layouts/AppLayout';
import { AgentControlPage } from './pages/AgentControl/AgentControlPage';
import { AuditAnalyticsPage } from './pages/AuditAnalytics/AuditAnalyticsPage';
import { FailureSimulatorPage } from './pages/FailureSimulator/FailureSimulatorPage';
import { IncidentsPage } from './pages/Incidents/IncidentsPage';
import { InvestigationPage } from './pages/Investigation/InvestigationPage';
import { OverviewPage } from './pages/Overview/OverviewPage';
import { RunbooksPage } from './pages/Runbooks/RunbooksPage';

export function AppRoutes() {
  return (
    <Routes>
      <Route element={<AppLayout />}>
        <Route path="/" element={<OverviewPage />} />
        <Route path="/incidents" element={<IncidentsPage />} />
        <Route path="/investigation" element={<InvestigationPage />} />
        <Route path="/runbooks" element={<RunbooksPage />} />
        <Route path="/failure-simulator" element={<FailureSimulatorPage />} />
        <Route path="/agent-control" element={<AgentControlPage />} />
        <Route path="/audit" element={<AuditAnalyticsPage />} />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Route>
    </Routes>
  );
}

export function App() {
  return (
    <BrowserRouter>
      <AppRoutes />
    </BrowserRouter>
  );
}

export default App;
