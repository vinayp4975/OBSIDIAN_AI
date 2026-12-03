import { Bell, Building2, LogIn, LogOut, Menu, RefreshCw, Settings, ShieldCheck, Sparkles } from 'lucide-react';
import { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { useAuth } from '../../context/AuthContext';
import type { SystemStatusState } from '../../hooks/useSystemStatus';

interface TopBarProps {
  onOpenMobileMenu: () => void;
  systemState: SystemStatusState;
}

export function TopBar({ onOpenMobileMenu, systemState }: TopBarProps) {
  const navigate = useNavigate();
  const { user, organizations, activeOrgId, setActiveOrgId, devAccessEnabled, logout } = useAuth();
  const { status, loading, error, refresh } = systemState;

  const [notifOpen, setNotifOpen] = useState(false);
  const [profileOpen, setProfileOpen] = useState(false);

  const isLive = !error && status?.backend.status === 'healthy' && status?.database.status === 'healthy';

  const initials = user?.display_name
    ? user.display_name
        .split(' ')
        .map((p) => p[0])
        .join('')
        .slice(0, 2)
        .toUpperCase()
    : 'PA';

  const handleLogout = async () => {
    setProfileOpen(false);
    await logout();
    navigate('/login', { replace: true });
  };

  const handleDevSwitch = (workspace: 'admin' | 'client') => {
    setProfileOpen(false);
    navigate(workspace === 'admin' ? '/admin/overview' : '/client/overview', { replace: true });
  };

  return (
    <header className="relative z-20 flex h-16 shrink-0 items-center justify-between px-4 sm:px-8">
      <div className="flex items-center gap-3">
        <button
          type="button"
          onClick={onOpenMobileMenu}
          className="rounded-xl border border-[#E5E7EB] bg-[#FFFFFF] p-2 text-[#64748B] shadow-xs hover:text-[#111827] lg:hidden"
          aria-label="Open navigation menu"
        >
          <Menu className="h-4 w-4" />
        </button>
        {user?.role === 'CLIENT_ADMIN' && organizations.length > 1 ? (
          <select
            value={activeOrgId ?? ''}
            onChange={(e) => setActiveOrgId(e.target.value)}
            aria-label="Select active organization"
            className="rounded-full border border-[#E5E7EB] bg-[#FFFFFF] px-3 py-1.5 text-xs font-medium text-[#111827] shadow-xs outline-none focus:border-[#7C3AED]"
          >
            {organizations.map((org) => (
              <option key={org.id} value={org.id}>
                {org.name}
              </option>
            ))}
          </select>
        ) : null}
      </div>

      <div className="flex items-center gap-2.5 sm:gap-3">
        {/* Read-only Agent Mode Pill (mode switching enabled in Stage 6) */}
        <div
          className="hidden items-center gap-1.5 rounded-full border border-[#E5E7EB] bg-[#FFFFFF] px-3 py-1.5 text-xs font-medium text-[#111827] shadow-xs sm:inline-flex"
          title="Agent mode control will be enabled in Stage 6"
        >
          <Sparkles className="h-3.5 w-3.5 text-[#7C3AED]" aria-hidden="true" />
          <span>Observe Mode</span>
        </div>

        {/* Live Connection Indicator */}
        <div className="inline-flex items-center gap-1.5 rounded-full border border-[#E5E7EB] bg-[#FFFFFF] px-3 py-1.5 text-xs font-medium text-[#111827] shadow-xs">
          <span
            className={`h-2 w-2 rounded-full ${
              loading && !status
                ? 'bg-[#7C3AED]'
                : isLive
                  ? 'bg-[#16A34A]'
                  : error
                    ? 'bg-[#EF4444]'
                    : 'bg-[#F59E0B]'
            }`}
            aria-hidden="true"
          />
          <span>
            {loading && !status ? 'Checking' : isLive ? 'Live' : error ? 'Offline' : 'Degraded'}
          </span>
        </div>

        {/* Refresh Button */}
        <button
          type="button"
          onClick={() => void refresh()}
          disabled={loading}
          className="rounded-full border border-[#E5E7EB] bg-[#FFFFFF] p-2 text-[#64748B] shadow-xs transition hover:text-[#111827] disabled:opacity-50"
          aria-label="Refresh status"
          title="Refresh platform status"
        >
          <RefreshCw className={`h-3.5 w-3.5 ${loading ? 'animate-spin' : ''}`} />
        </button>

        {/* Notifications Popover */}
        <div className="relative">
          <button
            type="button"
            onClick={() => {
              setNotifOpen((prev) => !prev);
              setProfileOpen(false);
            }}
            className="relative rounded-full border border-[#E5E7EB] bg-[#FFFFFF] p-2 text-[#64748B] shadow-xs transition hover:text-[#111827]"
            aria-label="Operational notifications"
          >
            <Bell className="h-4 w-4" />
            {!isLive ? (
              <span className="absolute right-1.5 top-1.5 h-2 w-2 rounded-full bg-[#EF4444]" />
            ) : null}
          </button>

          {notifOpen ? (
            <div className="absolute right-0 mt-2 w-72 rounded-2xl border border-[#E5E7EB] bg-[#FFFFFF] p-4 shadow-lg">
              <div className="text-xs font-semibold text-[#111827]">Operational Status</div>
              <div className="mt-2 space-y-2 text-xs text-[#64748B]">
                <div className="flex items-center justify-between">
                  <span>Backend API</span>
                  <span className="font-medium text-[#111827]">
                    {error ? 'Unavailable' : status?.backend.status ?? 'Checking'}
                  </span>
                </div>
                <div className="flex items-center justify-between">
                  <span>PostgreSQL</span>
                  <span className="font-medium text-[#111827]">
                    {status?.database.status ?? 'Unknown'}
                  </span>
                </div>
                <div className="flex items-center justify-between">
                  <span>Monitoring Engine</span>
                  <span className="font-medium text-[#111827]">
                    {systemState.monitoring
                      ? `${systemState.monitoring.running ? 'Running' : 'Stopped'} (${systemState.monitoring.freshness_status})`
                      : 'Checking'}
                  </span>
                </div>
                <div className="flex items-center justify-between">
                  <span>AI Provider</span>
                  <span className="font-medium text-[#111827]">
                    {status?.aiProvider.status ?? 'unconfigured'}
                  </span>
                </div>
              </div>
            </div>
          ) : null}
        </div>

        {/* Profile Menu */}
        <div className="relative">
          <button
            type="button"
            onClick={() => {
              setProfileOpen((prev) => !prev);
              setNotifOpen(false);
            }}
            className="flex h-9 w-9 items-center justify-center rounded-full border border-[#E5E7EB] bg-[#FFFFFF] text-xs font-semibold text-[#111827] shadow-xs transition hover:border-[#7C3AED]/40"
            aria-label="Account menu"
            title={user?.email}
          >
            {initials}
          </button>

          {profileOpen ? (
            <div className="absolute right-0 mt-2 w-56 rounded-2xl border border-[#E5E7EB] bg-[#FFFFFF] p-2 shadow-lg">
              <div className="border-b border-[#E5E7EB] px-3 py-2">
                <div className="truncate text-xs font-semibold text-[#111827]">
                  {user?.display_name ?? 'Project Admin'}
                </div>
                <div className="truncate text-[11px] text-[#64748B]">{user?.email}</div>
              </div>
              <button
                type="button"
                onClick={() => {
                  setProfileOpen(false);
                  navigate(user?.role === 'PROJECT_ADMIN' ? '/admin/settings' : '/client/settings');
                }}
                className="mt-1 flex w-full items-center gap-2 rounded-xl px-3 py-2 text-xs font-medium text-[#111827] hover:bg-[#F7F7FB]"
              >
                <Settings className="h-3.5 w-3.5 text-[#64748B]" />
                Settings
              </button>
              {devAccessEnabled ? (
                <div className="my-1.5 border-y border-[#E5E7EB] py-1.5">
                  <div className="px-3 pb-1 text-[10px] font-semibold uppercase tracking-wider text-[#7C3AED]">
                    Development Mode
                  </div>
                  <button
                    type="button"
                    onClick={() => handleDevSwitch('admin')}
                    className="flex w-full items-center gap-2 rounded-xl px-3 py-1.5 text-xs font-medium text-[#111827] hover:bg-[#F7F7FB]"
                  >
                    <ShieldCheck className="h-3.5 w-3.5 text-[#7C3AED]" />
                    Open Project Admin
                  </button>
                  <button
                    type="button"
                    onClick={() => handleDevSwitch('client')}
                    className="flex w-full items-center gap-2 rounded-xl px-3 py-1.5 text-xs font-medium text-[#111827] hover:bg-[#F7F7FB]"
                  >
                    <Building2 className="h-3.5 w-3.5 text-[#7C3AED]" />
                    Open Client Admin
                  </button>
                  <button
                    type="button"
                    onClick={() => void handleLogout()}
                    className="flex w-full items-center gap-2 rounded-xl px-3 py-1.5 text-xs font-medium text-[#64748B] hover:bg-[#F7F7FB] hover:text-[#111827]"
                  >
                    <LogIn className="h-3.5 w-3.5" />
                    Sign In
                  </button>
                </div>
              ) : null}
              <button
                type="button"
                onClick={() => void handleLogout()}
                className="flex w-full items-center gap-2 rounded-xl px-3 py-2 text-xs font-medium text-[#DC2626] hover:bg-[#EF4444]/10"
              >
                <LogOut className="h-3.5 w-3.5" />
                Sign out
              </button>
            </div>
          ) : null}
        </div>
      </div>
    </header>
  );
}
