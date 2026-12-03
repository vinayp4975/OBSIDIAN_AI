import { useState } from 'react';
import { Outlet } from 'react-router-dom';
import { Sidebar } from '../components/layout/Sidebar';
import { TopBar } from '../components/layout/TopBar';
import { useSystemStatus, type SystemStatusState } from '../hooks/useSystemStatus';

export type AppOutletContext = SystemStatusState;

export function AppLayout() {
  const [sidebarCollapsed, setSidebarCollapsed] = useState(false);
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);
  const systemState = useSystemStatus();

  return (
    <div className="flex min-h-screen bg-[#F7F7FB] text-[#111827]">
      <Sidebar
        collapsed={sidebarCollapsed}
        onToggleCollapse={() => setSidebarCollapsed((prev) => !prev)}
        mobileOpen={mobileMenuOpen}
        onCloseMobile={() => setMobileMenuOpen(false)}
        systemStatus={systemState.status}
        monitoring={systemState.monitoring}
        systemError={systemState.error}
      />

      <div className="relative flex min-w-0 flex-1 flex-col overflow-hidden">
        {/* Restrained soft lavender ambient accent matching reference */}
        <div
          className="pointer-events-none absolute right-0 top-0 h-56 w-2/3 bg-[radial-gradient(ellipse_at_top_right,_rgba(124,58,237,0.12),_transparent_70%)]"
          aria-hidden="true"
        />

        <TopBar
          onOpenMobileMenu={() => setMobileMenuOpen(true)}
          systemState={systemState}
        />

        <main className="relative z-10 flex-1 overflow-y-auto px-4 pb-8 pt-1 sm:px-8">
          <Outlet context={systemState} />
        </main>
      </div>
    </div>
  );
}
