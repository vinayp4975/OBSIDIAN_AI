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
    <div className="flex min-h-screen bg-[#09090B] text-[#F4F4F5]">
      <Sidebar
        collapsed={sidebarCollapsed}
        onToggleCollapse={() => setSidebarCollapsed((prev) => !prev)}
        mobileOpen={mobileMenuOpen}
        onCloseMobile={() => setMobileMenuOpen(false)}
      />

      <div className="flex min-w-0 flex-1 flex-col">
        <TopBar
          onOpenMobileMenu={() => setMobileMenuOpen(true)}
          systemState={systemState}
        />

        <main className="flex-1 overflow-y-auto p-4 sm:p-6">
          <Outlet context={systemState} />
        </main>
      </div>
    </div>
  );
}
