import { useEffect, useState, type ReactNode } from 'react';
import { Link, Navigate } from 'react-router-dom';
import { useAuth } from '../../context/AuthContext';
import type { UserRole } from '../../types/auth';

interface ProtectedRouteProps {
  allowedRole: UserRole;
  children: ReactNode;
}

export function ProtectedRoute({ allowedRole, children }: ProtectedRouteProps) {
  const {
    user,
    initializing,
    devAccessEnabled,
    backendAvailable,
    databaseStatus,
    authError,
    loggedOutManually,
    enterDevWorkspace,
    retryAuthInit,
  } = useAuth();
  const [devError, setDevError] = useState<string | null>(null);
  const [retryNonce, setRetryNonce] = useState(0);

  // Reset transient dev session errors when switching workspace role or retrying
  useEffect(() => {
    setDevError(null);
  }, [allowedRole, devAccessEnabled, retryNonce]);

  const needsDevSession =
    !initializing &&
    backendAvailable &&
    databaseStatus !== 'unhealthy' &&
    devAccessEnabled &&
    !loggedOutManually &&
    (!user || user.role !== allowedRole) &&
    devError === null;

  useEffect(() => {
    if (!needsDevSession) {
      return;
    }
    let active = true;
    const workspace = allowedRole === 'PROJECT_ADMIN' ? 'admin' : 'client';
    void enterDevWorkspace(workspace).catch((err: unknown) => {
      if (active) {
        setDevError(err instanceof Error ? err.message : 'Failed to initialize development session.');
      }
    });
    return () => {
      active = false;
    };
  }, [needsDevSession, allowedRole, enterDevWorkspace, retryNonce]);

  if (initializing || needsDevSession) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-[#F7F7FB] text-sm text-[#64748B]">
        {needsDevSession ? 'Preparing development workspace...' : 'Verifying session...'}
      </div>
    );
  }

  if (!backendAvailable || databaseStatus === 'unhealthy' || devError !== null) {
    const title = !backendAvailable
      ? 'OBSIDIAN Backend Unavailable'
      : databaseStatus === 'unhealthy'
        ? 'PostgreSQL Database Unavailable'
        : 'Development Workspace Initialization Failed';
    const message =
      devError ??
      authError ??
      (!backendAvailable
        ? 'Cannot reach the OBSIDIAN AI backend on port 5000. Start it with npm run dev:backend.'
        : 'PostgreSQL on port 5433 is not responding. Start it with npm run db:start.');
    return (
      <div className="flex min-h-screen items-center justify-center bg-[#F7F7FB] px-4">
        <div className="w-full max-w-md rounded-2xl border border-[#E5E7EB] bg-white p-6 shadow-xs">
          <h1 className="text-base font-semibold text-[#111827]">{title}</h1>
          <p className="mt-2 text-xs leading-relaxed text-[#64748B]">{message}</p>
          <div className="mt-5 flex items-center gap-3">
            <button
              type="button"
              onClick={() => {
                setDevError(null);
                setRetryNonce((n) => n + 1);
                void retryAuthInit();
              }}
              className="rounded-xl bg-[#7C3AED] px-4 py-2 text-xs font-medium text-white hover:bg-[#6D28D9]"
            >
              Retry Connection
            </button>
            <Link
              to="/login"
              className="rounded-xl border border-[#E5E7EB] px-4 py-2 text-xs font-medium text-[#111827] hover:bg-[#F9FAFB]"
            >
              Standard Login
            </Link>
          </div>
        </div>
      </div>
    );
  }

  if (!user) {
    return <Navigate to="/login" replace />;
  }

  if (user.role !== allowedRole) {
    const fallbackPath = user.role === 'PROJECT_ADMIN' ? '/admin/overview' : '/client/overview';
    return <Navigate to={fallbackPath} replace />;
  }

  return <>{children}</>;
}
