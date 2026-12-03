import { Bell, Building2, CheckCheck, LogIn, LogOut, Menu, RefreshCw, Settings, ShieldCheck, Sparkles } from 'lucide-react';
import { useCallback, useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { useAuth } from '../../context/AuthContext';
import { usePolling } from '../../hooks/usePolling';
import type { SystemStatusState } from '../../hooks/useSystemStatus';
import {
  listNotifications,
  markAllNotificationsRead,
  markNotificationRead,
  type NotificationItem,
} from '../../services/integrationService';
import { getAgentControlStatus } from '../../services/safetyService';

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
  const [notifications, setNotifications] = useState<NotificationItem[]>([]);
  const [unreadCount, setUnreadCount] = useState(0);
  const [agentModeLabel, setAgentModeLabel] = useState<string>('Observe Mode');

  const loadNotifications = useCallback(async () => {
    if (!user) return;
    try {
      const [res, agentRes] = await Promise.all([
        listNotifications(user.role === 'CLIENT_ADMIN' ? activeOrgId ?? undefined : undefined),
        getAgentControlStatus(user.role === 'CLIENT_ADMIN' ? activeOrgId ?? undefined : undefined).catch(() => null),
      ]);
      setNotifications(res.items);
      setUnreadCount(res.unread_count);
      if (agentRes?.effective_policy) {
        const m = agentRes.effective_policy.agent_mode;
        const cap = m.charAt(0).toUpperCase() + m.slice(1);
        setAgentModeLabel(agentRes.effective_policy.is_paused ? `${cap} (Paused)` : `${cap} Mode`);
      }
    } catch {
      // keep last known notifications
    }
  }, [user, activeOrgId]);

  useEffect(() => {
    void loadNotifications();
  }, [loadNotifications]);

  usePolling(() => loadNotifications(), 5000, Boolean(user));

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
        {/* Persisted Agent Mode Pill */}
        <button
          type="button"
          onClick={() => navigate(user?.role === 'PROJECT_ADMIN' ? '/admin/runbooks' : '/client/agent-control')}
          className="hidden items-center gap-1.5 rounded-full border border-[#E5E7EB] bg-[#FFFFFF] px-3 py-1.5 text-xs font-medium text-[#111827] shadow-xs transition hover:border-[#7C3AED]/40 sm:inline-flex"
          title="Effective Agent Operating Mode"
        >
          <Sparkles className="h-3.5 w-3.5 text-[#7C3AED]" aria-hidden="true" />
          <span>{agentModeLabel}</span>
        </button>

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
            {unreadCount > 0 ? (
              <span className="absolute -right-1 -top-1 flex h-4 min-w-4 items-center justify-center rounded-full bg-[#7C3AED] px-1 text-[10px] font-bold text-white">
                {unreadCount > 9 ? '9+' : unreadCount}
              </span>
            ) : !isLive ? (
              <span className="absolute right-1.5 top-1.5 h-2 w-2 rounded-full bg-[#EF4444]" />
            ) : null}
          </button>

          {notifOpen ? (
            <div className="absolute right-0 mt-2 w-80 rounded-2xl border border-[#E5E7EB] bg-[#FFFFFF] p-4 shadow-lg">
              <div className="flex items-center justify-between">
                <div className="text-xs font-semibold text-[#111827]">
                  Notifications {unreadCount > 0 ? `(${unreadCount} unread)` : ''}
                </div>
                {unreadCount > 0 ? (
                  <button
                    type="button"
                    onClick={() =>
                      void markAllNotificationsRead(
                        user?.role === 'CLIENT_ADMIN' ? activeOrgId ?? undefined : undefined,
                      ).then(() => loadNotifications())
                    }
                    className="inline-flex items-center gap-1 text-[11px] font-medium text-[#7C3AED] hover:underline"
                  >
                    <CheckCheck className="h-3 w-3" />
                    Mark all read
                  </button>
                ) : null}
              </div>

              <div className="mt-2.5 max-h-64 space-y-2 overflow-y-auto text-xs">
                {notifications.length === 0 ? (
                  <div className="rounded-xl border border-dashed border-[#E5E7EB] p-3 text-center text-[11px] text-[#64748B]">
                    No notifications yet.
                  </div>
                ) : (
                  notifications.slice(0, 8).map((n) => (
                    <button
                      key={n.id}
                      type="button"
                      onClick={() => {
                        setNotifOpen(false);
                        if (!n.is_read) {
                          void markNotificationRead(n.id).then(() => loadNotifications());
                        }
                        if (n.incident_id) {
                          navigate(user?.role === 'PROJECT_ADMIN' ? '/admin/incidents' : '/client/incidents');
                        }
                      }}
                      className={`w-full rounded-xl border p-2.5 text-left transition ${
                        n.is_read
                          ? 'border-[#E5E7EB] bg-[#FFFFFF]'
                          : 'border-[#7C3AED]/30 bg-[#F0E9FF]/35'
                      }`}
                    >
                      <div className="flex items-center justify-between gap-2 text-[11px]">
                        <span className="font-semibold text-[#111827] truncate">{n.title}</span>
                        {!n.is_read ? <span className="h-2 w-2 shrink-0 rounded-full bg-[#7C3AED]" /> : null}
                      </div>
                      <div className="mt-0.5 line-clamp-2 text-[11px] text-[#64748B]">{n.message}</div>
                      <div className="mt-1 text-[10px] text-[#94A3B8]">
                        {n.severity.toUpperCase()} · {new Date(n.created_at).toLocaleTimeString()}
                      </div>
                    </button>
                  ))
                )}
              </div>

              <div className="mt-3 border-t border-[#E5E7EB] pt-2.5 space-y-1 text-[11px] text-[#64748B]">
                <div className="flex items-center justify-between">
                  <span>Backend / DB</span>
                  <span className="font-medium text-[#111827]">
                    {error ? 'Unavailable' : `${status?.backend.status ?? 'Checking'} / ${status?.database.status ?? 'Unknown'}`}
                  </span>
                </div>
                <div className="flex items-center justify-between">
                  <span>Monitoring</span>
                  <span className="font-medium text-[#111827]">
                    {systemState.monitoring
                      ? `${systemState.monitoring.running ? 'Running' : 'Stopped'} (${systemState.monitoring.freshness_status})`
                      : 'Checking'}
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
