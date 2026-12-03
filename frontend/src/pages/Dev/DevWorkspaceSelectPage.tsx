import { ArrowRight, Building2, LogIn, ShieldCheck } from 'lucide-react';
import { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { useAuth } from '../../context/AuthContext';
import { ApiClientError } from '../../services/apiClient';

export function DevWorkspaceSelectPage() {
  const navigate = useNavigate();
  const { enterDevWorkspace } = useAuth();
  const [busyWorkspace, setBusyWorkspace] = useState<'admin' | 'client' | null>(null);
  const [error, setError] = useState<string | null>(null);

  const handleOpenWorkspace = async (workspace: 'admin' | 'client') => {
    setError(null);
    setBusyWorkspace(workspace);
    try {
      await enterDevWorkspace(workspace);
      navigate(workspace === 'admin' ? '/admin/overview' : '/client/overview', { replace: true });
    } catch (err) {
      if (err instanceof ApiClientError) {
        setError(err.message);
      } else {
        setError('Unable to establish local development session.');
      }
      setBusyWorkspace(null);
    }
  };

  return (
    <div className="flex min-h-screen flex-col items-center justify-center bg-[#F7F7FB] px-4 py-12 text-[#111827]">
      <div className="w-full max-w-md">
        <div className="mb-8 text-center">
          <div className="mb-4 inline-flex items-center gap-2 rounded-full bg-[#F0E9FF] px-3 py-1 text-xs font-medium text-[#7C3AED]">
            <span className="h-1.5 w-1.5 rounded-full bg-[#7C3AED]" aria-hidden="true" />
            Development Mode
          </div>
          <h1 className="text-2xl font-semibold tracking-tight text-[#111827]">OBSIDIAN AI</h1>
          <p className="mt-1 text-sm font-medium text-[#7C3AED]">Incident to Resolution</p>
          <p className="mt-3 text-sm text-[#64748B]">Select your development workspace.</p>
        </div>

        <div className="space-y-3 rounded-2xl border border-[#E5E7EB] bg-[#FFFFFF] p-6 shadow-xs">
          {error ? (
            <div className="rounded-xl border border-[#EF4444]/30 bg-[#EF4444]/5 px-3.5 py-2.5 text-xs text-[#DC2626]">
              {error}
            </div>
          ) : null}

          <button
            type="button"
            disabled={busyWorkspace !== null}
            onClick={() => void handleOpenWorkspace('admin')}
            className="group flex w-full items-center justify-between rounded-xl border border-[#E5E7EB] bg-[#FFFFFF] px-4 py-3.5 text-left transition hover:border-[#7C3AED]/50 hover:bg-[#F7F7FB] disabled:opacity-60"
          >
            <div className="flex items-center gap-3.5">
              <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-[#F0E9FF] text-[#7C3AED]">
                <ShieldCheck className="h-5 w-5" />
              </div>
              <div>
                <div className="text-sm font-semibold text-[#111827]">Project Admin</div>
                <div className="text-xs text-[#64748B]">
                  {busyWorkspace === 'admin' ? 'Starting session...' : 'Open platform workspace.'}
                </div>
              </div>
            </div>
            <ArrowRight className="h-4 w-4 text-[#64748B] transition group-hover:translate-x-0.5 group-hover:text-[#7C3AED]" />
          </button>

          <button
            type="button"
            disabled={busyWorkspace !== null}
            onClick={() => void handleOpenWorkspace('client')}
            className="group flex w-full items-center justify-between rounded-xl border border-[#E5E7EB] bg-[#FFFFFF] px-4 py-3.5 text-left transition hover:border-[#7C3AED]/50 hover:bg-[#F7F7FB] disabled:opacity-60"
          >
            <div className="flex items-center gap-3.5">
              <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-[#F0E9FF] text-[#7C3AED]">
                <Building2 className="h-5 w-5" />
              </div>
              <div>
                <div className="text-sm font-semibold text-[#111827]">Client Admin</div>
                <div className="text-xs text-[#64748B]">
                  {busyWorkspace === 'client' ? 'Starting session...' : 'Open client workspace.'}
                </div>
              </div>
            </div>
            <ArrowRight className="h-4 w-4 text-[#64748B] transition group-hover:translate-x-0.5 group-hover:text-[#7C3AED]" />
          </button>

          <button
            type="button"
            disabled={busyWorkspace !== null}
            onClick={() => navigate('/login')}
            className="group flex w-full items-center justify-between rounded-xl border border-[#E5E7EB] bg-[#FFFFFF] px-4 py-3.5 text-left transition hover:border-[#7C3AED]/50 hover:bg-[#F7F7FB] disabled:opacity-60"
          >
            <div className="flex items-center gap-3.5">
              <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-[#F7F7FB] text-[#64748B]">
                <LogIn className="h-5 w-5" />
              </div>
              <div>
                <div className="text-sm font-semibold text-[#111827]">Sign In</div>
                <div className="text-xs text-[#64748B]">Open the existing login page.</div>
              </div>
            </div>
            <ArrowRight className="h-4 w-4 text-[#64748B] transition group-hover:translate-x-0.5 group-hover:text-[#7C3AED]" />
          </button>
        </div>

        <p className="mt-5 text-center text-xs text-[#64748B]">
          Local loopback development access only. Disabled in production.
        </p>
      </div>
    </div>
  );
}
