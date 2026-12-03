import { ChevronLeft, ChevronRight, Shield, X } from 'lucide-react';
import { NavLink } from 'react-router-dom';
import { getNavigationForRole } from '../../config/navigation';
import { useAuth } from '../../context/AuthContext';

interface SidebarProps {
  collapsed: boolean;
  onToggleCollapse: () => void;
  mobileOpen: boolean;
  onCloseMobile: () => void;
}

export function Sidebar({
  collapsed,
  onToggleCollapse,
  mobileOpen,
  onCloseMobile,
}: SidebarProps) {
  const { user } = useAuth();
  const navItems = getNavigationForRole(user?.role);
  const homePath = user?.role === 'PROJECT_ADMIN' ? '/admin/overview' : '/client/overview';

  const navContent = (isMobile: boolean) => (
    <div className="flex h-full flex-col bg-[#111318]">
      <div className="flex h-14 items-center justify-between border-b border-[#272B35] px-4">
        <div className="flex items-center gap-2.5 overflow-hidden">
          <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-md border border-[#6366F1]/40 bg-[#6366F1]/15 text-[#6366F1]">
            <Shield className="h-4 w-4" aria-hidden="true" />
          </div>
          {(!collapsed || isMobile) && (
            <div className="min-w-0">
              <div className="truncate text-sm font-semibold tracking-wider text-[#F4F4F5]">
                OBSIDIAN AI
              </div>
              <div className="truncate text-[11px] text-[#A1A1AA]">Incident Command</div>
            </div>
          )}
        </div>

        {isMobile ? (
          <button
            type="button"
            onClick={onCloseMobile}
            className="rounded-md p-1.5 text-[#A1A1AA] hover:bg-[#16191F] hover:text-[#F4F4F5]"
            aria-label="Close navigation menu"
          >
            <X className="h-4 w-4" />
          </button>
        ) : (
          <button
            type="button"
            onClick={onToggleCollapse}
            className="hidden rounded-md p-1.5 text-[#A1A1AA] hover:bg-[#16191F] hover:text-[#F4F4F5] lg:inline-flex"
            aria-label={collapsed ? 'Expand sidebar' : 'Collapse sidebar'}
            title={collapsed ? 'Expand sidebar' : 'Collapse sidebar'}
          >
            {collapsed ? <ChevronRight className="h-4 w-4" /> : <ChevronLeft className="h-4 w-4" />}
          </button>
        )}
      </div>

      <nav className="flex-1 space-y-1 overflow-y-auto p-3" aria-label="Primary Navigation">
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
                `group flex items-center gap-3 rounded-md px-3 py-2 text-sm font-medium transition-colors ${
                  isActive
                    ? 'border border-[#6366F1]/30 bg-[#6366F1]/15 text-[#F4F4F5]'
                    : 'border border-transparent text-[#A1A1AA] hover:bg-[#16191F] hover:text-[#F4F4F5]'
                }`
              }
            >
              {({ isActive }) => (
                <>
                  <Icon
                    className={`h-4 w-4 shrink-0 ${
                      isActive ? 'text-[#22D3EE]' : 'text-[#A1A1AA] group-hover:text-[#F4F4F5]'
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

      {(!collapsed || isMobile) && (
        <div className="border-t border-[#272B35] p-3 text-xs text-[#A1A1AA]">
          <div className="flex items-center justify-between">
            <span>Stage 2A Auth &amp; RBAC</span>
            <span className="font-mono text-[#F4F4F5]">v0.2.0</span>
          </div>
        </div>
      )}
    </div>
  );

  return (
    <>
      <aside
        className={`hidden shrink-0 border-r border-[#272B35] transition-all duration-150 lg:block ${
          collapsed ? 'w-16' : 'w-64'
        }`}
      >
        {navContent(false)}
      </aside>

      {mobileOpen ? (
        <div className="fixed inset-0 z-40 flex lg:hidden" role="dialog" aria-modal="true">
          <div
            className="fixed inset-0 bg-black/70"
            onClick={onCloseMobile}
            aria-hidden="true"
          />
          <aside className="relative z-50 w-64 border-r border-[#272B35]">
            {navContent(true)}
          </aside>
        </div>
      ) : null}
    </>
  );
}
