import { ChevronLeft, ChevronRight, Crown, Shield, X } from 'lucide-react';
import { NavLink } from 'react-router-dom';
import { getNavigationForRole } from '../../config/navigation';
import { useAuth } from '../../context/AuthContext';
import type { MonitoringStatusData } from '../../services/monitoringService';
import type { SystemStatusData } from '../../types/system';

interface SidebarProps {
  collapsed: boolean;
  onToggleCollapse: () => void;
  mobileOpen: boolean;
  onCloseMobile: () => void;
  systemStatus: SystemStatusData | null;
  monitoring?: MonitoringStatusData | null;
  systemError: string | null;
}

export function Sidebar({
  collapsed,
  onToggleCollapse,
  mobileOpen,
  onCloseMobile,
  systemStatus,
  monitoring,
  systemError,
}: SidebarProps) {
  const { user, organizations } = useAuth();
  const navItems = getNavigationForRole(user?.role);
  const homePath = user?.role === 'PROJECT_ADMIN' ? '/admin/overview' : '/client/overview';

  const isOperational =
    !systemError &&
    systemStatus?.backend.status === 'healthy' &&
    systemStatus?.database.status === 'healthy';
  const clientStatusLabel = !isOperational
    ? systemError
      ? 'Backend disconnected'
      : 'System degraded'
    : monitoring && monitoring.active_monitored_services > 0
      ? monitoring.freshness_status === 'fresh'
        ? 'Monitoring active'
        : 'Observations stale'
      : 'Awaiting monitors';

  const navContent = (isMobile: boolean) => (
    <div className="flex h-full flex-col bg-[#FFFFFF]">
      {/* Brand Header */}
      <div className="flex h-16 items-center justify-between px-4">
        <div className="flex items-center gap-2.5 overflow-hidden">
          <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-gradient-to-br from-[#7C3AED] to-[#6D28D9] text-white shadow-sm">
            <Shield className="h-4 w-4" aria-hidden="true" />
          </div>
          {(!collapsed || isMobile) && (
            <div className="min-w-0">
              <div className="truncate text-sm font-bold tracking-tight text-[#111827]">
                OBSIDIAN AI
              </div>
              <div className="truncate text-[11px] text-[#64748B]">Incident to Resolution</div>
            </div>
          )}
        </div>

        {isMobile ? (
          <button
            type="button"
            onClick={onCloseMobile}
            className="rounded-lg p-1.5 text-[#64748B] hover:bg-[#F7F7FB] hover:text-[#111827]"
            aria-label="Close navigation menu"
          >
            <X className="h-4 w-4" />
          </button>
        ) : (
          <button
            type="button"
            onClick={onToggleCollapse}
            className="hidden rounded-lg p-1.5 text-[#64748B] hover:bg-[#F7F7FB] hover:text-[#111827] lg:inline-flex"
            aria-label={collapsed ? 'Expand sidebar' : 'Collapse sidebar'}
            title={collapsed ? 'Expand sidebar' : 'Collapse sidebar'}
          >
            {collapsed ? <ChevronRight className="h-4 w-4" /> : <ChevronLeft className="h-4 w-4" />}
          </button>
        )}
      </div>

      {/* Role Card */}
      {(!collapsed || isMobile) && (
        <div className="px-3 pb-3">
          <div className="flex items-center gap-2.5 rounded-xl border border-[#7C3AED]/15 bg-[#F0E9FF]/70 px-3 py-2.5">
            <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-[#FFFFFF] text-[#7C3AED] shadow-xs">
              <Crown className="h-4 w-4" aria-hidden="true" />
            </div>
            <div className="min-w-0">
              <div className="truncate text-xs font-semibold text-[#111827]">
                {user?.role === 'PROJECT_ADMIN' ? 'Project Admin' : 'Client Admin'}
              </div>
              <div className="truncate text-[11px] text-[#64748B]">
                {user?.role === 'PROJECT_ADMIN'
                  ? 'Platform Administration'
                  : organizations[0]?.name ?? 'Organization Workspace'}
              </div>
            </div>
          </div>
        </div>
      )}

      {/* Navigation Links */}
      <nav className="flex-1 space-y-1 overflow-y-auto px-3 py-1" aria-label="Primary Navigation">
        {navItems.map((item) => {
          const Icon = item.icon;
          return (
            <NavLink
              key={item.path}
              to={item.path}
              end={item.path === homePath}
              onClick={isMobile ? onCloseMobile : undefined}
              title={collapsed && !isMobile ? item.label : undefined}
              className={({ isActive }) =>
                `group flex items-center gap-3 rounded-xl px-3 py-2 text-[13px] font-medium transition-all ${
                  isActive
                    ? 'bg-gradient-to-r from-[#7C3AED] to-[#6D28D9] text-white shadow-sm'
                    : 'text-[#475569] hover:bg-[#F7F7FB] hover:text-[#111827]'
                }`
              }
            >
              {({ isActive }) => (
                <>
                  <Icon
                    className={`h-4 w-4 shrink-0 ${
                      isActive ? 'text-white' : 'text-[#64748B] group-hover:text-[#111827]'
                    }`}
                    aria-hidden="true"
                  />
                  {(!collapsed || isMobile) && <span className="truncate">{item.label}</span>}
                </>
              )}
            </NavLink>
          );
        })}
      </nav>

      {/* Compact Platform Status Footer */}
      {(!collapsed || isMobile) && (
        <div className="border-t border-[#E5E7EB]/80 p-3">
          <div className="flex items-center gap-2 rounded-full border border-[#E5E7EB] bg-[#F7F7FB] px-3 py-1.5 text-xs font-medium text-[#111827]">
            <span
              className={`h-2 w-2 rounded-full ${
                isOperational ? 'bg-[#16A34A]' : systemError ? 'bg-[#EF4444]' : 'bg-[#F59E0B]'
              }`}
              aria-hidden="true"
            />
            <span className="truncate">
              {isOperational
                ? user?.role === 'PROJECT_ADMIN'
                  ? 'All systems operational'
                  : clientStatusLabel
                : systemError
                  ? 'Backend disconnected'
                  : 'Dependency degraded'}
            </span>
          </div>
          <div className="mt-2 px-1 text-[11px] text-[#94A3B8]">
            v{systemStatus?.version ?? '0.2.0'}
          </div>
        </div>
      )}
    </div>
  );

  return (
    <>
      <aside
        className={`hidden shrink-0 border-r border-[#E5E7EB] bg-[#FFFFFF] transition-all duration-150 lg:block ${
          collapsed ? 'w-[72px]' : 'w-64'
        }`}
      >
        {navContent(false)}
      </aside>

      {mobileOpen ? (
        <div className="fixed inset-0 z-40 flex lg:hidden" role="dialog" aria-modal="true">
          <div
            className="fixed inset-0 bg-[#111827]/30"
            onClick={onCloseMobile}
            aria-hidden="true"
          />
          <aside className="relative z-50 w-64 border-r border-[#E5E7EB] bg-[#FFFFFF]">
            {navContent(true)}
          </aside>
        </div>
      ) : null}
    </>
  );
}
