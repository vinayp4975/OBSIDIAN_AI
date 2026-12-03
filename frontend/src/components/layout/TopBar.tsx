import { LogOut, Menu, RefreshCw } from 'lucide-react';
import { useLocation, useNavigate } from 'react-router-dom';
import { getNavigationForRole } from '../../config/navigation';
import { useAuth } from '../../context/AuthContext';
import type { SystemStatusState } from '../../hooks/useSystemStatus';
import { StatusBadge } from '../ui/StatusBadge';

interface TopBarProps {
  onOpenMobileMenu: () => void;
  systemState: SystemStatusState;
}

export function TopBar({ onOpenMobileMenu, systemState }: TopBarProps) {
  const location = useLocation();
  const navigate = useNavigate();
  const { user, organizations, logout } = useAuth();
  const navItems = getNavigationForRole(user?.role);
  const currentNav = navItems.find((item) => item.path === location.pathname) ?? navItems[0];

  const { status, loading, error, refresh } = systemState;

  const backendBadge = (() => {
    if (loading && !status && !error) {
      return <StatusBadge label="Backend: Checking" tone="accent" />;
    }
    if (error || !status) {
      return <StatusBadge label="Backend: Unavailable" tone="critical" />;
    }
    return <StatusBadge label="Backend: Connected" tone="healthy" />;
  })();

  const dbBadge = (() => {
    if (error || !status) {
      return <StatusBadge label="PostgreSQL: Unknown" tone="neutral" />;
    }
    if (status.database.status === 'healthy') {
      return <StatusBadge label="PostgreSQL: Healthy" tone="healthy" />;
    }
    if (status.database.status === 'unconfigured') {
      return <StatusBadge label="PostgreSQL: Unconfigured" tone="warning" />;
    }
    return <StatusBadge label="PostgreSQL: Unavailable" tone="critical" />;
  })();

  const handleLogout = async () => {
    await logout();
    navigate('/login', { replace: true });
  };

  return (
    <header className="flex h-14 shrink-0 items-center justify-between border-b border-[#272B35] bg-[#111318] px-4 sm:px-6">
      <div className="flex items-center gap-3">
        <button
          type="button"
          onClick={onOpenMobileMenu}
          className="rounded-md border border-[#272B35] bg-[#16191F] p-1.5 text-[#A1A1AA] hover:text-[#F4F4F5] lg:hidden"
          aria-label="Open navigation menu"
        >
          <Menu className="h-4 w-4" />
        </button>
        <div className="text-sm font-medium text-[#F4F4F5]">{currentNav.label}</div>
        {user ? (
          <span className="hidden rounded-md border border-[#272B35] bg-[#16191F] px-2 py-0.5 text-[11px] font-medium text-[#A1A1AA] md:inline-block">
            {user.role === 'PROJECT_ADMIN'
              ? 'Project Admin'
              : organizations[0]?.name ?? 'Client Admin'}
          </span>
        ) : null}
      </div>

      <div className="flex items-center gap-2 sm:gap-3">
        {backendBadge}
        <div className="hidden sm:block">{dbBadge}</div>
        <button
          type="button"
          onClick={() => void refresh()}
          disabled={loading}
          className="inline-flex items-center gap-1.5 rounded-md border border-[#272B35] bg-[#16191F] px-2.5 py-1 text-xs font-medium text-[#A1A1AA] transition-colors hover:text-[#F4F4F5] disabled:opacity-50"
          title="Refresh backend connectivity status"
        >
          <RefreshCw className={`h-3.5 w-3.5 ${loading ? 'animate-spin' : ''}`} aria-hidden="true" />
          <span className="hidden md:inline">Refresh</span>
        </button>
        {user ? (
          <button
            type="button"
            onClick={() => void handleLogout()}
            className="inline-flex items-center gap-1.5 rounded-md border border-[#272B35] bg-[#16191F] px-2.5 py-1 text-xs font-medium text-[#A1A1AA] transition-colors hover:border-[#EF4444]/40 hover:text-[#F4F4F5]"
            title={`Sign out (${user.email})`}
          >
            <LogOut className="h-3.5 w-3.5" aria-hidden="true" />
            <span className="hidden sm:inline">Sign out</span>
          </button>
        ) : null}
      </div>
    </header>
  );
}
