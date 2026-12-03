import { useEffect, useState, type FormEvent } from 'react';
import { useNavigate, useOutletContext } from 'react-router-dom';
import { PageShell } from '../../components/common/PageShell';
import { StatusBadge } from '../../components/ui/StatusBadge';
import { useAuth } from '../../context/AuthContext';
import type { AppOutletContext } from '../../layouts/AppLayout';
import {
  fetchNotificationPreferences,
  updateNotificationPreferences,
  type NotificationPreferenceData,
} from '../../services/integrationService';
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
  const [prefs, setPrefs] = useState<NotificationPreferenceData>({
    in_app_enabled: true,
    email_enabled: false,
    email_address: '',
    min_severity: 'low',
    investigation_notifications: true,
    integration_notifications: true,
    recovery_notifications: true,
  });
  const [emailProviderStatus, setEmailProviderStatus] = useState<string>('unconfigured');
  const [savingPrefs, setSavingPrefs] = useState(false);
  const [prefsSavedMsg, setPrefsSavedMsg] = useState<string | null>(null);

  const activeOrg = organizations.find((o) => o.id === activeOrgId) ?? organizations[0];

  useEffect(() => {
    if (!activeOrgId) return;
    void Promise.all([
      listOrganizationEnvironments(activeOrgId).catch(() => ({ items: [] })),
      fetchNotificationPreferences(activeOrgId).catch(() => null),
    ]).then(([envRes, prefRes]) => {
      setEnvironments(envRes.items);
      if (prefRes) {
        setPrefs(prefRes.preferences);
        setEmailProviderStatus(prefRes.email_provider.status);
      }
    });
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

        {/* Notification Preferences */}
        <section className="rounded-2xl border border-[#E5E7EB]/80 bg-[#FFFFFF] p-6 shadow-xs lg:col-span-2">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <h2 className="text-sm font-semibold text-[#111827]">Notification Preferences</h2>
              <p className="text-xs text-[#64748B]">
                Configure in-app incident alerts, severity thresholds, and optional email delivery.
              </p>
            </div>
            <StatusBadge
              label={`Email Provider: ${emailProviderStatus}`}
              tone={emailProviderStatus === 'configured' ? 'healthy' : 'neutral'}
            />
          </div>

          <form
            onSubmit={async (e) => {
              e.preventDefault();
              setSavingPrefs(true);
              setPrefsSavedMsg(null);
              try {
                await updateNotificationPreferences({
                  ...prefs,
                  email_address: prefs.email_address?.trim() || null,
                  organization_id: activeOrgId ?? undefined,
                });
                setPrefsSavedMsg('Notification preferences saved.');
              } finally {
                setSavingPrefs(false);
              }
            }}
            className="mt-4 grid grid-cols-1 gap-4 text-xs md:grid-cols-2"
          >
            <div className="space-y-2.5">
              <label className="flex items-center gap-2 text-[#111827]">
                <input
                  type="checkbox"
                  checked={prefs.in_app_enabled}
                  onChange={(e) => setPrefs((p) => ({ ...p, in_app_enabled: e.target.checked }))}
                />
                <span>In-app incident &amp; operational notifications</span>
              </label>
              <label className="flex items-center gap-2 text-[#111827]">
                <input
                  type="checkbox"
                  checked={prefs.investigation_notifications}
                  onChange={(e) => setPrefs((p) => ({ ...p, investigation_notifications: e.target.checked }))}
                />
                <span>AI investigation completion &amp; failure alerts</span>
              </label>
              <label className="flex items-center gap-2 text-[#111827]">
                <input
                  type="checkbox"
                  checked={prefs.integration_notifications}
                  onChange={(e) => setPrefs((p) => ({ ...p, integration_notifications: e.target.checked }))}
                />
                <span>Integration connectivity &amp; stale monitoring alerts</span>
              </label>
              <label className="flex items-center gap-2 text-[#111827]">
                <input
                  type="checkbox"
                  checked={prefs.recovery_notifications}
                  onChange={(e) => setPrefs((p) => ({ ...p, recovery_notifications: e.target.checked }))}
                />
                <span>Service health restoration &amp; future recovery alerts</span>
              </label>
            </div>

            <div className="space-y-3">
              <label className="block">
                <span className="font-medium text-[#111827]">Minimum Notification Severity</span>
                <select
                  value={prefs.min_severity}
                  onChange={(e) =>
                    setPrefs((p) => ({ ...p, min_severity: e.target.value as NotificationPreferenceData['min_severity'] }))
                  }
                  className="mt-1 w-full rounded-xl border border-[#E5E7EB] px-3 py-2"
                >
                  <option value="low">Low (all alerts)</option>
                  <option value="medium">Medium and above</option>
                  <option value="high">High and Critical</option>
                  <option value="critical">Critical only</option>
                </select>
              </label>

              <label className="flex items-center gap-2 text-[#111827]">
                <input
                  type="checkbox"
                  checked={prefs.email_enabled}
                  onChange={(e) => setPrefs((p) => ({ ...p, email_enabled: e.target.checked }))}
                />
                <span>Enable email notifications (requires configured SMTP)</span>
              </label>

              {prefs.email_enabled ? (
                <input
                  type="email"
                  value={prefs.email_address ?? ''}
                  onChange={(e) => setPrefs((p) => ({ ...p, email_address: e.target.value }))}
                  placeholder="alerts@organization.com"
                  className="w-full rounded-xl border border-[#E5E7EB] px-3 py-2"
                />
              ) : null}

              <div className="flex items-center justify-between pt-1">
                <span className="text-[11px] text-[#15803D]">{prefsSavedMsg}</span>
                <button
                  type="submit"
                  disabled={savingPrefs}
                  className="rounded-xl bg-[#7C3AED] px-4 py-2 font-medium text-white hover:bg-[#6D28D9]"
                >
                  {savingPrefs ? 'Saving...' : 'Save Preferences'}
                </button>
              </div>
            </div>
          </form>
        </section>
      </div>
    </PageShell>
  );
}
