import { Building2, Plus, Search, Server, UserPlus } from 'lucide-react';
import { useCallback, useEffect, useState, type FormEvent } from 'react';
import { PageShell } from '../../components/common/PageShell';
import { Drawer } from '../../components/ui/Drawer';
import { EmptyState, ErrorState } from '../../components/ui/EmptyErrorStates';
import { ConfirmDialog, Modal } from '../../components/ui/Modal';
import { StatusBadge } from '../../components/ui/StatusBadge';
import {
  createClientAdminMember,
  createOrganization,
  createTargetEnvironment,
  listOrganizationEnvironments,
  listOrganizationMembers,
  listOrganizations,
  updateMembershipStatus,
  updateOrganization,
} from '../../services/operationsService';
import type { MembershipItem, OrganizationItem, TargetEnvironmentItem } from '../../types/operations';

export function ClientsPage() {
  const [orgs, setOrgs] = useState<OrganizationItem[]>([]);
  const [total, setTotal] = useState(0);
  const [search, setSearch] = useState('');
  const [statusFilter, setStatusFilter] = useState<'all' | 'active' | 'inactive'>('all');
  const [page, setPage] = useState(0);
  const limit = 10;

  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [selectedOrg, setSelectedOrg] = useState<OrganizationItem | null>(null);
  const [members, setMembers] = useState<MembershipItem[]>([]);
  const [environments, setEnvironments] = useState<TargetEnvironmentItem[]>([]);

  const [createOrgOpen, setCreateOrgOpen] = useState(false);
  const [orgKey, setOrgKey] = useState('');
  const [orgName, setOrgName] = useState('');
  const [orgContact, setOrgContact] = useState('');
  const [orgDesc, setOrgDesc] = useState('');

  const [createMemberOpen, setCreateMemberOpen] = useState(false);
  const [memberEmail, setMemberEmail] = useState('');
  const [memberName, setMemberName] = useState('');
  const [memberPassword, setMemberPassword] = useState('');

  const [createEnvOpen, setCreateEnvOpen] = useState(false);
  const [envKey, setEnvKey] = useState('');
  const [envName, setEnvName] = useState('');
  const [envType, setEnvType] = useState<TargetEnvironmentItem['environment_type']>('development');
  const [envUrl, setEnvUrl] = useState('');

  const [confirmToggleOrg, setConfirmToggleOrg] = useState<OrganizationItem | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const [formError, setFormError] = useState<string | null>(null);

  const loadOrganizations = useCallback(async () => {
    setLoading(true);
    try {
      const res = await listOrganizations({
        q: search.trim() || undefined,
        is_active: statusFilter === 'all' ? undefined : statusFilter === 'active',
        limit,
        offset: page * limit,
      });
      setOrgs(res.items);
      setTotal(res.total);
      setError(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load organizations');
    } finally {
      setLoading(false);
    }
  }, [search, statusFilter, page]);

  useEffect(() => {
    void loadOrganizations();
  }, [loadOrganizations]);

  const loadOrgDetails = async (org: OrganizationItem) => {
    setSelectedOrg(org);
    try {
      const [mRes, eRes] = await Promise.all([
        listOrganizationMembers(org.id),
        listOrganizationEnvironments(org.id),
      ]);
      setMembers(mRes.items);
      setEnvironments(eRes.items);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load organization details');
    }
  };

  const handleCreateOrg = async (e: FormEvent) => {
    e.preventDefault();
    setFormError(null);
    setSubmitting(true);
    try {
      await createOrganization({
        org_key: orgKey.trim(),
        name: orgName.trim(),
        contact_email: orgContact.trim() || undefined,
        description: orgDesc.trim() || undefined,
      });
      setCreateOrgOpen(false);
      setOrgKey('');
      setOrgName('');
      setOrgContact('');
      setOrgDesc('');
      await loadOrganizations();
    } catch (err) {
      setFormError(err instanceof Error ? err.message : 'Failed to register organization');
    } finally {
      setSubmitting(false);
    }
  };

  const handleCreateMember = async (e: FormEvent) => {
    e.preventDefault();
    if (!selectedOrg) return;
    setFormError(null);
    setSubmitting(true);
    try {
      await createClientAdminMember(selectedOrg.id, {
        email: memberEmail.trim(),
        display_name: memberName.trim(),
        password: memberPassword,
      });
      setCreateMemberOpen(false);
      setMemberEmail('');
      setMemberName('');
      setMemberPassword('');
      await loadOrgDetails(selectedOrg);
    } catch (err) {
      setFormError(err instanceof Error ? err.message : 'Failed to create Client Admin');
    } finally {
      setSubmitting(false);
    }
  };

  const handleCreateEnv = async (e: FormEvent) => {
    e.preventDefault();
    if (!selectedOrg) return;
    setFormError(null);
    setSubmitting(true);
    try {
      await createTargetEnvironment(selectedOrg.id, {
        environment_key: envKey.trim(),
        name: envName.trim(),
        environment_type: envType,
        base_url: envUrl.trim() || undefined,
      });
      setCreateEnvOpen(false);
      setEnvKey('');
      setEnvName('');
      setEnvUrl('');
      await loadOrgDetails(selectedOrg);
    } catch (err) {
      setFormError(err instanceof Error ? err.message : 'Failed to register environment');
    } finally {
      setSubmitting(false);
    }
  };

  const handleToggleOrgStatus = async () => {
    if (!confirmToggleOrg) return;
    setSubmitting(true);
    try {
      const updated = await updateOrganization(confirmToggleOrg.id, {
        is_active: !confirmToggleOrg.is_active,
      });
      setConfirmToggleOrg(null);
      if (selectedOrg?.id === updated.id) {
        setSelectedOrg(updated);
      }
      await loadOrganizations();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to update organization status');
    } finally {
      setSubmitting(false);
    }
  };

  const handleToggleMembership = async (mem: MembershipItem) => {
    if (!selectedOrg) return;
    try {
      await updateMembershipStatus(selectedOrg.id, mem.id, !mem.membership_is_active);
      await loadOrgDetails(selectedOrg);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to update membership');
    }
  };

  return (
    <PageShell
      eyebrow="CLIENT MANAGEMENT"
      title="Client Organizations"
      description="Register client organizations, Client Admin accounts, and authorized target environments."
      actions={
        <button
          type="button"
          onClick={() => {
            setFormError(null);
            setCreateOrgOpen(true);
          }}
          className="inline-flex items-center gap-2 rounded-xl bg-[#7C3AED] px-4 py-2 text-xs font-medium text-white shadow-xs hover:bg-[#6D28D9]"
        >
          <Plus className="h-4 w-4" />
          Register Organization
        </button>
      }
    >
      {error ? <ErrorState message={error} onRetry={() => void loadOrganizations()} /> : null}

      {/* Search & Filter Bar */}
      <div className="flex flex-col gap-3 rounded-2xl border border-[#E5E7EB]/80 bg-[#FFFFFF] p-4 shadow-xs sm:flex-row sm:items-center sm:justify-between">
        <div className="relative flex-1 max-w-md">
          <Search className="absolute left-3 top-2.5 h-4 w-4 text-[#94A3B8]" />
          <input
            type="search"
            value={search}
            onChange={(e) => {
              setPage(0);
              setSearch(e.target.value);
            }}
            placeholder="Search by organization name or key..."
            className="w-full rounded-xl border border-[#E5E7EB] bg-[#F7F7FB] py-2 pl-9 pr-3 text-xs text-[#111827] placeholder-[#94A3B8] outline-none focus:border-[#7C3AED] focus:bg-[#FFFFFF]"
          />
        </div>
        <div className="flex items-center gap-2 text-xs">
          <select
            value={statusFilter}
            onChange={(e) => {
              setPage(0);
              setStatusFilter(e.target.value as 'all' | 'active' | 'inactive');
            }}
            aria-label="Filter organizations by status"
            className="rounded-xl border border-[#E5E7EB] bg-[#FFFFFF] px-3 py-2 text-xs text-[#111827]"
          >
            <option value="all">All statuses</option>
            <option value="active">Active only</option>
            <option value="inactive">Inactive only</option>
          </select>
        </div>
      </div>

      {/* Organizations Table */}
      {loading ? (
        <div className="h-48 animate-pulse rounded-2xl border border-[#E5E7EB] bg-[#FFFFFF]" />
      ) : orgs.length === 0 ? (
        <EmptyState
          icon={Building2}
          title="No client organizations found"
          description="Register your first client organization to enable isolated infrastructure monitoring and client admin access."
        />
      ) : (
        <div className="overflow-hidden rounded-2xl border border-[#E5E7EB]/80 bg-[#FFFFFF] shadow-xs">
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-[#E5E7EB] bg-[#F7F7FB] text-[#64748B]">
                <tr>
                  <th className="px-5 py-3 font-medium">Organization</th>
                  <th className="px-5 py-3 font-medium">Key</th>
                  <th className="px-5 py-3 font-medium">Contact</th>
                  <th className="px-5 py-3 font-medium">Status</th>
                  <th className="px-5 py-3 text-right font-medium">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#F1F5F9]">
                {orgs.map((org) => (
                  <tr key={org.id} className="hover:bg-[#F7F7FB]/70">
                    <td className="px-5 py-3.5 font-semibold text-[#111827]">{org.name}</td>
                    <td className="px-5 py-3.5 font-mono text-[#64748B]">{org.org_key}</td>
                    <td className="px-5 py-3.5 text-[#64748B]">{org.contact_email || '—'}</td>
                    <td className="px-5 py-3.5">
                      <StatusBadge
                        label={org.is_active ? 'Active' : 'Inactive'}
                        tone={org.is_active ? 'healthy' : 'neutral'}
                      />
                    </td>
                    <td className="px-5 py-3.5 text-right">
                      <div className="inline-flex items-center gap-2">
                        <button
                          type="button"
                          onClick={() => void loadOrgDetails(org)}
                          className="rounded-lg border border-[#E5E7EB] bg-[#FFFFFF] px-2.5 py-1 font-medium text-[#111827] hover:border-[#7C3AED]/40 hover:text-[#7C3AED]"
                        >
                          Manage
                        </button>
                        <button
                          type="button"
                          onClick={() => setConfirmToggleOrg(org)}
                          className="rounded-lg border border-[#E5E7EB] bg-[#FFFFFF] px-2.5 py-1 font-medium text-[#64748B] hover:text-[#111827]"
                        >
                          {org.is_active ? 'Deactivate' : 'Activate'}
                        </button>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {total > limit ? (
            <div className="flex items-center justify-between border-t border-[#E5E7EB] px-5 py-3 text-xs text-[#64748B]">
              <span>
                Showing {page * limit + 1}–{Math.min((page + 1) * limit, total)} of {total}
              </span>
              <div className="flex gap-2">
                <button
                  type="button"
                  disabled={page === 0}
                  onClick={() => setPage((p) => p - 1)}
                  className="rounded-lg border border-[#E5E7EB] px-2.5 py-1 disabled:opacity-40"
                >
                  Previous
                </button>
                <button
                  type="button"
                  disabled={(page + 1) * limit >= total}
                  onClick={() => setPage((p) => p + 1)}
                  className="rounded-lg border border-[#E5E7EB] px-2.5 py-1 disabled:opacity-40"
                >
                  Next
                </button>
              </div>
            </div>
          ) : null}
        </div>
      )}

      {/* Organization Details Drawer */}
      <Drawer
        open={Boolean(selectedOrg)}
        onClose={() => setSelectedOrg(null)}
        title={selectedOrg?.name ?? 'Organization'}
        subtitle={selectedOrg ? `Key: ${selectedOrg.org_key}` : undefined}
      >
        {selectedOrg ? (
          <div className="space-y-6 text-xs">
            <div className="flex items-center justify-between rounded-xl border border-[#E5E7EB] bg-[#F7F7FB] p-3">
              <span className="text-[#64748B]">Organization Status</span>
              <StatusBadge
                label={selectedOrg.is_active ? 'Active' : 'Inactive'}
                tone={selectedOrg.is_active ? 'healthy' : 'neutral'}
              />
            </div>

            {/* Client Admin Members */}
            <div>
              <div className="mb-2 flex items-center justify-between">
                <h3 className="font-semibold text-[#111827]">Client Admin Accounts</h3>
                <button
                  type="button"
                  onClick={() => {
                    setFormError(null);
                    setCreateMemberOpen(true);
                  }}
                  className="inline-flex items-center gap-1 rounded-lg bg-[#F0E9FF] px-2.5 py-1 font-medium text-[#7C3AED] hover:bg-[#E4D5FF]"
                >
                  <UserPlus className="h-3.5 w-3.5" />
                  Add Client Admin
                </button>
              </div>
              {members.length === 0 ? (
                <p className="rounded-xl border border-dashed border-[#E5E7EB] p-4 text-center text-[#64748B]">
                  No Client Admin accounts assigned yet.
                </p>
              ) : (
                <div className="space-y-2">
                  {members.map((m) => (
                    <div
                      key={m.id}
                      className="flex items-center justify-between rounded-xl border border-[#E5E7EB] p-3"
                    >
                      <div>
                        <div className="font-medium text-[#111827]">{m.display_name}</div>
                        <div className="text-[#64748B]">{m.email}</div>
                      </div>
                      <button
                        type="button"
                        onClick={() => void handleToggleMembership(m)}
                        className="rounded-lg border border-[#E5E7EB] px-2.5 py-1 font-medium text-[#64748B] hover:text-[#111827]"
                      >
                        {m.membership_is_active ? 'Disable' : 'Enable'}
                      </button>
                    </div>
                  ))}
                </div>
              )}
            </div>

            {/* Target Environments */}
            <div>
              <div className="mb-2 flex items-center justify-between">
                <h3 className="font-semibold text-[#111827]">Target Environments</h3>
                <button
                  type="button"
                  onClick={() => {
                    setFormError(null);
                    setCreateEnvOpen(true);
                  }}
                  className="inline-flex items-center gap-1 rounded-lg bg-[#F0E9FF] px-2.5 py-1 font-medium text-[#7C3AED] hover:bg-[#E4D5FF]"
                >
                  <Server className="h-3.5 w-3.5" />
                  Add Environment
                </button>
              </div>
              {environments.length === 0 ? (
                <p className="rounded-xl border border-dashed border-[#E5E7EB] p-4 text-center text-[#64748B]">
                  No target environments registered yet.
                </p>
              ) : (
                <div className="space-y-2">
                  {environments.map((env) => (
                    <div
                      key={env.id}
                      className="flex items-center justify-between rounded-xl border border-[#E5E7EB] p-3"
                    >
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
        ) : null}
      </Drawer>

      {/* Register Organization Modal */}
      <Modal
        open={createOrgOpen}
        onClose={() => setCreateOrgOpen(false)}
        title="Register Client Organization"
        description="Create an isolated client organization."
      >
        <form onSubmit={(e) => void handleCreateOrg(e)} className="space-y-3 text-xs">
          {formError ? <p className="text-[#DC2626]">{formError}</p> : null}
          <div>
            <label className="block font-medium text-[#111827]">Organization Key</label>
            <input
              required
              value={orgKey}
              onChange={(e) => setOrgKey(e.target.value)}
              placeholder="acme-corp"
              className="mt-1 w-full rounded-xl border border-[#E5E7EB] px-3 py-2 outline-none focus:border-[#7C3AED]"
            />
          </div>
          <div>
            <label className="block font-medium text-[#111827]">Organization Name</label>
            <input
              required
              value={orgName}
              onChange={(e) => setOrgName(e.target.value)}
              placeholder="Acme Corporation"
              className="mt-1 w-full rounded-xl border border-[#E5E7EB] px-3 py-2 outline-none focus:border-[#7C3AED]"
            />
          </div>
          <div>
            <label className="block font-medium text-[#111827]">Contact Email</label>
            <input
              type="email"
              value={orgContact}
              onChange={(e) => setOrgContact(e.target.value)}
              placeholder="ops@acme.com"
              className="mt-1 w-full rounded-xl border border-[#E5E7EB] px-3 py-2 outline-none focus:border-[#7C3AED]"
            />
          </div>
          <div>
            <label className="block font-medium text-[#111827]">Description</label>
            <textarea
              value={orgDesc}
              onChange={(e) => setOrgDesc(e.target.value)}
              rows={2}
              className="mt-1 w-full rounded-xl border border-[#E5E7EB] px-3 py-2 outline-none focus:border-[#7C3AED]"
            />
          </div>
          <div className="flex justify-end gap-2 pt-2">
            <button
              type="button"
              onClick={() => setCreateOrgOpen(false)}
              className="rounded-xl border border-[#E5E7EB] px-4 py-2 font-medium text-[#64748B]"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={submitting}
              className="rounded-xl bg-[#7C3AED] px-4 py-2 font-medium text-white hover:bg-[#6D28D9]"
            >
              {submitting ? 'Creating...' : 'Create Organization'}
            </button>
          </div>
        </form>
      </Modal>

      {/* Create Client Admin Modal */}
      <Modal
        open={createMemberOpen}
        onClose={() => setCreateMemberOpen(false)}
        title="Add Client Admin Account"
        description={selectedOrg ? `Organization: ${selectedOrg.name}` : undefined}
      >
        <form onSubmit={(e) => void handleCreateMember(e)} className="space-y-3 text-xs">
          {formError ? <p className="text-[#DC2626]">{formError}</p> : null}
          <div>
            <label className="block font-medium text-[#111827]">Display Name</label>
            <input
              required
              value={memberName}
              onChange={(e) => setMemberName(e.target.value)}
              placeholder="Jane Doe"
              className="mt-1 w-full rounded-xl border border-[#E5E7EB] px-3 py-2 outline-none focus:border-[#7C3AED]"
            />
          </div>
          <div>
            <label className="block font-medium text-[#111827]">Email</label>
            <input
              required
              type="email"
              value={memberEmail}
              onChange={(e) => setMemberEmail(e.target.value)}
              placeholder="jane@acme.com"
              className="mt-1 w-full rounded-xl border border-[#E5E7EB] px-3 py-2 outline-none focus:border-[#7C3AED]"
            />
          </div>
          <div>
            <label className="block font-medium text-[#111827]">Initial Password (min 8 chars)</label>
            <input
              required
              minLength={8}
              type="password"
              value={memberPassword}
              onChange={(e) => setMemberPassword(e.target.value)}
              className="mt-1 w-full rounded-xl border border-[#E5E7EB] px-3 py-2 outline-none focus:border-[#7C3AED]"
            />
          </div>
          <div className="flex justify-end gap-2 pt-2">
            <button
              type="button"
              onClick={() => setCreateMemberOpen(false)}
              className="rounded-xl border border-[#E5E7EB] px-4 py-2 font-medium text-[#64748B]"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={submitting}
              className="rounded-xl bg-[#7C3AED] px-4 py-2 font-medium text-white hover:bg-[#6D28D9]"
            >
              {submitting ? 'Creating...' : 'Create Client Admin'}
            </button>
          </div>
        </form>
      </Modal>

      {/* Register Target Environment Modal */}
      <Modal
        open={createEnvOpen}
        onClose={() => setCreateEnvOpen(false)}
        title="Register Target Environment"
        description={selectedOrg ? `Organization: ${selectedOrg.name}` : undefined}
      >
        <form onSubmit={(e) => void handleCreateEnv(e)} className="space-y-3 text-xs">
          {formError ? <p className="text-[#DC2626]">{formError}</p> : null}
          <div>
            <label className="block font-medium text-[#111827]">Environment Key</label>
            <input
              required
              value={envKey}
              onChange={(e) => setEnvKey(e.target.value)}
              placeholder="prod-us-east"
              className="mt-1 w-full rounded-xl border border-[#E5E7EB] px-3 py-2 outline-none focus:border-[#7C3AED]"
            />
          </div>
          <div>
            <label className="block font-medium text-[#111827]">Environment Name</label>
            <input
              required
              value={envName}
              onChange={(e) => setEnvName(e.target.value)}
              placeholder="Production US-East"
              className="mt-1 w-full rounded-xl border border-[#E5E7EB] px-3 py-2 outline-none focus:border-[#7C3AED]"
            />
          </div>
          <div>
            <label className="block font-medium text-[#111827]">Type</label>
            <select
              value={envType}
              onChange={(e) => setEnvType(e.target.value as TargetEnvironmentItem['environment_type'])}
              className="mt-1 w-full rounded-xl border border-[#E5E7EB] px-3 py-2"
            >
              <option value="development">Development</option>
              <option value="testing">Testing</option>
              <option value="demonstration">Demonstration</option>
              <option value="production">Production</option>
            </select>
          </div>
          <div>
            <label className="block font-medium text-[#111827]">Base URL (optional)</label>
            <input
              value={envUrl}
              onChange={(e) => setEnvUrl(e.target.value)}
              placeholder="http://localhost:8080"
              className="mt-1 w-full rounded-xl border border-[#E5E7EB] px-3 py-2 outline-none focus:border-[#7C3AED]"
            />
          </div>
          <div className="flex justify-end gap-2 pt-2">
            <button
              type="button"
              onClick={() => setCreateEnvOpen(false)}
              className="rounded-xl border border-[#E5E7EB] px-4 py-2 font-medium text-[#64748B]"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={submitting}
              className="rounded-xl bg-[#7C3AED] px-4 py-2 font-medium text-white hover:bg-[#6D28D9]"
            >
              {submitting ? 'Registering...' : 'Register Environment'}
            </button>
          </div>
        </form>
      </Modal>

      <ConfirmDialog
        open={Boolean(confirmToggleOrg)}
        onClose={() => setConfirmToggleOrg(null)}
        onConfirm={() => void handleToggleOrgStatus()}
        title={confirmToggleOrg?.is_active ? 'Deactivate Organization?' : 'Activate Organization?'}
        message={
          confirmToggleOrg?.is_active
            ? `Deactivating ${confirmToggleOrg.name} will prevent its Client Admin users from signing in, while preserving all historical operational records.`
            : `Activating ${confirmToggleOrg?.name} will restore Client Admin access.`
        }
        confirmLabel={confirmToggleOrg?.is_active ? 'Deactivate' : 'Activate'}
        busy={submitting}
      />
    </PageShell>
  );
}
