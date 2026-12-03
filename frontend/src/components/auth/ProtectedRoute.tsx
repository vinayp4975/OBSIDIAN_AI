import { type ReactNode } from 'react';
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
    backendAvailable,
    databaseStatus,
    authError,
    retryAuthInit,
  } = useAuth();

  if (initializing) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-[#F7F7FB] text-sm text-[#64748B]">
        Verifying session...
      </div>
    );
  }

  if (!backendAvailable || databaseStatus === 'unhealthy') {
    const title = !backendAvailable ? 'OBSIDIAN Backend Unavailable' : 'PostgreSQL Database Unavailable';
    const message =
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
              onClick={() => void retryAuthInit()}
              className="rounded-xl bg-[#7C3AED] px-4 py-2 text-xs font-medium text-white hover:bg-[#6D28D9]"
            >
              Retry Connection
            </button>
            <Link
              to="/login"
              className="rounded-xl border border-[#E5E7EB] px-4 py-2 text-xs font-medium text-[#111827] hover:bg-[#F9FAFB]"
            >
              Sign In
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
