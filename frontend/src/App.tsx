import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom';
import { ProtectedRoute } from './components/auth/ProtectedRoute';
import { AuthProvider, useAuth } from './context/AuthContext';
import { AppLayout } from './layouts/AppLayout';
import { AnalyticsPage } from './pages/Admin/AnalyticsPage';
import { ClientsPage } from './pages/Admin/ClientsPage';
import {
  AgentControlWorkspacePage,
  InvestigationWorkspacePage,
} from './pages/Admin/FutureModules';
import { IncidentsPage } from './pages/Admin/IncidentsPage';
import { InfrastructurePage } from './pages/Admin/InfrastructurePage';
import { PlatformMonitoringPage } from './pages/Admin/PlatformMonitoringPage';
import { RunbooksPoliciesPage } from './pages/Admin/RunbooksPoliciesPage';
import { SettingsPage } from './pages/Admin/SettingsPage';
import { ClientFailureSimulatorPage } from './pages/Client/ClientFailureSimulatorPage';
import { ClientAgentControlPage } from './pages/Client/ClientAgentControlPage';
import { ClientApprovalsPage } from './pages/Client/ClientApprovalsPage';
import { ClientInvestigationPage } from './pages/Client/ClientFutureModules';
import { ClientIncidentsPage } from './pages/Client/ClientIncidentsPage';
import { ClientInfrastructurePage } from './pages/Client/ClientInfrastructurePage';
import { ClientOverviewPage } from './pages/Client/ClientOverviewPage';
import { ClientRecoveryPage } from './pages/Client/ClientRecoveryPage';
import { ClientReportsPage } from './pages/Client/ClientReportsPage';
import { ClientSettingsPage } from './pages/Client/ClientSettingsPage';
import { LoginPage } from './pages/Login/LoginPage';
import { OverviewPage } from './pages/Overview/OverviewPage';

function RootRoute() {
  const { user, initializing, backendAvailable, databaseStatus, authError, devAccessEnabled, enterDevWorkspace, retryAuthInit } = useAuth();
  if (initializing) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-[#F7F7FB] text-sm text-[#64748B]">
        Verifying session...
      </div>
    );
  }
  if (!backendAvailable || databaseStatus === 'unhealthy') {
    return (
      <div className="flex min-h-screen items-center justify-center bg-[#F7F7FB] px-4">
        <div className="w-full max-w-md rounded-2xl border border-[#E5E7EB] bg-white p-6 shadow-xs">
          <h1 className="text-base font-semibold text-[#111827]">
            {!backendAvailable ? 'OBSIDIAN Backend Unavailable' : 'PostgreSQL Database Unavailable'}
          </h1>
          <p className="mt-2 text-xs leading-relaxed text-[#64748B]">
            {authError || 'Ensure PostgreSQL (npm run db:start) and the backend (npm run dev:backend) are running.'}
          </p>
          <button
            type="button"
            onClick={() => void retryAuthInit()}
            className="mt-4 rounded-xl bg-[#7C3AED] px-4 py-2 text-xs font-medium text-white hover:bg-[#6D28D9]"
          >
            Retry Connection
          </button>
        </div>
      </div>
    );
  }
  if (!user) {
    if (devAccessEnabled) {
      void enterDevWorkspace('admin');
      return (
        <div className="flex min-h-screen items-center justify-center bg-[#F7F7FB] text-sm text-[#64748B]">
          Entering development workspace...
        </div>
      );
    }
    return <Navigate to="/login" replace />;
  }
  return <Navigate to={user.role === 'PROJECT_ADMIN' ? '/admin/overview' : '/client/overview'} replace />;
}

export function AppRoutes() {
  return (
    <Routes>
      <Route path="/" element={<RootRoute />} />
      <Route path="/login" element={<LoginPage />} />
      <Route path="/operator" element={<Navigate to="/admin/overview" replace />} />
      <Route path="/operator/*" element={<Navigate to="/admin/overview" replace />} />

      {/* Project Admin Workspace */}
      <Route
        path="/admin"
        element={
          <ProtectedRoute allowedRole="PROJECT_ADMIN">
            <AppLayout />
          </ProtectedRoute>
        }
      >
        <Route index element={<Navigate to="/admin/overview" replace />} />
        <Route path="overview" element={<OverviewPage />} />
        <Route path="clients" element={<ClientsPage />} />
        <Route path="monitoring" element={<PlatformMonitoringPage />} />
        <Route path="infrastructure" element={<InfrastructurePage />} />
        <Route path="incidents" element={<IncidentsPage />} />
        <Route path="investigation" element={<InvestigationWorkspacePage />} />
        <Route path="runbooks" element={<RunbooksPoliciesPage />} />
        <Route path="agent-control" element={<AgentControlWorkspacePage />} />
        <Route path="analytics" element={<AnalyticsPage />} />
        <Route path="settings" element={<SettingsPage />} />
      </Route>

      {/* Client Admin Workspace */}
      <Route
        path="/client"
        element={
          <ProtectedRoute allowedRole="CLIENT_ADMIN">
            <AppLayout />
          </ProtectedRoute>
        }
      >
        <Route index element={<Navigate to="/client/overview" replace />} />
        <Route path="overview" element={<ClientOverviewPage />} />
        <Route path="infrastructure" element={<ClientInfrastructurePage />} />
        <Route path="incidents" element={<ClientIncidentsPage />} />
        <Route path="investigation" element={<ClientInvestigationPage />} />
        <Route path="recovery" element={<ClientRecoveryPage />} />
        <Route path="approvals" element={<ClientApprovalsPage />} />
        <Route path="agent-control" element={<ClientAgentControlPage />} />
        <Route path="failure-simulator" element={<ClientFailureSimulatorPage />} />
        <Route path="reports" element={<ClientReportsPage />} />
        <Route path="settings" element={<ClientSettingsPage />} />
      </Route>

      <Route path="*" element={<RootRoute />} />
    </Routes>
  );
}

export function App() {
  return (
    <BrowserRouter>
      <AuthProvider>
        <AppRoutes />
      </AuthProvider>
    </BrowserRouter>
  );
}

export default App;
