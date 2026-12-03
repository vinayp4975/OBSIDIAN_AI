import { useEffect, useState, type ReactNode } from 'react';
import { Navigate } from 'react-router-dom';
import { useAuth } from '../../context/AuthContext';
import type { UserRole } from '../../types/auth';

interface ProtectedRouteProps {
  allowedRole: UserRole;
  children: ReactNode;
}

export function ProtectedRoute({ allowedRole, children }: ProtectedRouteProps) {
  const { user, initializing, devAccessEnabled, loggedOutManually, enterDevWorkspace } = useAuth();
  const [devError, setDevError] = useState(false);

  const needsDevSession =
    !initializing &&
    devAccessEnabled &&
    !loggedOutManually &&
    (!user || user.role !== allowedRole) &&
    !devError;

  useEffect(() => {
    if (!needsDevSession) {
      return;
    }
    let active = true;
    const workspace = allowedRole === 'PROJECT_ADMIN' ? 'admin' : 'client';
    void enterDevWorkspace(workspace).catch(() => {
      if (active) {
        setDevError(true);
      }
    });
    return () => {
      active = false;
    };
  }, [needsDevSession, allowedRole, enterDevWorkspace]);

  if (initializing || needsDevSession) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-[#F7F7FB] text-sm text-[#64748B]">
        {needsDevSession ? 'Preparing development workspace...' : 'Verifying session...'}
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
