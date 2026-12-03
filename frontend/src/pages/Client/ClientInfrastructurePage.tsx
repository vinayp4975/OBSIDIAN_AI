import { Pause, Play, PlugZap, Plus, Search, Server, Unplug } from 'lucide-react';
import { useCallback, useEffect, useState, type FormEvent } from 'react';
import { PageShell } from '../../components/common/PageShell';
import { ConnectInfrastructureModal } from '../../components/infrastructure/ConnectInfrastructureModal';
import { TopologyGraph } from '../../components/infrastructure/TopologyGraph';
import { ServiceMonitoringPanel } from '../../components/monitoring/ServiceMonitoringPanel';
import { Drawer } from '../../components/ui/Drawer';
import { EmptyState, ErrorState } from '../../components/ui/EmptyErrorStates';
import { Modal } from '../../components/ui/Modal';
import { StatusBadge } from '../../components/ui/StatusBadge';
import { useAuth } from '../../context/AuthContext';
import {
  listConnections,
  updateConnectionState,
  type InfrastructureConnectionItem,
} from '../../services/integrationService';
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
  const [connections, setConnections] = useState<InfrastructureConnectionItem[]>([]);
  const [topology, setTopology] = useState<TopologyData>({ services: [], dependencies: [] });
  const [selectedService, setSelectedService] = useState<ServiceItem | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [connectOpen, setConnectOpen] = useState(false);
  const [createOpen, setCreateOpen] = useState(false);
  const [svcKey, setSvcKey] = useState('');
  const [svcName, setSvcName] = useState('');
  const [svcType, setSvcType] = useState<ServiceItem['service_type']>('api');
  const [svcCrit, setSvcCrit] = useState<ServiceItem['criticality']>('medium');
  const [submitting, setSubmitting] = useState(false);

  const loadAll = useCallback(async () => {
    setLoading(true);
    try {
      const [envRes, svcRes, topoRes, connRes] = await Promise.all([
        activeOrgId ? listOrganizationEnvironments(activeOrgId) : Promise.resolve({ items: [] }),
        listServices({ organization_id: activeOrgId ?? undefined, limit: 100 }),
        fetchTopology(activeOrgId ?? undefined),
        listConnections(activeOrgId ?? undefined).catch(() => ({ items: [], total: 0 })),
      ]);
      setEnvironments(envRes.items);
      setServices(svcRes.items);
      setTopology(topoRes);
      setConnections(connRes.items);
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
        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={() => setConnectOpen(true)}
            className="inline-flex items-center gap-2 rounded-xl bg-[#7C3AED] px-4 py-2 text-xs font-medium text-white shadow-xs hover:bg-[#6D28D9]"
          >
            <PlugZap className="h-4 w-4" />
            Connect Infrastructure
          </button>
          <button
            type="button"
            onClick={() => setCreateOpen(true)}
            className="inline-flex items-center gap-2 rounded-xl border border-[#E5E7EB] bg-[#FFFFFF] px-3.5 py-2 text-xs font-medium text-[#111827] hover:border-[#7C3AED]/40"
          >
            <Plus className="h-4 w-4" />
            Register Service
          </button>
        </div>
      }
    >
      {error ? <ErrorState message={error} onRetry={() => void loadAll()} /> : null}

      {/* Connected Infrastructure Integrations */}
      <section className="rounded-2xl border border-[#E5E7EB]/80 bg-[#FFFFFF] p-5 shadow-xs">
        <div className="mb-3 flex items-center justify-between">
          <div>
            <h2 className="text-sm font-semibold text-[#111827]">Connected Applications</h2>
            <p className="text-xs text-[#64748B]">
              Quick Connect websites and Advanced Connect integration APIs for your organization.
            </p>
          </div>
          <span className="text-xs text-[#64748B]">{connections.length} connection(s)</span>
        </div>
        {connections.length === 0 ? (
          <div className="rounded-xl border border-dashed border-[#E5E7EB] p-4 text-center text-xs text-[#64748B]">
            No external infrastructure connected yet. Click <strong>Connect Infrastructure</strong> to onboard a
            website or service API.
          </div>
        ) : (
          <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
            {connections.map((conn) => (
              <div key={conn.id} className="rounded-xl border border-[#E5E7EB] bg-[#F7F7FB]/60 p-3.5 text-xs">
                <div className="flex items-center justify-between">
                  <div>
                    <div className="font-semibold text-[#111827]">{conn.name}</div>
                    <div className="text-[11px] text-[#64748B]">
                      {conn.connection_mode === 'quick_connect' ? 'Quick Connect (URL)' : 'Advanced Connect (API)'}
                      {conn.inbound_key_prefix ? ` · Key: ${conn.inbound_key_prefix}...` : ''}
                    </div>
                  </div>
                  <StatusBadge
                    label={conn.status}
                    tone={
                      conn.status === 'connected'
                        ? 'healthy'
                        : conn.status === 'paused'
                          ? 'warning'
                          : 'neutral'
                    }
                  />
                </div>
                <div className="mt-2 flex flex-wrap items-center justify-between gap-2 text-[11px] text-[#64748B]">
                  <span>
                    {conn.last_observation_at
                      ? `Last observation: ${new Date(conn.last_observation_at).toLocaleTimeString()}`
                      : conn.last_verified_at
                        ? `Verified: ${new Date(conn.last_verified_at).toLocaleTimeString()}`
                        : 'Pending'}
                  </span>
                  {conn.status !== 'disconnected' ? (
                    <div className="flex items-center gap-1.5">
                      <button
                        type="button"
                        onClick={() =>
                          void updateConnectionState(
                            conn.id,
                            conn.status === 'paused' ? 'resume' : 'pause',
                          ).then(() => loadAll())
                        }
                        className="inline-flex items-center gap-1 rounded-lg border border-[#E5E7EB] bg-[#FFFFFF] px-2 py-1 text-[11px] text-[#111827] hover:border-[#7C3AED]/40"
                      >
                        {conn.status === 'paused' ? <Play className="h-3 w-3" /> : <Pause className="h-3 w-3" />}
                        {conn.status === 'paused' ? 'Resume' : 'Pause'}
                      </button>
                      <button
                        type="button"
                        onClick={() =>
                          void updateConnectionState(conn.id, 'disconnect').then(() => loadAll())
                        }
                        className="inline-flex items-center gap-1 rounded-lg border border-[#E5E7EB] bg-[#FFFFFF] px-2 py-1 text-[11px] text-[#DC2626] hover:bg-[#EF4444]/5"
                      >
                        <Unplug className="h-3 w-3" />
                        Disconnect
                      </button>
                    </div>
                  ) : null}
                </div>
              </div>
            ))}
          </div>
        )}
      </section>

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
          <ServiceMonitoringPanel
            service={selectedService}
            canApprove={false}
            onConfigUpdated={() => void loadAll()}
          />
        ) : null}
      </Drawer>

      <ConnectInfrastructureModal
        open={connectOpen}
        onClose={() => setConnectOpen(false)}
        organizationId={activeOrgId}
        onConnected={() => void loadAll()}
      />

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
