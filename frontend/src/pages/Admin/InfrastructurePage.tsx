import { GitBranch, Plus, Server } from 'lucide-react';
import { useCallback, useEffect, useState, type FormEvent } from 'react';
import { PageShell } from '../../components/common/PageShell';
import { TopologyGraph } from '../../components/infrastructure/TopologyGraph';
import { Drawer } from '../../components/ui/Drawer';
import { EmptyState, ErrorState } from '../../components/ui/EmptyErrorStates';
import { Modal } from '../../components/ui/Modal';
import { StatusBadge } from '../../components/ui/StatusBadge';
import {
  createService,
  createServiceDependency,
  fetchTopology,
  listOrganizations,
  listServices,
} from '../../services/operationsService';
import type { OrganizationItem, ServiceDependencyItem, ServiceItem, TopologyData } from '../../types/operations';

export function InfrastructurePage() {
  const [orgs, setOrgs] = useState<OrganizationItem[]>([]);
  const [selectedOrgId, setSelectedOrgId] = useState<string>('');
  const [services, setServices] = useState<ServiceItem[]>([]);
  const [topology, setTopology] = useState<TopologyData>({ services: [], dependencies: [] });
  const [selectedService, setSelectedService] = useState<ServiceItem | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [createSvcOpen, setCreateSvcOpen] = useState(false);
  const [svcKey, setSvcKey] = useState('');
  const [svcName, setSvcName] = useState('');
  const [svcType, setSvcType] = useState<ServiceItem['service_type']>('api');
  const [svcCrit, setSvcCrit] = useState<ServiceItem['criticality']>('medium');
  const [svcOrgId, setSvcOrgId] = useState('');

  const [depOpen, setDepOpen] = useState(false);
  const [depTargetId, setDepTargetId] = useState('');
  const [depType, setDepType] = useState<ServiceDependencyItem['dependency_type']>('hard');

  const [submitting, setSubmitting] = useState(false);
  const [formError, setFormError] = useState<string | null>(null);

  const loadAll = useCallback(async () => {
    setLoading(true);
    try {
      const [orgRes, svcRes, topoRes] = await Promise.all([
        listOrganizations({ limit: 100 }),
        listServices({ organization_id: selectedOrgId || undefined, limit: 100 }),
        fetchTopology(selectedOrgId || undefined),
      ]);
      setOrgs(orgRes.items);
      setServices(svcRes.items);
      setTopology(topoRes);
      setError(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load infrastructure');
    } finally {
      setLoading(false);
    }
  }, [selectedOrgId]);

  useEffect(() => {
    void loadAll();
  }, [loadAll]);

  const handleCreateService = async (e: FormEvent) => {
    e.preventDefault();
    setFormError(null);
    setSubmitting(true);
    try {
      await createService({
        organization_id: svcOrgId || selectedOrgId || undefined,
        service_key: svcKey.trim(),
        name: svcName.trim(),
        service_type: svcType,
        criticality: svcCrit,
      });
      setCreateSvcOpen(false);
      setSvcKey('');
      setSvcName('');
      await loadAll();
    } catch (err) {
      setFormError(err instanceof Error ? err.message : 'Failed to register service');
    } finally {
      setSubmitting(false);
    }
  };

  const handleAddDependency = async (e: FormEvent) => {
    e.preventDefault();
    if (!selectedService || !depTargetId) return;
    setFormError(null);
    setSubmitting(true);
    try {
      await createServiceDependency(selectedService.id, {
        depends_on_service_id: depTargetId,
        dependency_type: depType,
        criticality: 'medium',
      });
      setDepOpen(false);
      setDepTargetId('');
      await loadAll();
    } catch (err) {
      setFormError(err instanceof Error ? err.message : 'Failed to register dependency');
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <PageShell
      eyebrow="INFRASTRUCTURE"
      title="Services & Topology"
      description="Manage registered services, dependency relationships, and observed health states."
      actions={
        <button
          type="button"
          onClick={() => {
            setFormError(null);
            setCreateSvcOpen(true);
          }}
          className="inline-flex items-center gap-2 rounded-xl bg-[#7C3AED] px-4 py-2 text-xs font-medium text-white shadow-xs hover:bg-[#6D28D9]"
        >
          <Plus className="h-4 w-4" />
          Register Service
        </button>
      }
    >
      {error ? <ErrorState message={error} onRetry={() => void loadAll()} /> : null}

      <div className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-[#E5E7EB]/80 bg-[#FFFFFF] p-4 shadow-xs">
        <div className="flex items-center gap-2 text-xs">
          <span className="font-medium text-[#64748B]">Organization Scope:</span>
          <select
            value={selectedOrgId}
            onChange={(e) => setSelectedOrgId(e.target.value)}
            aria-label="Filter by organization"
            className="rounded-xl border border-[#E5E7EB] bg-[#FFFFFF] px-3 py-1.5 text-xs text-[#111827]"
          >
            <option value="">All organizations</option>
            {orgs.map((o) => (
              <option key={o.id} value={o.id}>
                {o.name}
              </option>
            ))}
          </select>
        </div>
        <div className="text-xs text-[#64748B]">
          {services.length} services · {topology.dependencies.length} dependencies
        </div>
      </div>

      {/* Interactive Topology */}
      <section className="rounded-2xl border border-[#E5E7EB]/80 bg-[#FFFFFF] p-5 shadow-xs">
        <h2 className="mb-3 text-sm font-semibold text-[#111827]">Service Dependency Topology</h2>
        <TopologyGraph
          topology={topology}
          onSelectService={(svc) => setSelectedService(svc)}
          heightClass="h-72"
        />
      </section>

      {/* Services Table */}
      {loading ? (
        <div className="h-40 animate-pulse rounded-2xl border border-[#E5E7EB] bg-[#FFFFFF]" />
      ) : services.length === 0 ? (
        <EmptyState
          icon={Server}
          title="No services registered"
          description="Register services and dependencies to build your infrastructure topology."
        />
      ) : (
        <div className="overflow-hidden rounded-2xl border border-[#E5E7EB]/80 bg-[#FFFFFF] shadow-xs">
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-[#E5E7EB] bg-[#F7F7FB] text-[#64748B]">
                <tr>
                  <th className="px-5 py-3 font-medium">Service</th>
                  <th className="px-5 py-3 font-medium">Type</th>
                  <th className="px-5 py-3 font-medium">Criticality</th>
                  <th className="px-5 py-3 font-medium">Health</th>
                  <th className="px-5 py-3 font-medium">Last Checked</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#F1F5F9]">
                {services.map((svc) => (
                  <tr
                    key={svc.id}
                    onClick={() => setSelectedService(svc)}
                    className="cursor-pointer hover:bg-[#F7F7FB]/70"
                  >
                    <td className="px-5 py-3.5">
                      <div className="font-semibold text-[#111827]">{svc.name}</div>
                      <div className="font-mono text-[11px] text-[#64748B]">{svc.service_key}</div>
                    </td>
                    <td className="px-5 py-3.5 capitalize text-[#64748B]">{svc.service_type}</td>
                    <td className="px-5 py-3.5 capitalize text-[#111827]">{svc.criticality}</td>
                    <td className="px-5 py-3.5">
                      <StatusBadge
                        label={svc.health_status}
                        tone={
                          svc.health_status === 'healthy'
                            ? 'healthy'
                            : svc.health_status === 'degraded'
                              ? 'warning'
                              : svc.health_status === 'unknown'
                                ? 'neutral'
                                : 'critical'
                        }
                      />
                    </td>
                    <td className="px-5 py-3.5 text-[#64748B]">
                      {svc.last_checked_at ? new Date(svc.last_checked_at).toLocaleString() : 'Never'}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* Service Details Drawer */}
      <Drawer
        open={Boolean(selectedService)}
        onClose={() => setSelectedService(null)}
        title={selectedService?.name ?? 'Service Details'}
        subtitle={selectedService?.service_key}
      >
        {selectedService ? (
          <div className="space-y-5 text-xs">
            <div className="grid grid-cols-3 gap-2">
              {['CPU Utilization', 'Memory Utilization', 'API Latency'].map((label) => (
                <div key={label} className="rounded-xl border border-[#E5E7EB] bg-[#F7F7FB] p-3">
                  <div className="text-[11px] text-[#64748B]">{label}</div>
                  <div className="mt-1 font-semibold text-[#111827]">—</div>
                  <div className="text-[10px] text-[#94A3B8]">Awaiting telemetry</div>
                </div>
              ))}
            </div>

            <button
              type="button"
              onClick={() => {
                setFormError(null);
                setDepOpen(true);
              }}
              className="inline-flex w-full items-center justify-center gap-2 rounded-xl border border-[#E5E7EB] bg-[#FFFFFF] px-4 py-2 font-medium text-[#111827] hover:border-[#7C3AED]/40 hover:text-[#7C3AED]"
            >
              <GitBranch className="h-4 w-4" />
              Add Dependency
            </button>
          </div>
        ) : null}
      </Drawer>

      {/* Register Service Modal */}
      <Modal open={createSvcOpen} onClose={() => setCreateSvcOpen(false)} title="Register Service">
        <form onSubmit={(e) => void handleCreateService(e)} className="space-y-3 text-xs">
          {formError ? <p className="text-[#DC2626]">{formError}</p> : null}
          <div>
            <label className="block font-medium text-[#111827]">Organization</label>
            <select
              value={svcOrgId}
              onChange={(e) => setSvcOrgId(e.target.value)}
              className="mt-1 w-full rounded-xl border border-[#E5E7EB] px-3 py-2"
            >
              <option value="">Platform / Unassigned</option>
              {orgs.map((o) => (
                <option key={o.id} value={o.id}>
                  {o.name}
                </option>
              ))}
            </select>
          </div>
          <div>
            <label className="block font-medium text-[#111827]">Service Key</label>
            <input
              required
              value={svcKey}
              onChange={(e) => setSvcKey(e.target.value)}
              placeholder="orders-api"
              className="mt-1 w-full rounded-xl border border-[#E5E7EB] px-3 py-2"
            />
          </div>
          <div>
            <label className="block font-medium text-[#111827]">Service Name</label>
            <input
              required
              value={svcName}
              onChange={(e) => setSvcName(e.target.value)}
              placeholder="Orders API"
              className="mt-1 w-full rounded-xl border border-[#E5E7EB] px-3 py-2"
            />
          </div>
          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="block font-medium text-[#111827]">Type</label>
              <select
                value={svcType}
                onChange={(e) => setSvcType(e.target.value as ServiceItem['service_type'])}
                className="mt-1 w-full rounded-xl border border-[#E5E7EB] px-3 py-2"
              >
                <option value="application">Application</option>
                <option value="api">API</option>
                <option value="database">Database</option>
                <option value="worker">Worker</option>
                <option value="gateway">Gateway</option>
                <option value="cache">Cache</option>
              </select>
            </div>
            <div>
              <label className="block font-medium text-[#111827]">Criticality</label>
              <select
                value={svcCrit}
                onChange={(e) => setSvcCrit(e.target.value as ServiceItem['criticality'])}
                className="mt-1 w-full rounded-xl border border-[#E5E7EB] px-3 py-2"
              >
                <option value="low">Low</option>
                <option value="medium">Medium</option>
                <option value="high">High</option>
                <option value="critical">Critical</option>
              </select>
            </div>
          </div>
          <div className="flex justify-end gap-2 pt-2">
            <button
              type="button"
              onClick={() => setCreateSvcOpen(false)}
              className="rounded-xl border border-[#E5E7EB] px-4 py-2 text-[#64748B]"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={submitting}
              className="rounded-xl bg-[#7C3AED] px-4 py-2 font-medium text-white hover:bg-[#6D28D9]"
            >
              {submitting ? 'Saving...' : 'Register'}
            </button>
          </div>
        </form>
      </Modal>

      {/* Add Dependency Modal */}
      <Modal open={depOpen} onClose={() => setDepOpen(false)} title="Add Service Dependency">
        <form onSubmit={(e) => void handleAddDependency(e)} className="space-y-3 text-xs">
          {formError ? <p className="text-[#DC2626]">{formError}</p> : null}
          <div>
            <label className="block font-medium text-[#111827]">Depends On Service</label>
            <select
              required
              value={depTargetId}
              onChange={(e) => setDepTargetId(e.target.value)}
              className="mt-1 w-full rounded-xl border border-[#E5E7EB] px-3 py-2"
            >
              <option value="">Select target service...</option>
              {services
                .filter((s) => s.id !== selectedService?.id && s.organization_id === selectedService?.organization_id)
                .map((s) => (
                  <option key={s.id} value={s.id}>
                    {s.name}
                  </option>
                ))}
            </select>
          </div>
          <div>
            <label className="block font-medium text-[#111827]">Dependency Type</label>
            <select
              value={depType}
              onChange={(e) => setDepType(e.target.value as ServiceDependencyItem['dependency_type'])}
              className="mt-1 w-full rounded-xl border border-[#E5E7EB] px-3 py-2"
            >
              <option value="hard">Hard</option>
              <option value="soft">Soft</option>
              <option value="data">Data</option>
              <option value="async">Async</option>
            </select>
          </div>
          <div className="flex justify-end gap-2 pt-2">
            <button
              type="button"
              onClick={() => setDepOpen(false)}
              className="rounded-xl border border-[#E5E7EB] px-4 py-2 text-[#64748B]"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={submitting}
              className="rounded-xl bg-[#7C3AED] px-4 py-2 font-medium text-white hover:bg-[#6D28D9]"
            >
              {submitting ? 'Linking...' : 'Create Dependency'}
            </button>
          </div>
        </form>
      </Modal>
    </PageShell>
  );
}
