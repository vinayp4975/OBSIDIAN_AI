import { Plus, Search, Server } from 'lucide-react';
import { useCallback, useEffect, useState, type FormEvent } from 'react';
import { PageShell } from '../../components/common/PageShell';
import { TopologyGraph } from '../../components/infrastructure/TopologyGraph';
import { Drawer } from '../../components/ui/Drawer';
import { EmptyState, ErrorState } from '../../components/ui/EmptyErrorStates';
import { Modal } from '../../components/ui/Modal';
import { StatusBadge } from '../../components/ui/StatusBadge';
import { useAuth } from '../../context/AuthContext';
import {
  createService,
  fetchTopology,
  listOrganizationEnvironments,
  listServices,
} from '../../services/operationsService';
import type { ServiceItem, TargetEnvironmentItem, TopologyData } from '../../types/operations';

export function ClientInfrastructurePage() {
  const { activeOrgId } = useAuth();
  const [environments, setEnvironments] = useState<TargetEnvironmentItem[]>([]);
  const [selectedEnvId, setSelectedEnvId] = useState('');
  const [search, setSearch] = useState('');
  const [services, setServices] = useState<ServiceItem[]>([]);
  const [topology, setTopology] = useState<TopologyData>({ services: [], dependencies: [] });
  const [selectedService, setSelectedService] = useState<ServiceItem | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [createOpen, setCreateOpen] = useState(false);
  const [svcKey, setSvcKey] = useState('');
  const [svcName, setSvcName] = useState('');
  const [svcType, setSvcType] = useState<ServiceItem['service_type']>('api');
  const [svcCrit, setSvcCrit] = useState<ServiceItem['criticality']>('medium');
  const [submitting, setSubmitting] = useState(false);

  const loadAll = useCallback(async () => {
    setLoading(true);
    try {
      const [envRes, svcRes, topoRes] = await Promise.all([
        activeOrgId ? listOrganizationEnvironments(activeOrgId) : Promise.resolve({ items: [] }),
        listServices({ organization_id: activeOrgId ?? undefined, limit: 100 }),
        fetchTopology(activeOrgId ?? undefined),
      ]);
      setEnvironments(envRes.items);
      setServices(svcRes.items);
      setTopology(topoRes);
      setError(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load organization infrastructure');
    } finally {
      setLoading(false);
    }
  }, [activeOrgId]);

  useEffect(() => {
    void loadAll();
  }, [loadAll]);

  const filteredServices = services.filter((s) => {
    const matchesEnv = !selectedEnvId || s.environment_id === selectedEnvId;
    const matchesSearch =
      !search.trim() ||
      s.name.toLowerCase().includes(search.trim().toLowerCase()) ||
      s.service_key.toLowerCase().includes(search.trim().toLowerCase());
    return matchesEnv && matchesSearch;
  });

  const handleCreateService = async (e: FormEvent) => {
    e.preventDefault();
    setSubmitting(true);
    try {
      await createService({
        organization_id: activeOrgId ?? undefined,
        environment_id: selectedEnvId || undefined,
        service_key: svcKey.trim(),
        name: svcName.trim(),
        service_type: svcType,
        criticality: svcCrit,
      });
      setCreateOpen(false);
      setSvcKey('');
      setSvcName('');
      await loadAll();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to register service');
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <PageShell
      eyebrow="MY INFRASTRUCTURE"
      title="Organization Services & Topology"
      description="Monitor your organization services, dependencies, and observed health."
      actions={
        <button
          type="button"
          onClick={() => setCreateOpen(true)}
          className="inline-flex items-center gap-2 rounded-xl bg-[#7C3AED] px-4 py-2 text-xs font-medium text-white shadow-xs hover:bg-[#6D28D9]"
        >
          <Plus className="h-4 w-4" />
          Register Service
        </button>
      }
    >
      {error ? <ErrorState message={error} onRetry={() => void loadAll()} /> : null}

      <div className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-[#E5E7EB]/80 bg-[#FFFFFF] p-4 shadow-xs">
        <div className="relative flex-1 max-w-sm">
          <Search className="absolute left-3 top-2.5 h-4 w-4 text-[#94A3B8]" />
          <input
            type="search"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Search services..."
            className="w-full rounded-xl border border-[#E5E7EB] bg-[#F7F7FB] py-2 pl-9 pr-3 text-xs outline-none focus:border-[#7C3AED] focus:bg-[#FFFFFF]"
          />
        </div>
        <select
          value={selectedEnvId}
          onChange={(e) => setSelectedEnvId(e.target.value)}
          aria-label="Filter by environment"
          className="rounded-xl border border-[#E5E7EB] px-3 py-2 text-xs"
        >
          <option value="">All environments</option>
          {environments.map((env) => (
            <option key={env.id} value={env.id}>
              {env.name} ({env.environment_type})
            </option>
          ))}
        </select>
      </div>

      <section className="rounded-2xl border border-[#E5E7EB]/80 bg-[#FFFFFF] p-5 shadow-xs">
        <h2 className="mb-3 text-sm font-semibold text-[#111827]">Service Dependency Topology</h2>
        <TopologyGraph
          topology={topology}
          onSelectService={(svc) => setSelectedService(svc)}
          heightClass="h-64"
        />
      </section>

      {loading ? (
        <div className="h-40 animate-pulse rounded-2xl border border-[#E5E7EB] bg-[#FFFFFF]" />
      ) : filteredServices.length === 0 ? (
        <EmptyState
          icon={Server}
          title="No services found"
          description="Register services for your organization or adjust your environment filter."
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
                {filteredServices.map((svc) => (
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
                      <StatusBadge label={svc.health_status} tone="neutral" />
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

      <Drawer
        open={Boolean(selectedService)}
        onClose={() => setSelectedService(null)}
        title={selectedService?.name ?? 'Service Details'}
        subtitle={selectedService?.service_key}
      >
        {selectedService ? (
          <div className="grid grid-cols-2 gap-2 text-xs">
            {['CPU Utilization', 'Memory Utilization', 'API Latency', 'Service Availability'].map((label) => (
              <div key={label} className="rounded-xl border border-[#E5E7EB] bg-[#F7F7FB] p-3">
                <div className="text-[11px] text-[#64748B]">{label}</div>
                <div className="mt-1 font-semibold text-[#111827]">—</div>
                <div className="text-[10px] text-[#94A3B8]">Awaiting telemetry</div>
              </div>
            ))}
          </div>
        ) : null}
      </Drawer>

      <Modal open={createOpen} onClose={() => setCreateOpen(false)} title="Register Organization Service">
        <form onSubmit={(e) => void handleCreateService(e)} className="space-y-3 text-xs">
          <div>
            <label className="block font-medium text-[#111827]">Service Key</label>
            <input
              required
              value={svcKey}
              onChange={(e) => setSvcKey(e.target.value)}
              placeholder="checkout-api"
              className="mt-1 w-full rounded-xl border border-[#E5E7EB] px-3 py-2"
            />
          </div>
          <div>
            <label className="block font-medium text-[#111827]">Service Name</label>
            <input
              required
              value={svcName}
              onChange={(e) => setSvcName(e.target.value)}
              placeholder="Checkout API"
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
              onClick={() => setCreateOpen(false)}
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
    </PageShell>
  );
}
