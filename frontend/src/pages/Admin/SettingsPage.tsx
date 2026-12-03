import { useState, type FormEvent } from 'react';
import { useNavigate, useOutletContext } from 'react-router-dom';
import { PageShell } from '../../components/common/PageShell';
import { StatusBadge } from '../../components/ui/StatusBadge';
import { useAuth } from '../../context/AuthContext';
import type { AppOutletContext } from '../../layouts/AppLayout';
import { changePassword } from '../../services/operationsService';

export function SettingsPage() {
  const { user, logout } = useAuth();
  const { status, monitoring, error } = useOutletContext<AppOutletContext>();
  const navigate = useNavigate();

  const [currentPassword, setCurrentPassword] = useState('');
  const [newPassword, setNewPassword] = useState('');
  const [saving, setSaving] = useState(false);
  const [feedback, setFeedback] = useState<{ type: 'ok' | 'err'; text: string } | null>(null);

  const handlePasswordChange = async (e: FormEvent) => {
    e.preventDefault();
    setFeedback(null);
    setSaving(true);
    try {
      await changePassword(currentPassword, newPassword);
      setCurrentPassword('');
      setNewPassword('');
      setFeedback({ type: 'ok', text: 'Password updated successfully.' });
    } catch (err) {
      setFeedback({
        type: 'err',
        text: err instanceof Error ? err.message : 'Unable to update password',
      });
    } finally {
      setSaving(false);
    }
  };

  return (
    <PageShell
      eyebrow="PLATFORM & ACCOUNT"
      title="Settings"
      description="Platform diagnostics, dependency status, and authenticated account controls."
    >
      <div className="grid grid-cols-1 gap-5 lg:grid-cols-2">
        {/* Platform Diagnostics */}
        <section className="rounded-2xl border border-[#E5E7EB]/80 bg-[#FFFFFF] p-6 shadow-xs">
          <h2 className="text-sm font-semibold text-[#111827]">System Diagnostics</h2>
          <div className="mt-4 space-y-3 text-xs">
            <div className="flex items-center justify-between rounded-xl border border-[#E5E7EB] p-3">
              <span className="text-[#64748B]">Backend Service</span>
              <StatusBadge
                label={error ? 'Unavailable' : status?.backend.status ?? 'Checking'}
                tone={error ? 'critical' : 'healthy'}
              />
            </div>
            <div className="flex items-center justify-between rounded-xl border border-[#E5E7EB] p-3">
              <span className="text-[#64748B]">PostgreSQL Database</span>
              <StatusBadge
                label={status?.database.status ?? 'Unknown'}
                tone={status?.database.status === 'healthy' ? 'healthy' : 'warning'}
              />
            </div>
            <div className="flex items-center justify-between rounded-xl border border-[#E5E7EB] p-3">
              <span className="text-[#64748B]">AI Provider</span>
              <StatusBadge
                label={status?.aiProvider.status ?? 'unconfigured'}
                tone={status?.aiProvider.status === 'configured' ? 'healthy' : 'neutral'}
              />
            </div>
            <div className="flex items-center justify-between rounded-xl border border-[#E5E7EB] p-3">
              <span className="text-[#64748B]">Target Environment</span>
              <StatusBadge label={status?.targetEnvironment.status ?? 'unconfigured'} tone="neutral" />
            </div>
            <div className="flex items-center justify-between rounded-xl border border-[#E5E7EB] p-3">
              <span className="text-[#64748B]">Application Version</span>
              <span className="font-mono font-medium text-[#111827]">v{status?.version ?? '0.2.0'}</span>
            </div>
          </div>

          <h2 className="mt-6 text-sm font-semibold text-[#111827]">Monitoring Diagnostics</h2>
          <div className="mt-3 space-y-2.5 text-xs">
            <div className="flex items-center justify-between rounded-xl border border-[#E5E7EB] p-3">
              <span className="text-[#64748B]">Engine Status</span>
              <StatusBadge
                label={monitoring?.running ? 'Running' : monitoring?.enabled ? 'Stopped' : 'Disabled'}
                tone={monitoring?.running ? 'healthy' : 'warning'}
              />
            </div>
            <div className="flex items-center justify-between rounded-xl border border-[#E5E7EB] p-3">
              <span className="text-[#64748B]">Data Freshness</span>
              <StatusBadge
                label={monitoring?.freshness_status ?? 'unknown'}
                tone={monitoring?.freshness_status === 'fresh' ? 'healthy' : 'neutral'}
              />
            </div>
            <div className="flex items-center justify-between rounded-xl border border-[#E5E7EB] p-3">
              <span className="text-[#64748B]">Check Interval</span>
              <span className="font-medium text-[#111827]">
                {monitoring ? `${monitoring.interval_seconds}s` : '—'}
              </span>
            </div>
            <div className="flex items-center justify-between rounded-xl border border-[#E5E7EB] p-3">
              <span className="text-[#64748B]">Active Monitored Services</span>
              <span className="font-medium text-[#111827]">
                {monitoring?.active_monitored_services ?? 0}
              </span>
            </div>
            <div className="flex items-center justify-between rounded-xl border border-[#E5E7EB] p-3">
              <span className="text-[#64748B]">Failed Collectors (Last Cycle)</span>
              <span className="font-medium text-[#111827]">
                {monitoring?.failed_collectors_last_cycle ?? 0}
              </span>
            </div>
            <div className="flex items-center justify-between rounded-xl border border-[#E5E7EB] p-3">
              <span className="text-[#64748B]">Last Completed Cycle</span>
              <span className="font-medium text-[#111827]">
                {monitoring?.last_cycle_completed_at
                  ? new Date(monitoring.last_cycle_completed_at).toLocaleTimeString()
                  : 'Pending'}
              </span>
            </div>
          </div>
        </section>

        {/* Account & Password */}
        <section className="rounded-2xl border border-[#E5E7EB]/80 bg-[#FFFFFF] p-6 shadow-xs">
          <h2 className="text-sm font-semibold text-[#111827]">Account &amp; Security</h2>
          <div className="mt-3 rounded-xl border border-[#E5E7EB] bg-[#F7F7FB] p-3 text-xs">
            <div className="font-semibold text-[#111827]">{user?.display_name}</div>
            <div className="text-[#64748B]">{user?.email} · {user?.role}</div>
          </div>

          <form onSubmit={(e) => void handlePasswordChange(e)} className="mt-4 space-y-3 text-xs">
            {feedback ? (
              <div
                className={`rounded-xl px-3 py-2 font-medium ${
                  feedback.type === 'ok'
                    ? 'bg-[#16A34A]/10 text-[#15803D]'
                    : 'bg-[#EF4444]/10 text-[#DC2626]'
                }`}
              >
                {feedback.text}
              </div>
            ) : null}
            <div>
              <label className="block font-medium text-[#111827]">Current Password</label>
              <input
                required
                type="password"
                value={currentPassword}
                onChange={(e) => setCurrentPassword(e.target.value)}
                className="mt-1 w-full rounded-xl border border-[#E5E7EB] px-3 py-2 outline-none focus:border-[#7C3AED]"
              />
            </div>
            <div>
              <label className="block font-medium text-[#111827]">New Password (min 8 chars)</label>
              <input
                required
                minLength={8}
                type="password"
                value={newPassword}
                onChange={(e) => setNewPassword(e.target.value)}
                className="mt-1 w-full rounded-xl border border-[#E5E7EB] px-3 py-2 outline-none focus:border-[#7C3AED]"
              />
            </div>
            <div className="flex items-center justify-between pt-2">
              <button
                type="button"
                onClick={async () => {
                  await logout();
                  navigate('/login', { replace: true });
                }}
                className="rounded-xl border border-[#E5E7EB] px-4 py-2 font-medium text-[#DC2626] hover:bg-[#EF4444]/5"
              >
                Sign out
              </button>
              <button
                type="submit"
                disabled={saving}
                className="rounded-xl bg-[#7C3AED] px-4 py-2 font-medium text-white hover:bg-[#6D28D9]"
              >
                {saving ? 'Updating...' : 'Update Password'}
              </button>
            </div>
          </form>
        </section>
      </div>
    </PageShell>
  );
}
