import { useEffect, useState, type FormEvent } from 'react';
import { useNavigate, useOutletContext } from 'react-router-dom';
import { PageShell } from '../../components/common/PageShell';
import { StatusBadge } from '../../components/ui/StatusBadge';
import { useAuth } from '../../context/AuthContext';
import type { AppOutletContext } from '../../layouts/AppLayout';
import {
  changePassword,
  listOrganizationEnvironments,
} from '../../services/operationsService';
import type { TargetEnvironmentItem } from '../../types/operations';

export function ClientSettingsPage() {
  const { user, organizations, activeOrgId, logout } = useAuth();
  const { status, error } = useOutletContext<AppOutletContext>();
  const navigate = useNavigate();

  const [environments, setEnvironments] = useState<TargetEnvironmentItem[]>([]);
  const [currentPassword, setCurrentPassword] = useState('');
  const [newPassword, setNewPassword] = useState('');
  const [saving, setSaving] = useState(false);
  const [feedback, setFeedback] = useState<{ type: 'ok' | 'err'; text: string } | null>(null);

  const activeOrg = organizations.find((o) => o.id === activeOrgId) ?? organizations[0];

  useEffect(() => {
    if (!activeOrgId) return;
    void listOrganizationEnvironments(activeOrgId)
      .then((res) => setEnvironments(res.items))
      .catch(() => setEnvironments([]));
  }, [activeOrgId]);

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
      eyebrow="ORGANIZATION & ACCOUNT"
      title="Client Settings"
      description="Organization profile, authorized environments, and account security."
    >
      <div className="grid grid-cols-1 gap-5 lg:grid-cols-2">
        <section className="rounded-2xl border border-[#E5E7EB]/80 bg-[#FFFFFF] p-6 shadow-xs">
          <h2 className="text-sm font-semibold text-[#111827]">Organization &amp; Environments</h2>
          <div className="mt-4 space-y-3 text-xs">
            <div className="rounded-xl border border-[#E5E7EB] bg-[#F7F7FB] p-3">
              <div className="text-[#64748B]">Organization</div>
              <div className="mt-0.5 font-semibold text-[#111827]">
                {activeOrg ? `${activeOrg.name} (${activeOrg.org_key})` : 'Unassigned'}
              </div>
            </div>
            <div className="flex items-center justify-between rounded-xl border border-[#E5E7EB] p-3">
              <span className="text-[#64748B]">Connection Status</span>
              <StatusBadge
                label={error ? 'Offline' : status?.backend.status === 'healthy' ? 'Connected' : 'Degraded'}
                tone={error ? 'critical' : 'healthy'}
              />
            </div>
            <div>
              <div className="mb-2 font-medium text-[#111827]">Authorized Environments ({environments.length})</div>
              {environments.length === 0 ? (
                <p className="rounded-xl border border-dashed border-[#E5E7EB] p-3 text-[#64748B]">
                  No target environments assigned yet.
                </p>
              ) : (
                <div className="space-y-2">
                  {environments.map((env) => (
                    <div key={env.id} className="flex items-center justify-between rounded-xl border border-[#E5E7EB] p-3">
                      <div>
                        <div className="font-medium text-[#111827]">{env.name}</div>
                        <div className="font-mono text-[11px] text-[#64748B]">
                          {env.environment_key} · {env.environment_type}
                        </div>
                      </div>
                      <StatusBadge label={env.connection_status.replace(/_/g, ' ')} tone="neutral" />
                    </div>
                  ))}
                </div>
              )}
            </div>
          </div>
        </section>

        <section className="rounded-2xl border border-[#E5E7EB]/80 bg-[#FFFFFF] p-6 shadow-xs">
          <h2 className="text-sm font-semibold text-[#111827]">Account &amp; Security</h2>
          <div className="mt-3 rounded-xl border border-[#E5E7EB] bg-[#F7F7FB] p-3 text-xs">
            <div className="font-semibold text-[#111827]">{user?.display_name}</div>
            <div className="text-[#64748B]">{user?.email} · Client Admin</div>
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
