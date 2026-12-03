import { CheckCircle2, Globe, KeyRound, PlugZap } from 'lucide-react';
import { useState, type FormEvent } from 'react';
import {
  confirmAdvancedConnection,
  quickConnect,
  testAdvancedConnection,
} from '../../services/integrationService';
import { Modal } from '../ui/Modal';
import { StatusBadge } from '../ui/StatusBadge';

interface ConnectInfrastructureModalProps {
  open: boolean;
  onClose: () => void;
  organizationId: string | null;
  onConnected: () => void;
}

export function ConnectInfrastructureModal({
  open,
  onClose,
  organizationId,
  onConnected,
}: ConnectInfrastructureModalProps) {
  const [mode, setMode] = useState<'quick' | 'advanced'>('quick');
  const [appName, setAppName] = useState('');
  const [websiteUrl, setWebsiteUrl] = useState('');
  const [envName, setEnvName] = useState('production');
  const [envType, setEnvType] = useState<'development' | 'testing' | 'demonstration' | 'production'>('production');
  const [apiUrl, setApiUrl] = useState('');
  const [credential, setCredential] = useState('');
  const [recoveryCredential, setRecoveryCredential] = useState('');
  const [simulatorCredential, setSimulatorCredential] = useState('');

  const [testing, setTesting] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [discovered, setDiscovered] = useState<{
    capabilities: Record<string, boolean>;
    services: Array<{ service_key: string; name: string; service_type: string; criticality?: string }>;
    dependencies: Array<{ service_key: string; depends_on_service_key: string; dependency_type?: string }>;
  } | null>(null);
  const [issuedKey, setIssuedKey] = useState<string | null>(null);

  const resetAndClose = () => {
    setError(null);
    setDiscovered(null);
    setIssuedKey(null);
    onClose();
  };

  const handleQuickSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setError(null);
    setSubmitting(true);
    try {
      await quickConnect({
        organization_id: organizationId ?? undefined,
        application_name: appName.trim(),
        website_url: websiteUrl.trim(),
        environment_name: envName.trim(),
        environment_type: envType,
      });
      onConnected();
      resetAndClose();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Quick Connect failed');
    } finally {
      setSubmitting(false);
    }
  };

  const handleTestAdvanced = async () => {
    setError(null);
    setDiscovered(null);
    setTesting(true);
    try {
      const res = await testAdvancedConnection({
        organization_id: organizationId ?? undefined,
        application_name: appName.trim(),
        website_url: websiteUrl.trim() || undefined,
        integration_api_url: apiUrl.trim(),
        connection_credential: credential.trim(),
        recovery_credential: recoveryCredential.trim() || undefined,
        simulator_credential: simulatorCredential.trim() || undefined,
        environment_name: envName.trim(),
        environment_type: envType,
      });
      setDiscovered({
        capabilities: res.capabilities,
        services: res.discovered_services,
        dependencies: res.discovered_dependencies,
      });
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Connection test failed');
    } finally {
      setTesting(false);
    }
  };

  const handleConfirmAdvanced = async () => {
    setError(null);
    setSubmitting(true);
    try {
      const res = await confirmAdvancedConnection({
        organization_id: organizationId ?? undefined,
        application_name: appName.trim(),
        website_url: websiteUrl.trim() || undefined,
        integration_api_url: apiUrl.trim(),
        connection_credential: credential.trim(),
        recovery_credential: recoveryCredential.trim() || undefined,
        simulator_credential: simulatorCredential.trim() || undefined,
        environment_name: envName.trim(),
        environment_type: envType,
      });
      setIssuedKey(res.inbound_ingestion_key);
      onConnected();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to confirm connection');
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <Modal open={open} onClose={resetAndClose} title="Connect Infrastructure">
      <div className="space-y-4 text-xs">
        {issuedKey ? (
          <div className="space-y-3">
            <div className="flex items-center gap-2 text-sm font-semibold text-[#16A34A]">
              <CheckCircle2 className="h-4 w-4" />
              Infrastructure Connected
            </div>
            <p className="text-[#475569]">
              Store this scoped ingestion key securely. Use it in the{' '}
              <code className="font-mono text-[#7C3AED]">X-Obsidian-Integration-Key</code> header for webhooks,
              heartbeats, and logs. It will not be shown again.
            </p>
            <div className="rounded-xl border border-[#E5E7EB] bg-[#F7F7FB] p-3 font-mono text-[11px] break-all text-[#111827]">
              {issuedKey}
            </div>
            <button
              type="button"
              onClick={resetAndClose}
              className="w-full rounded-xl bg-[#7C3AED] px-4 py-2 font-semibold text-white hover:bg-[#6D28D9]"
            >
              Done
            </button>
          </div>
        ) : (
          <>
            <div className="grid grid-cols-2 gap-2 rounded-xl bg-[#F7F7FB] p-1">
              <button
                type="button"
                onClick={() => {
                  setMode('quick');
                  setError(null);
                }}
                className={`flex items-center justify-center gap-1.5 rounded-lg py-2 font-medium transition ${
                  mode === 'quick' ? 'bg-[#FFFFFF] text-[#7C3AED] shadow-xs' : 'text-[#64748B]'
                }`}
              >
                <Globe className="h-3.5 w-3.5" />
                Quick Connect
              </button>
              <button
                type="button"
                onClick={() => {
                  setMode('advanced');
                  setError(null);
                }}
                className={`flex items-center justify-center gap-1.5 rounded-lg py-2 font-medium transition ${
                  mode === 'advanced' ? 'bg-[#FFFFFF] text-[#7C3AED] shadow-xs' : 'text-[#64748B]'
                }`}
              >
                <PlugZap className="h-3.5 w-3.5" />
                Advanced Connect
              </button>
            </div>

            {error ? (
              <div className="rounded-xl border border-[#EF4444]/30 bg-[#EF4444]/5 p-3 text-[#DC2626]">
                {error}
              </div>
            ) : null}

            {mode === 'quick' ? (
              <form onSubmit={(e) => void handleQuickSubmit(e)} className="space-y-3">
                <p className="text-[11px] text-[#64748B]">
                  Read-only website availability and response latency monitoring. Does not access internal logs or
                  databases.
                </p>
                <label className="block">
                  <span className="font-medium text-[#111827]">Application Name</span>
                  <input
                    required
                    value={appName}
                    onChange={(e) => setAppName(e.target.value)}
                    placeholder="Storefront Website"
                    className="mt-1 w-full rounded-xl border border-[#E5E7EB] px-3 py-2"
                  />
                </label>
                <label className="block">
                  <span className="font-medium text-[#111827]">Website URL</span>
                  <input
                    required
                    value={websiteUrl}
                    onChange={(e) => setWebsiteUrl(e.target.value)}
                    placeholder="http://127.0.0.1:5000/api/v1/dev/test-target/health"
                    className="mt-1 w-full rounded-xl border border-[#E5E7EB] px-3 py-2"
                  />
                </label>
                <div className="grid grid-cols-2 gap-3">
                  <label className="block">
                    <span className="font-medium text-[#111827]">Environment Name</span>
                    <input
                      required
                      value={envName}
                      onChange={(e) => setEnvName(e.target.value)}
                      className="mt-1 w-full rounded-xl border border-[#E5E7EB] px-3 py-2"
                    />
                  </label>
                  <label className="block">
                    <span className="font-medium text-[#111827]">Type</span>
                    <select
                      value={envType}
                      onChange={(e) => setEnvType(e.target.value as typeof envType)}
                      className="mt-1 w-full rounded-xl border border-[#E5E7EB] px-3 py-2"
                    >
                      <option value="production">Production</option>
                      <option value="testing">Testing</option>
                      <option value="development">Development</option>
                      <option value="demonstration">Demonstration</option>
                    </select>
                  </label>
                </div>
                <div className="flex justify-end gap-2 pt-2">
                  <button
                    type="button"
                    onClick={resetAndClose}
                    className="rounded-xl border border-[#E5E7EB] px-4 py-2 text-[#64748B]"
                  >
                    Cancel
                  </button>
                  <button
                    type="submit"
                    disabled={submitting}
                    className="rounded-xl bg-[#7C3AED] px-4 py-2 font-semibold text-white hover:bg-[#6D28D9]"
                  >
                    {submitting ? 'Connecting...' : 'Connect Website'}
                  </button>
                </div>
              </form>
            ) : (
              <div className="space-y-3">
                <p className="text-[11px] text-[#64748B]">
                  Connect a compatible Client Integration API for service discovery, dependencies, webhooks,
                  heartbeats, and structured logs.
                </p>
                <div className="grid grid-cols-2 gap-2.5">
                  <label className="block">
                    <span className="font-medium text-[#111827]">Application Name</span>
                    <input
                      required
                      value={appName}
                      onChange={(e) => setAppName(e.target.value)}
                      placeholder="Demo Commerce Platform"
                      className="mt-1 w-full rounded-xl border border-[#E5E7EB] px-3 py-2"
                    />
                  </label>
                  <label className="block">
                    <span className="font-medium text-[#111827]">Environment</span>
                    <input
                      required
                      value={envName}
                      onChange={(e) => setEnvName(e.target.value)}
                      placeholder="production"
                      className="mt-1 w-full rounded-xl border border-[#E5E7EB] px-3 py-2"
                    />
                  </label>
                </div>
                <label className="block">
                  <span className="font-medium text-[#111827]">Integration API Base URL</span>
                  <input
                    required
                    value={apiUrl}
                    onChange={(e) => setApiUrl(e.target.value)}
                    placeholder="http://127.0.0.1:5000/api/v1/dev/mock-client"
                    className="mt-1 w-full rounded-xl border border-[#E5E7EB] px-3 py-2"
                  />
                </label>
                <label className="block">
                  <span className="font-medium text-[#111827]">Authorized Connection Credential</span>
                  <div className="relative mt-1">
                    <KeyRound className="absolute left-3 top-2.5 h-3.5 w-3.5 text-[#64748B]" />
                    <input
                      type="password"
                      required
                      value={credential}
                      onChange={(e) => setCredential(e.target.value)}
                      placeholder="Enter monitoring integration credential"
                      className="w-full rounded-xl border border-[#E5E7EB] py-2 pl-9 pr-3"
                    />
                  </div>
                </label>
                <div className="grid grid-cols-2 gap-2.5">
                  <label className="block">
                    <span className="font-medium text-[#111827]">Website URL (Optional)</span>
                    <input
                      value={websiteUrl}
                      onChange={(e) => setWebsiteUrl(e.target.value)}
                      placeholder="http://127.0.0.1:5174"
                      className="mt-1 w-full rounded-xl border border-[#E5E7EB] px-3 py-2"
                    />
                  </label>
                  <label className="block">
                    <span className="font-medium text-[#111827]">Environment Type</span>
                    <select
                      value={envType}
                      onChange={(e) =>
                        setEnvType(e.target.value as 'development' | 'testing' | 'demonstration' | 'production')
                      }
                      className="mt-1 w-full rounded-xl border border-[#E5E7EB] px-3 py-2"
                    >
                      <option value="production">Production</option>
                      <option value="demonstration">Demonstration Sandbox</option>
                      <option value="testing">Testing</option>
                      <option value="development">Development</option>
                    </select>
                  </label>
                </div>
                <div className="grid grid-cols-2 gap-2.5">
                  <label className="block">
                    <span className="font-medium text-[#111827]">Recovery Credential (Scoped)</span>
                    <input
                      type="password"
                      value={recoveryCredential}
                      onChange={(e) => setRecoveryCredential(e.target.value)}
                      placeholder="Optional separate recovery token"
                      className="mt-1 w-full rounded-xl border border-[#E5E7EB] px-3 py-2"
                    />
                  </label>
                  <label className="block">
                    <span className="font-medium text-[#111827]">Simulator Credential (Sandbox)</span>
                    <input
                      type="password"
                      value={simulatorCredential}
                      onChange={(e) => setSimulatorCredential(e.target.value)}
                      placeholder="Demonstration sandbox only"
                      className="mt-1 w-full rounded-xl border border-[#E5E7EB] px-3 py-2"
                    />
                  </label>
                </div>

                {discovered ? (
                  <div className="rounded-xl border border-[#7C3AED]/30 bg-[#F0E9FF]/40 p-3 space-y-2">
                    <div className="flex items-center justify-between">
                      <span className="font-semibold text-[#111827]">
                        Discovered Services ({discovered.services.length})
                      </span>
                      <StatusBadge tone="healthy" label="Verified" />
                    </div>
                    <div className="space-y-1">
                      {discovered.services.map((s) => (
                        <div key={s.service_key} className="flex items-center justify-between text-[11px]">
                          <span className="font-medium text-[#111827]">{s.name}</span>
                          <span className="text-[#64748B]">
                            {s.service_type} · {s.criticality ?? 'medium'}
                          </span>
                        </div>
                      ))}
                    </div>
                    <div className="text-[11px] text-[#64748B]">
                      Dependencies discovered: {discovered.dependencies.length}
                    </div>
                  </div>
                ) : null}

                <div className="flex justify-end gap-2 pt-2">
                  <button
                    type="button"
                    disabled={testing || !appName || !apiUrl || !credential}
                    onClick={() => void handleTestAdvanced()}
                    className="rounded-xl border border-[#7C3AED]/40 bg-[#F0E9FF]/50 px-3.5 py-2 font-medium text-[#7C3AED] hover:bg-[#F0E9FF] disabled:opacity-50"
                  >
                    {testing ? 'Testing...' : 'Test Connection'}
                  </button>
                  <button
                    type="button"
                    disabled={submitting || !discovered}
                    onClick={() => void handleConfirmAdvanced()}
                    className="rounded-xl bg-[#7C3AED] px-4 py-2 font-semibold text-white hover:bg-[#6D28D9] disabled:opacity-50"
                  >
                    {submitting ? 'Confirming...' : 'Confirm Connection'}
                  </button>
                </div>
              </div>
            )}
          </>
        )}
      </div>
    </Modal>
  );
}
