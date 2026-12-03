import {
  AlertTriangle,
  BarChart3,
  BookOpenCheck,
  BrainCircuit,
  Building2,
  CheckSquare,
  Flame,
  Server,
  Settings,
  ShieldCheck,
} from 'lucide-react';
import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom';
import { ProtectedRoute } from './components/auth/ProtectedRoute';
import { AuthProvider, useAuth } from './context/AuthContext';
import { AppLayout } from './layouts/AppLayout';
import { LoginPage } from './pages/Login/LoginPage';
import { OverviewPage } from './pages/Overview/OverviewPage';
import { WorkspacePlaceholderPage } from './pages/Workspace/WorkspacePlaceholderPage';

function RootRedirect() {
  const { user, initializing } = useAuth();
  if (initializing) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-[#09090B] text-sm text-[#A1A1AA]">
        Verifying session...
      </div>
    );
  }
  if (!user) {
    return <Navigate to="/login" replace />;
  }
  return <Navigate to={user.role === 'PROJECT_ADMIN' ? '/admin/overview' : '/client/overview'} replace />;
}

export function AppRoutes() {
  return (
    <Routes>
      <Route path="/" element={<RootRedirect />} />
      <Route path="/login" element={<LoginPage />} />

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
        <Route
          path="clients"
          element={
            <WorkspacePlaceholderPage
              title="Clients"
              description="Register client organizations, Client Admin accounts, and target environments."
              icon={Building2}
              plannedStage="Stage 2B Project Admin UI"
            />
          }
        />
        <Route
          path="infrastructure"
          element={
            <WorkspacePlaceholderPage
              title="Infrastructure"
              description="Manage registered target environments, services, dependencies, and topology."
              icon={Server}
              plannedStage="Stage 2B Project Admin UI"
            />
          }
        />
        <Route
          path="incidents"
          element={
            <WorkspacePlaceholderPage
              title="Incidents"
              description="Authorized client incident queue, priority scoring, and lifecycle history."
              icon={AlertTriangle}
              plannedStage="Stage 2B Project Admin UI"
            />
          }
        />
        <Route
          path="investigation"
          element={
            <WorkspacePlaceholderPage
              title="AI Investigation"
              description="Evidence explorer, root cause analysis, and blast radius intelligence."
              icon={BrainCircuit}
              plannedStage="Stage 4 AI Investigation"
            />
          }
        />
        <Route
          path="runbooks"
          element={
            <WorkspacePlaceholderPage
              title="Runbooks & Recovery"
              description="Versioned recovery runbooks, What-If simulator, and execution tracking."
              icon={BookOpenCheck}
              plannedStage="Stages 5 & 7 Recovery"
            />
          }
        />
        <Route
          path="failure-simulator"
          element={
            <WorkspacePlaceholderPage
              title="Failure Simulator"
              description="Controlled fault injection against the isolated demo environment."
              icon={Flame}
              plannedStage="Stage 9 Demo Environment"
            />
          }
        />
        <Route
          path="agent-control"
          element={
            <WorkspacePlaceholderPage
              title="Agent Control"
              description="Observe/Assisted/Autonomous modes, safety policies, and circuit breakers."
              icon={ShieldCheck}
              plannedStage="Stage 6 Safety Gate"
            />
          }
        />
        <Route
          path="analytics"
          element={
            <WorkspacePlaceholderPage
              title="Analytics"
              description="MTTR, verified automation rates, audit history, and incident reports."
              icon={BarChart3}
              plannedStage="Stage 10 Analytics"
            />
          }
        />
        <Route
          path="settings"
          element={
            <WorkspacePlaceholderPage
              title="Settings"
              description="Platform configuration, LLM provider status, and backend diagnostics."
              icon={Settings}
              plannedStage="Stage 2B Project Admin UI"
            />
          }
        />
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
        <Route path="overview" element={<OverviewPage />} />
        <Route
          path="infrastructure"
          element={
            <WorkspacePlaceholderPage
              title="My Infrastructure"
              description="Organization services, dependencies, and resource health."
              icon={Server}
              plannedStage="Stage 2C Client Admin UI"
            />
          }
        />
        <Route
          path="incidents"
          element={
            <WorkspacePlaceholderPage
              title="Incidents"
              description="Report incidents, track active triage, and review resolution outcomes."
              icon={AlertTriangle}
              plannedStage="Stage 2C Client Admin UI"
            />
          }
        />
        <Route
          path="investigation"
          element={
            <WorkspacePlaceholderPage
              title="AI Investigation"
              description="Review AI-generated findings, supporting evidence, and root causes."
              icon={BrainCircuit}
              plannedStage="Stage 4 AI Investigation"
            />
          }
        />
        <Route
          path="recovery"
          element={
            <WorkspacePlaceholderPage
              title="Recovery & Runbooks"
              description="Compare recommended recovery strategies, risks, and dry-run previews."
              icon={BookOpenCheck}
              plannedStage="Stages 5 & 7 Recovery"
            />
          }
        />
        <Route
          path="approvals"
          element={
            <WorkspacePlaceholderPage
              title="Approvals"
              description="Review and decide pending recovery requests bound to exact plan revisions."
              icon={CheckSquare}
              plannedStage="Stage 6 Client Approvals"
            />
          }
        />
        <Route
          path="agent-control"
          element={
            <WorkspacePlaceholderPage
              title="Agent Control"
              description="Permitted operating modes, automation pause, and human takeover."
              icon={ShieldCheck}
              plannedStage="Stage 6 Safety Gate"
            />
          }
        />
        <Route
          path="reports"
          element={
            <WorkspacePlaceholderPage
              title="Reports & Analytics"
              description="Organization performance metrics, incident trends, and impact reports."
              icon={BarChart3}
              plannedStage="Stage 10 Analytics"
            />
          }
        />
        <Route
          path="settings"
          element={
            <WorkspacePlaceholderPage
              title="Settings"
              description="Organization profile, account settings, and operational preferences."
              icon={Settings}
              plannedStage="Stage 2C Client Admin UI"
            />
          }
        />
      </Route>

      <Route path="*" element={<RootRedirect />} />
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
