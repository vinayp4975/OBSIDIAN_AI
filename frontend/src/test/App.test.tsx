import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { AppRoutes } from '../App';
import { AuthProvider } from '../context/AuthContext';

function renderWithAuth(initialEntries: string[]) {
  return render(
    <MemoryRouter initialEntries={initialEntries}>
      <AuthProvider>
        <AppRoutes />
      </AuthProvider>
    </MemoryRouter>,
  );
}

describe('OBSIDIAN AI Stage 2A Auth & Workspace Routing', () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it('redirects unauthenticated users to /login and validates login inputs', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn().mockImplementation(async (input: RequestInfo | URL) => {
        const url = String(input);
        if (url.includes('/v1/system/status')) {
          return {
            ok: true,
            status: 200,
            json: async () => ({
              success: true,
              data: {
                application: 'OBSIDIAN AI',
                version: '0.1.0',
                environment: 'development',
                backend: { status: 'healthy', service: 'obsidian-backend', uptimeSeconds: 10 },
                database: { status: 'healthy', provider: 'postgresql', latencyMs: 2, message: 'OK' },
                aiProvider: { status: 'unconfigured', provider: null, model: null },
                targetEnvironment: { status: 'unconfigured', configured: false },
                devAccessEnabled: false,
                timestamp: new Date().toISOString(),
              },
            }),
          };
        }
        return {
          ok: false,
          status: 401,
          json: async () => ({ success: false, error: { code: 'UNAUTHORIZED', message: 'Auth required' } }),
        };
      }),
    );

    renderWithAuth(['/admin/overview']);

    await waitFor(() => {
      expect(screen.getByText('Sign in to your workspace.')).toBeInTheDocument();
    });

    fireEvent.click(screen.getByRole('button', { name: 'Sign in' }));
    expect(screen.getByText('Please enter a valid email address.')).toBeInTheDocument();
  });

  it('logs in PROJECT_ADMIN and redirects to /admin/overview with Project Admin navigation', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn().mockImplementation(async (input: RequestInfo | URL) => {
        const url = String(input);
        if (url.includes('/v1/auth/me')) {
          return {
            ok: false,
            status: 401,
            json: async () => ({ success: false, error: { code: 'UNAUTHORIZED', message: 'No session' } }),
          };
        }
        if (url.includes('/v1/auth/login')) {
          return {
            ok: true,
            status: 200,
            json: async () => ({
              success: true,
              data: {
                user: {
                  id: 'u1',
                  email: 'admin@obsidian.local',
                  display_name: 'Platform Admin',
                  role: 'PROJECT_ADMIN',
                  is_active: true,
                  last_login_at: null,
                  created_at: new Date().toISOString(),
                },
                organizations: [],
                csrf_token: 'csrf-123',
              },
            }),
          };
        }
        if (url.includes('/v1/system/status')) {
          return {
            ok: true,
            status: 200,
            json: async () => ({
              success: true,
              data: {
                application: 'OBSIDIAN AI',
                version: '0.1.0',
                environment: 'test',
                backend: { status: 'healthy', service: 'obsidian-backend', uptimeSeconds: 10 },
                database: { status: 'healthy', provider: 'postgresql', latencyMs: 2, message: 'OK' },
                aiProvider: { status: 'unconfigured', provider: null, model: null },
                targetEnvironment: { status: 'unconfigured', configured: false },
                timestamp: new Date().toISOString(),
              },
            }),
          };
        }
        if (url.includes('/v1/topology')) {
          return {
            ok: true,
            status: 200,
            json: async () => ({
              success: true,
              data: { services: [], dependencies: [] },
            }),
          };
        }
        return {
          ok: true,
          status: 200,
          json: async () => ({
            success: true,
            data: {
              active_clients: 2,
              total_services: 0,
              total_incidents: 0,
              active_incidents: 0,
              critical_active_incidents: 0,
              verified_resolved_incidents: 0,
              seed_services_count: 0,
              seed_incidents_count: 0,
              service_health_distribution: { unknown: 0, healthy: 0, degraded: 0, unhealthy: 0, unreachable: 0 },
              severity_breakdown: { critical: 0, high: 0, medium: 0, low: 0 },
              incident_trend_7d: [],
              recovery_stats: { executed: 0, successful: 0, escalated: 0 },
              recent_incidents: [],
              mttr_seconds: null,
              automation_success_rate: null,
              ai_accuracy: null,
              metrics_status: 'unavailable_in_stage_2b',
            },
          }),
        };
      }),
    );

    renderWithAuth(['/login']);

    await waitFor(() => {
      expect(screen.getByLabelText('Email address')).toBeInTheDocument();
    });

    fireEvent.change(screen.getByLabelText('Email address'), { target: { value: 'admin@obsidian.local' } });
    fireEvent.change(screen.getByLabelText('Password'), { target: { value: 'Secret123!' } });
    fireEvent.click(screen.getByRole('button', { name: 'Sign in' }));

    await waitFor(() => {
      expect(screen.getByText('Active Clients')).toBeInTheDocument();
    });
    expect(screen.getByText('Infrastructure Overview')).toBeInTheDocument();
    expect(screen.getByText('Recent Incidents')).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'Clients' })).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'Platform Monitoring' })).toBeInTheDocument();
    expect(screen.queryByRole('link', { name: 'Failure Simulator' })).not.toBeInTheDocument();
    await waitFor(() => {
      expect(screen.getByText('Live')).toBeInTheDocument();
    });
  });

  it('blocks CLIENT_ADMIN from /admin/overview and renders Client Admin workspace on /client/overview', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn().mockImplementation(async (input: RequestInfo | URL) => {
        const url = String(input);
        if (url.includes('/v1/auth/me')) {
          return {
            ok: true,
            status: 200,
            json: async () => ({
              success: true,
              data: {
                user: {
                  id: 'u2',
                  email: 'client@alpha.local',
                  display_name: 'Alpha Admin',
                  role: 'CLIENT_ADMIN',
                  is_active: true,
                  last_login_at: null,
                  created_at: new Date().toISOString(),
                },
                organizations: [{ id: 'org-1', org_key: 'alpha', name: 'Alpha Corp', is_active: true }],
              },
            }),
          };
        }
        if (url.includes('/v1/auth/csrf')) {
          return { ok: true, status: 200, json: async () => ({ success: true, data: { csrf_token: 'c1' } }) };
        }
        if (url.includes('/v1/auth/logout')) {
          return { ok: true, status: 200, json: async () => ({ success: true, data: { logged_out: true } }) };
        }
        if (url.includes('/v1/system/status')) {
          return {
            ok: true,
            status: 200,
            json: async () => ({
              success: true,
              data: {
                application: 'OBSIDIAN AI',
                version: '0.1.0',
                environment: 'test',
                backend: { status: 'healthy', service: 'obsidian-backend', uptimeSeconds: 10 },
                database: { status: 'healthy', provider: 'postgresql', latencyMs: 2, message: 'OK' },
                aiProvider: { status: 'unconfigured', provider: null, model: null },
                targetEnvironment: { status: 'unconfigured', configured: false },
                timestamp: new Date().toISOString(),
              },
            }),
          };
        }
        if (url.includes('/v1/topology')) {
          return {
            ok: true,
            status: 200,
            json: async () => ({
              success: true,
              data: { services: [], dependencies: [] },
            }),
          };
        }
        return {
          ok: true,
          status: 200,
          json: async () => ({
            success: true,
            data: {
              active_clients: 1,
              total_services: 1,
              total_incidents: 0,
              active_incidents: 0,
              critical_active_incidents: 0,
              verified_resolved_incidents: 0,
              seed_services_count: 0,
              seed_incidents_count: 0,
              service_health_distribution: { unknown: 1, healthy: 0, degraded: 0, unhealthy: 0, unreachable: 0 },
              severity_breakdown: { critical: 0, high: 0, medium: 0, low: 0 },
              incident_trend_7d: [],
              recovery_stats: { executed: 0, successful: 0, escalated: 0 },
              recent_incidents: [],
              mttr_seconds: null,
              automation_success_rate: null,
              ai_accuracy: null,
              metrics_status: 'unavailable_in_stage_2b',
            },
          }),
        };
      }),
    );

    renderWithAuth(['/admin/overview']);

    await waitFor(() => {
      expect(screen.getByText('Alpha Corp')).toBeInTheDocument();
    });
    await waitFor(() => {
      expect(screen.getByText('My Services')).toBeInTheDocument();
    });
    expect(screen.getByText('Pending Approval')).toBeInTheDocument();
    expect(screen.getByText('Recovery Performance')).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'My Infrastructure' })).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'Approvals' })).toBeInTheDocument();
    expect(screen.queryByRole('link', { name: 'Clients' })).not.toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: 'Account menu' }));
    fireEvent.click(screen.getByRole('button', { name: /Sign out/i }));
    await waitFor(() => {
      expect(screen.getByText('Sign in to your workspace.')).toBeInTheDocument();
    });
  });

  it('enforces mandatory authentication in production and ignores stale devAccessEnabled flags', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn().mockImplementation(async (input: RequestInfo | URL) => {
        const url = String(input);
        if (url.includes('/v1/system/status')) {
          return {
            ok: true,
            status: 200,
            json: async () => ({
              success: true,
              data: {
                application: 'OBSIDIAN AI',
                version: '0.1.0',
                environment: 'production',
                backend: { status: 'healthy', service: 'obsidian-backend', uptimeSeconds: 10 },
                database: { status: 'healthy', provider: 'postgresql', latencyMs: 2, message: 'OK' },
                aiProvider: { status: 'unconfigured', provider: null, model: null },
                targetEnvironment: { status: 'unconfigured', configured: false },
                devAccessEnabled: true,
                timestamp: new Date().toISOString(),
              },
            }),
          };
        }
        if (url.includes('/v1/auth/me')) {
          return {
            ok: false,
            status: 401,
            json: async () => ({ success: false, error: { code: 'UNAUTHORIZED', message: 'No session' } }),
          };
        }
        return { ok: true, status: 200, json: async () => ({ success: true, data: {} }) };
      }),
    );

    renderWithAuth(['/']);

    await waitFor(() => {
      expect(screen.getByText('Sign in to your workspace.')).toBeInTheDocument();
    });
    expect(screen.getByText('FROM INCIDENT DETECTION TO VERIFIED RESOLUTION.')).toBeInTheDocument();
    expect(screen.queryByText('Select your development workspace.')).not.toBeInTheDocument();
  });

  it('bypasses login on /login when development access mode is active', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn().mockImplementation(async (input: RequestInfo | URL) => {
        const url = String(input);
        if (url.includes('/v1/system/status')) {
          return {
            ok: true,
            status: 200,
            json: async () => ({
              success: true,
              data: {
                application: 'OBSIDIAN AI',
                version: '0.1.0',
                environment: 'development',
                backend: { status: 'healthy', service: 'obsidian-backend', uptimeSeconds: 10 },
                database: { status: 'healthy', provider: 'postgresql', latencyMs: 2, message: 'OK' },
                aiProvider: { status: 'unconfigured', provider: null, model: null },
                targetEnvironment: { status: 'unconfigured', configured: false },
                devAccessEnabled: true,
                timestamp: new Date().toISOString(),
              },
            }),
          };
        }
        if (url.includes('/v1/auth/me') || url.includes('/v1/auth/dev-session')) {
          return {
            ok: true,
            status: 200,
            json: async () => ({
              success: true,
              data: {
                user: {
                  id: 'dev-admin-id',
                  email: 'dev-admin@obsidian.local',
                  display_name: 'Dev Project Admin',
                  role: 'PROJECT_ADMIN',
                  is_active: true,
                  last_login_at: null,
                  created_at: new Date().toISOString(),
                },
                organizations: [],
                csrf_token: 'dev-csrf',
              },
            }),
          };
        }
        if (url.includes('/v1/auth/csrf')) {
          return { ok: true, status: 200, json: async () => ({ success: true, data: { csrf_token: 'dev-csrf' } }) };
        }
        if (url.includes('/v1/topology')) {
          return { ok: true, status: 200, json: async () => ({ success: true, data: { services: [], dependencies: [] } }) };
        }
        if (url.includes('/v1/dashboard/summary')) {
          return {
            ok: true,
            status: 200,
            json: async () => ({
              success: true,
              data: {
                active_clients: 1,
                total_services: 0,
                total_incidents: 0,
                active_incidents: 0,
                critical_active_incidents: 0,
                verified_resolved_incidents: 0,
                seed_services_count: 0,
                seed_incidents_count: 0,
                service_health_distribution: { unknown: 0, healthy: 0, degraded: 0, unhealthy: 0, unreachable: 0 },
                severity_breakdown: { critical: 0, high: 0, medium: 0, low: 0 },
                incident_trend_7d: [],
                recovery_stats: { executed: 0, successful: 0, escalated: 0 },
                recent_incidents: [],
                mttr_seconds: null,
                automation_success_rate: null,
                ai_accuracy: null,
                metrics_status: 'awaiting_telemetry',
              },
            }),
          };
        }
        return { ok: true, status: 200, json: async () => ({ success: true, data: { items: [], unread_count: 0 } }) };
      }),
    );

    renderWithAuth(['/login']);

    await waitFor(() => {
      expect(screen.queryByText('Sign in to your workspace.')).not.toBeInTheDocument();
      expect(screen.getByText('Platform Administration')).toBeInTheDocument();
    });
  });

  it('displays Monitoring active status when monitoring status is fresh with monitored services', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn().mockImplementation(async (input: RequestInfo | URL) => {
        const url = String(input);
        if (url.includes('/v1/auth/me')) {
          return {
            ok: true,
            status: 200,
            json: async () => ({
              success: true,
              data: {
                user: {
                  id: 'u-cli-1',
                  email: 'cli@alpha.local',
                  display_name: 'Alpha Admin',
                  role: 'CLIENT_ADMIN',
                  is_active: true,
                  last_login_at: null,
                  created_at: new Date().toISOString(),
                },
                organizations: [{ id: 'org-1', org_key: 'alpha', name: 'Alpha Corp', is_active: true }],
              },
            }),
          };
        }
        if (url.includes('/v1/auth/csrf')) {
          return { ok: true, status: 200, json: async () => ({ success: true, data: { csrf_token: 'c1' } }) };
        }
        if (url.includes('/v1/monitoring/status')) {
          return {
            ok: true,
            status: 200,
            json: async () => ({
              success: true,
              data: {
                enabled: true,
                running: true,
                interval_seconds: 10,
                last_cycle_completed_at: new Date().toISOString(),
                active_monitored_services: 2,
                freshness_status: 'fresh',
              },
            }),
          };
        }
        if (url.includes('/v1/system/status')) {
          return {
            ok: true,
            status: 200,
            json: async () => ({
              success: true,
              data: {
                application: 'OBSIDIAN AI',
                version: '0.1.0',
                environment: 'development',
                backend: { status: 'healthy', service: 'obsidian-backend', uptimeSeconds: 10 },
                database: { status: 'healthy', provider: 'postgresql', latencyMs: 2, message: 'OK' },
                aiProvider: { status: 'unconfigured', provider: null, model: null },
                targetEnvironment: { status: 'unconfigured', configured: false },
                timestamp: new Date().toISOString(),
              },
            }),
          };
        }
        if (url.includes('/v1/topology')) {
          return { ok: true, status: 200, json: async () => ({ success: true, data: { services: [], dependencies: [] } }) };
        }
        return {
          ok: true,
          status: 200,
          json: async () => ({
            success: true,
            data: {
              active_clients: 1,
              total_services: 2,
              total_incidents: 0,
              active_incidents: 0,
              critical_active_incidents: 0,
              verified_resolved_incidents: 0,
              seed_services_count: 0,
              seed_incidents_count: 0,
              service_health_distribution: { unknown: 0, healthy: 2, degraded: 0, unhealthy: 0, unreachable: 0 },
              severity_breakdown: { critical: 0, high: 0, medium: 0, low: 0 },
              incident_trend_7d: [],
              recovery_stats: { executed: 0, successful: 0, escalated: 0 },
              recent_incidents: [],
              mttr_seconds: null,
              automation_success_rate: null,
              ai_accuracy: null,
              metrics_status: 'unavailable_in_stage_2b',
            },
          }),
        };
      }),
    );

    renderWithAuth(['/client/overview']);
    await waitFor(() => {
      expect(screen.getByText('Monitoring active')).toBeInTheDocument();
    });
  });

  it('renders Stage 4 AI Investigation workspace with root cause, support score, and blast radius tab', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn().mockImplementation(async (input: RequestInfo | URL) => {
        const url = String(input);
        if (url.includes('/v1/auth/me')) {
          return {
            ok: true,
            status: 200,
            json: async () => ({
              success: true,
              data: {
                user: {
                  id: 'u-adm-1',
                  email: 'admin@obsidian.local',
                  display_name: 'Platform Admin',
                  role: 'PROJECT_ADMIN',
                  is_active: true,
                  last_login_at: null,
                  created_at: new Date().toISOString(),
                },
                organizations: [],
              },
            }),
          };
        }
        if (url.includes('/v1/auth/csrf')) {
          return { ok: true, status: 200, json: async () => ({ success: true, data: { csrf_token: 'c1' } }) };
        }
        if (url.includes('/v1/system/status')) {
          return {
            ok: true,
            status: 200,
            json: async () => ({
              success: true,
              data: {
                application: 'OBSIDIAN AI',
                version: '0.1.0',
                environment: 'development',
                backend: { status: 'healthy', service: 'obsidian-backend', uptimeSeconds: 10 },
                database: { status: 'healthy', provider: 'postgresql', latencyMs: 2, message: 'OK' },
                aiProvider: { status: 'unconfigured', provider: null, model: null },
                targetEnvironment: { status: 'unconfigured', configured: false },
                timestamp: new Date().toISOString(),
              },
            }),
          };
        }
        if (url.includes('/v1/monitoring/status')) {
          return {
            ok: true,
            status: 200,
            json: async () => ({
              success: true,
              data: { enabled: true, running: true, interval_seconds: 10, last_cycle_completed_at: null, active_monitored_services: 0, freshness_status: 'fresh' },
            }),
          };
        }
        if (url.includes('/v1/incidents/') && url.includes('/investigations')) {
          return {
            ok: true,
            status: 200,
            json: async () => ({
              success: true,
              data: {
                items: [
                  {
                    id: 'inv-1',
                    incident_id: 'inc-1',
                    organization_id: null,
                    revision: 1,
                    is_latest: true,
                    investigation_status: 'completed',
                    context_hash: 'abc',
                    prompt_version: 'stage4_v1',
                    summary: 'Database outage impacting API',
                    probable_root_cause: 'Primary PostgreSQL connection failure',
                    confidence_indicator: 0.82,
                    evidence_support_score: 82,
                    evidence_support_label: 'strong_evidence',
                    confidence_explanation: {},
                    primary_hypothesis: {
                      title: 'Primary PostgreSQL connection failure',
                      cause_type: 'probable_root_cause',
                      explanation: 'Repeated SELECT 1 failures.',
                      supporting_evidence: ['E001'],
                    },
                    alternative_hypotheses: [],
                    observed_symptoms: ['503 responses'],
                    evidence_references: [
                      {
                        evidence_id: 'E001',
                        source_type: 'health_check',
                        source: 'database_collector',
                        timestamp: new Date().toISOString(),
                        summary: 'SELECT 1 failed',
                      },
                    ],
                    supporting_evidence: ['E001'],
                    missing_evidence: [],
                    contradictory_evidence: [],
                    recommended_diagnostic_checks: [],
                    recovery_recommendations: [],
                    uncertainties: [],
                    similar_incidents: [],
                    blast_radius_snapshot: {},
                    timeline_events: [],
                    usage_metadata: { latency_ms: 450 },
                    escalation_required: false,
                    ai_provider: 'gemini',
                    ai_model: 'gemini-2.5-flash',
                    error_category: null,
                    error_message: null,
                    started_at: new Date().toISOString(),
                    created_at: new Date().toISOString(),
                    completed_at: new Date().toISOString(),
                  },
                ],
                total: 1,
              },
            }),
          };
        }
        if (url.includes('/blast-radius')) {
          return {
            ok: true,
            status: 200,
            json: async () => ({
              success: true,
              data: {
                origin_service_id: 's1',
                nodes: [],
                edges: [],
                paths: [],
                summary: { direct_dependents: 1, indirect_dependents: 0, observed_affected: 1, potentially_affected: 0, unknown_impact: 0 },
              },
            }),
          };
        }
        if (url.includes('/similar-incidents') || url.includes('/evidence')) {
          return { ok: true, status: 200, json: async () => ({ success: true, data: { items: [], total: 0 } }) };
        }
        return {
          ok: true,
          status: 200,
          json: async () => ({
            success: true,
            data: {
              items: [
                {
                  id: 'inc-1',
                  organization_id: null,
                  environment_id: null,
                  incident_number: 'INC-0101',
                  title: 'DB Unavailable',
                  description: null,
                  source: 'monitoring',
                  category: 'database_connectivity',
                  severity: 'critical',
                  priority_score: 85,
                  status: 'diagnosed',
                  primary_service_id: 's1',
                  is_seed: false,
                  detected_at: new Date().toISOString(),
                  resolved_at: null,
                  escalated_at: null,
                  created_at: new Date().toISOString(),
                  updated_at: new Date().toISOString(),
                },
              ],
              total: 1,
              limit: 25,
              offset: 0,
            },
          }),
        };
      }),
    );

    renderWithAuth(['/admin/investigation']);
    await waitFor(() => {
      expect(screen.getByText('Primary PostgreSQL connection failure')).toBeInTheDocument();
    });
    expect(screen.getByText(/strong evidence \(82\/100\)/i)).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'E001' })).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'Platform Monitoring' })).toBeInTheDocument();
    expect(screen.queryByRole('link', { name: 'Failure Simulator' })).not.toBeInTheDocument();
  });

  it('shows Failure Simulator in Client Admin navigation and unread notification count in TopBar', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn().mockImplementation(async (input: RequestInfo | URL) => {
        const url = String(input);
        if (url.includes('/v1/auth/me')) {
          return {
            ok: true,
            status: 200,
            json: async () => ({
              success: true,
              data: {
                user: {
                  id: 'u-cli-2',
                  email: 'cli@alpha.local',
                  display_name: 'Alpha Admin',
                  role: 'CLIENT_ADMIN',
                  is_active: true,
                  last_login_at: null,
                  created_at: new Date().toISOString(),
                },
                organizations: [{ id: 'org-1', org_key: 'alpha', name: 'Alpha Corp', is_active: true }],
              },
            }),
          };
        }
        if (url.includes('/v1/auth/csrf')) {
          return { ok: true, status: 200, json: async () => ({ success: true, data: { csrf_token: 'c1' } }) };
        }
        if (url.includes('/v1/notifications')) {
          return {
            ok: true,
            status: 200,
            json: async () => ({
              success: true,
              data: {
                items: [
                  {
                    id: 'n1',
                    organization_id: 'org-1',
                    incident_id: 'inc-1',
                    environment_id: null,
                    category: 'incident_detected',
                    severity: 'critical',
                    title: 'INC-0101: Orders API unreachable',
                    message: 'Detected by webhook_ingest',
                    is_read: false,
                    read_at: null,
                    delivery_status: 'in_app_only',
                    created_at: new Date().toISOString(),
                  },
                ],
                total: 1,
                unread_count: 1,
              },
            }),
          };
        }
        if (url.includes('/v1/system/status')) {
          return {
            ok: true,
            status: 200,
            json: async () => ({
              success: true,
              data: {
                application: 'OBSIDIAN AI',
                version: '0.1.0',
                environment: 'development',
                backend: { status: 'healthy', service: 'obsidian-backend', uptimeSeconds: 10 },
                database: { status: 'healthy', provider: 'postgresql', latencyMs: 2, message: 'OK' },
                aiProvider: { status: 'unconfigured', provider: null, model: null },
                targetEnvironment: { status: 'unconfigured', configured: false },
                timestamp: new Date().toISOString(),
              },
            }),
          };
        }
        return { ok: true, status: 200, json: async () => ({ success: true, data: { items: [], total: 0 } }) };
      }),
    );

    renderWithAuth(['/client/failure-simulator']);
    await waitFor(() => {
      expect(screen.getByText('Sandbox environment not connected')).toBeInTheDocument();
    });
    expect(screen.getByRole('link', { name: 'Failure Simulator' })).toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: 'Operational notifications' }));
    await waitFor(() => {
      expect(screen.getByText('INC-0101: Orders API unreachable')).toBeInTheDocument();
    });
  });

  it('renders Stage 5 Client Admin Runbooks & Recovery workspace with What-If Simulator and blocked plan state', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn().mockImplementation(async (input: RequestInfo | URL) => {
        const url = String(input);
        if (url.includes('/v1/auth/me')) {
          return {
            ok: true,
            status: 200,
            json: async () => ({
              success: true,
              data: {
                user: {
                  id: 'u-s5',
                  email: 'client@alpha.local',
                  display_name: 'Alpha Client',
                  role: 'CLIENT_ADMIN',
                  is_active: true,
                  last_login_at: null,
                  created_at: new Date().toISOString(),
                },
                organizations: [{ id: 'org-1', org_key: 'alpha-corp', name: 'Alpha Corp', is_active: true }],
              },
            }),
          };
        }
        if (url.includes('/v1/auth/csrf')) {
          return { ok: true, status: 200, json: async () => ({ success: true, data: { csrf_token: 'csrf-s5' } }) };
        }
        if (url.includes('/v1/recovery-plans') && !url.includes('/history')) {
          return {
            ok: true,
            status: 200,
            json: async () => ({
              success: true,
              data: {
                items: [
                  {
                    incident_id: 'inc-s5',
                    incident_number: 'INC-5010',
                    title: 'Quick Connect Web Outage',
                    category: 'availability',
                    severity: 'high',
                    priority_score: 80,
                    priority_band: 'P1',
                    service_id: 'svc-s5',
                    service_name: 'Portal Web',
                    service_type: 'application',
                    investigation_status: 'completed',
                    recovery_plan: {
                      id: 'plan-s5',
                      organization_id: 'org-1',
                      environment_id: 'env-1',
                      service_id: 'svc-s5',
                      incident_id: 'inc-s5',
                      investigation_id: null,
                      investigation_revision: 1,
                      runbook_id: 'rb-1',
                      runbook_version: 1,
                      plan_revision: 1,
                      status: 'blocked',
                      strategy_summary: 'Web Application Availability Recovery (v1) — Blocked by missing capability',
                      estimated_duration_seconds: 75,
                      risk_level: 'high',
                      readiness_score: 70,
                      estimated_impact: 'Action blocked by missing capability or diagnostic-only mode',
                      rollback_available: true,
                      rollback_status: 'available',
                      duration_source: 'configured_estimate',
                      content_hash: 'abcdef1234567890',
                      is_active: true,
                      plan_data: {
                        selected_candidate: {
                          runbook_id: 'rb-1',
                          runbook_key: 'web-app-availability-recovery',
                          runbook_name: 'Web Application Availability Recovery',
                          runbook_version: 1,
                          is_diagnostic_only: false,
                          risk_level: 'medium',
                          approval_required: true,
                          rollback_available: true,
                          match_score: 70,
                          score_breakdown: {},
                          match_explanation: 'Category fit: 25/25',
                          supporting_evidence: ['E001'],
                          required_capabilities: ['app_restart'],
                          missing_capabilities: ['app_restart'],
                          missing_evidence: [],
                          eligible: false,
                          ineligible_reasons: ['Missing required capability: app_restart'],
                        },
                        candidates: [],
                        strategy_comparison: [
                          {
                            strategy_id: 'web-app-availability-recovery',
                            runbook_id: 'rb-1',
                            name: 'Web Application Availability Recovery',
                            strategy_type: 'predefined_runbook',
                            match_score: 70,
                            eligible: false,
                            risk_level: 'medium',
                            required_capabilities: ['app_restart'],
                            missing_capabilities: ['app_restart'],
                            missing_evidence: [],
                            expected_impact: 'Restore HTTP 2xx',
                            estimated_duration_label: '30–120s (configured estimate)',
                            rollback_available: true,
                            approval_recommendation: 'Recommended',
                            ineligible_reasons: ['Missing required capability: app_restart'],
                          },
                        ],
                        what_if_simulation: {
                          non_mutating: true,
                          simulation_type: 'rule_based_dependency_analysis',
                          origin_service: {
                            id: 'svc-s5',
                            name: 'Portal Web',
                            service_type: 'application',
                            health_status: 'unreachable',
                            criticality: 'high',
                          },
                          current_infrastructure: {
                            label: 'Current observations',
                            nodes: [
                              {
                                id: 'svc-s5',
                                service_key: 'portal-web',
                                name: 'Portal Web',
                                service_type: 'application',
                                criticality: 'high',
                                health_status: 'unreachable',
                                impact_role: 'origin',
                                hop: 0,
                                visual_state: 'red_observed_unavailable',
                              },
                            ],
                            edges: [],
                          },
                          predicted_scenario: {
                            label: 'Predicted scenario (verification required)',
                            nodes: [
                              {
                                id: 'svc-s5',
                                service_key: 'portal-web',
                                name: 'Portal Web',
                                service_type: 'application',
                                criticality: 'high',
                                health_status: 'unreachable',
                                impact_role: 'origin',
                                hop: 0,
                                visual_state: 'red_observed_unavailable',
                                purple_outline: true,
                              },
                            ],
                            edges: [],
                          },
                          upstream_dependencies: [],
                          direct_dependents: [],
                          indirect_dependents: [],
                          potentially_affected_services: ['Portal Web'],
                          temporary_disruption_risk: 'Blocked — required recovery capability is missing or environment is read-only.',
                          expected_recovery_objectives: [],
                          missing_capabilities: ['app_restart'],
                          missing_information: [],
                          verification_requirements: [],
                          rollback_available: true,
                        },
                        dry_run_preview: {
                          non_mutating: true,
                          preview_disclaimer: 'Dry-run preview evaluates available data only.',
                          proposed_objective: 'Restore web availability',
                          target_environment: { name: 'Prod', environment_type: 'production', connection_mode: 'quick_connect' },
                          target_service: { name: 'Portal Web', service_type: 'application' },
                          selected_runbook: { name: 'Web Application Availability Recovery', version: 1, runbook_key: 'web-app-availability-recovery' },
                          proposed_action_sequence: [
                            { step_order: 1, title: 'Verify upstream dependencies', action_key: 'verify_upstream_dependencies', description: null, timeout_seconds: 30, approval_required: false },
                          ],
                          required_capabilities: [],
                          preconditions: [{ key: 'required_capability', label: 'Required integration capability is validated', status: 'unsatisfied', mandatory: true }],
                          potential_side_effects: 'None',
                          expected_verification_checks: [],
                          rollback: { status: 'available' },
                          unresolved_risks: [],
                        },
                        duration_estimate: { label: '30–120s (configured estimate)' },
                        historical_recovery: { verified_count: 0, failed_count: 0, message: 'No verified recovery history available.' },
                      },
                      created_at: new Date().toISOString(),
                      updated_at: new Date().toISOString(),
                    },
                  },
                ],
                total: 1,
              },
            }),
          };
        }
        if (url.includes('/v1/system/status')) {
          return {
            ok: true,
            status: 200,
            json: async () => ({
              success: true,
              data: {
                environment: 'development',
                backend: { status: 'healthy', service: 'obsidian-backend', uptimeSeconds: 10 },
                database: { status: 'healthy', provider: 'postgresql', latencyMs: 2, message: 'OK' },
                aiProvider: { status: 'unconfigured', provider: null, model: null },
                targetEnvironment: { status: 'unconfigured', configured: false },
                timestamp: new Date().toISOString(),
              },
            }),
          };
        }
        return { ok: true, status: 200, json: async () => ({ success: true, data: { items: [], total: 0 } }) };
      }),
    );

    renderWithAuth(['/client/recovery']);
    await waitFor(() => {
      expect(screen.getByText('INC-5010')).toBeInTheDocument();
      expect(screen.getByText('Web Application Availability Recovery')).toBeInTheDocument();
    });
    expect(screen.getByText(/Plan Blocked from Future Execution/i)).toBeInTheDocument();
    expect(screen.getByText('Current Infrastructure')).toBeInTheDocument();
    expect(screen.getByText('Predicted Scenario')).toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: /Compare Strategies/i }));
    expect(screen.getByText('Strategy Comparison')).toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: /Preview Recovery Plan/i }));
    expect(screen.getByText('Non-Mutating Dry-Run Preview')).toBeInTheDocument();
  });

  it('renders Stage 6 Client Admin Agent Control and Approvals Review workflow', async () => {
    let decided = false;
    vi.stubGlobal(
      'fetch',
      vi.fn().mockImplementation(async (input: RequestInfo | URL, init?: RequestInit) => {
        const url = String(input);
        if (url.includes('/v1/auth/me')) {
          return {
            ok: true,
            status: 200,
            json: async () => ({
              success: true,
              data: {
                user: {
                  id: 'u-s6',
                  email: 'client@alpha.local',
                  display_name: 'Alpha Client',
                  role: 'CLIENT_ADMIN',
                  is_active: true,
                  last_login_at: null,
                  created_at: new Date().toISOString(),
                },
                organizations: [{ id: 'org-1', org_key: 'alpha-corp', name: 'Alpha Corp', is_active: true }],
              },
            }),
          };
        }
        if (url.includes('/v1/auth/csrf')) {
          return { ok: true, status: 200, json: async () => ({ success: true, data: { csrf_token: 'csrf-s6' } }) };
        }
        if (url.includes('/v1/agent-control/status')) {
          return {
            ok: true,
            status: 200,
            json: async () => ({
              success: true,
              data: {
                environments: [
                  {
                    id: 'env-1',
                    organization_id: 'org-1',
                    name: 'Staging Env',
                    environment_type: 'development',
                    agent_mode: 'assisted',
                    human_takeover_active: false,
                    human_takeover_reason: null,
                    human_takeover_by: null,
                    human_takeover_at: null,
                  },
                ],
                selected_environment_id: 'env-1',
                effective_policy: {
                  policy_revision: 1,
                  global_policy_id: 'gp-1',
                  global_policy_revision: 1,
                  organization_policy_revision: null,
                  environment_policy_revision: null,
                  agent_mode: 'assisted',
                  allowed_modes: ['observe', 'assisted', 'autonomous'],
                  is_paused: false,
                  pause_scope: null,
                  pause_reason: null,
                  human_takeover_active: false,
                  human_takeover_reason: null,
                  configuration: {
                    allowed_action_categories: ['availability'],
                    allowed_modes: ['observe', 'assisted', 'autonomous'],
                    max_automation_risk: 'medium',
                    require_approval_for_medium_and_above: true,
                    min_evidence_count: 1,
                    max_evidence_age_minutes: 60,
                    allow_production_autonomous: false,
                    require_rollback_for_autonomous: false,
                    approval_expiry_minutes: 15,
                    max_authorizations_per_incident: 3,
                    max_concurrent_recoveries_per_env: 1,
                    cooldown_seconds: 120,
                  },
                },
                recent_decisions: [
                  {
                    id: 'dec-1',
                    organization_id: 'org-1',
                    environment_id: 'env-1',
                    incident_id: 'inc-1',
                    recovery_plan_id: 'plan-1',
                    plan_revision: 1,
                    plan_content_hash: 'abc',
                    policy_revision: 1,
                    agent_mode: 'assisted',
                    decision: 'approval_required',
                    readiness_score: 85,
                    readiness_label: 'Conditional readiness',
                    risk_level: 'medium',
                    approval_required: true,
                    is_active: true,
                    valid_until: new Date(Date.now() + 600000).toISOString(),
                    decision_data: {
                      explanation: 'Assisted mode requires Client Admin approval.',
                      passed_checks: [{ code: 'ORG_OWNERSHIP_VALID', message: 'Organization ownership verified.' }],
                      failed_checks: [],
                      unknown_checks: [],
                      blocking_reasons: [],
                    },
                    created_at: new Date().toISOString(),
                    updated_at: new Date().toISOString(),
                  },
                ],
              },
            }),
          };
        }
        if (url.includes('/v1/approvals/app-1/decide') && init?.method === 'POST') {
          decided = true;
          return {
            ok: true,
            status: 200,
            json: async () => ({
              success: true,
              data: {
                approval: {
                  id: 'app-1',
                  status: 'approved',
                  plan_revision: 1,
                  requested_action: 'Web Application Availability Recovery',
                },
                safety_decision: {
                  id: 'dec-2',
                  decision: 'authorized_for_future_execution',
                },
              },
            }),
          };
        }
        if (url.includes('/v1/approvals/app-1')) {
          return {
            ok: true,
            status: 200,
            json: async () => ({
              success: true,
              data: {
                approval: {
                  id: 'app-1',
                  organization_id: 'org-1',
                  environment_id: 'env-1',
                  service_id: 'svc-1',
                  incident_id: 'inc-1',
                  recovery_plan_id: 'plan-1',
                  plan_revision: 1,
                  plan_content_hash: 'abcdef1234567890',
                  policy_revision: 1,
                  requested_action: 'Web Application Availability Recovery',
                  risk_level: 'medium',
                  readiness_score: 85,
                  status: 'pending',
                  requested_by: 'safety_gate',
                  decided_by: null,
                  decision_reason: null,
                  requested_at: new Date().toISOString(),
                  decided_at: null,
                  expires_at: new Date(Date.now() + 600000).toISOString(),
                  approval_snapshot: {
                    incident_number: 'INC-6010',
                    service_name: 'Portal Web',
                    rollback_status: 'available',
                    what_if_disruption: 'Brief restart interruption',
                  },
                },
                plan_data: {},
                safety_decision: {
                  id: 'dec-1',
                  decision_data: {
                    mandatory_checks: [{ code: 'ORG_OWNERSHIP_VALID', message: 'Organization ownership verified.' }],
                  },
                },
              },
            }),
          };
        }
        if (url.includes('/v1/approvals')) {
          return {
            ok: true,
            status: 200,
            json: async () => ({
              success: true,
              data: {
                items: decided
                  ? []
                  : [
                      {
                        id: 'app-1',
                        organization_id: 'org-1',
                        environment_id: 'env-1',
                        service_id: 'svc-1',
                        incident_id: 'inc-1',
                        recovery_plan_id: 'plan-1',
                        plan_revision: 1,
                        plan_content_hash: 'abcdef1234567890',
                        policy_revision: 1,
                        requested_action: 'Web Application Availability Recovery',
                        risk_level: 'medium',
                        readiness_score: 85,
                        status: 'pending',
                        requested_by: 'safety_gate',
                        decided_by: null,
                        decision_reason: null,
                        requested_at: new Date().toISOString(),
                        decided_at: null,
                        expires_at: new Date(Date.now() + 600000).toISOString(),
                        approval_snapshot: {
                          incident_number: 'INC-6010',
                          service_name: 'Portal Web',
                        },
                      },
                    ],
                counts: { pending: decided ? 0 : 1, approved: decided ? 1 : 0, rejected: 0, expired: 0, superseded: 0 },
                total: decided ? 0 : 1,
              },
            }),
          };
        }
        if (url.includes('/v1/system/status')) {
          return {
            ok: true,
            status: 200,
            json: async () => ({
              success: true,
              data: {
                application: 'OBSIDIAN AI',
                version: '0.1.0',
                environment: 'development',
                backend: { status: 'healthy', service: 'obsidian-backend', uptimeSeconds: 10 },
                database: { status: 'healthy', provider: 'postgresql', latencyMs: 2, message: 'OK' },
                aiProvider: { status: 'unconfigured', provider: null, model: null },
                targetEnvironment: { status: 'unconfigured', configured: false },
                timestamp: new Date().toISOString(),
              },
            }),
          };
        }
        return { ok: true, status: 200, json: async () => ({ success: true, data: { items: [], total: 0 } }) };
      }),
    );

    renderWithAuth(['/client/approvals']);
    await waitFor(() => {
      expect(screen.getByText(/INC-6010/i)).toBeInTheDocument();
    });
    fireEvent.click(screen.getByRole('button', { name: 'Review' }));
    await waitFor(() => {
      expect(screen.getByText(/Immutable Approval Review/i)).toBeInTheDocument();
    });
    fireEvent.click(screen.getByRole('button', { name: /Approve Recovery Plan/i }));
    await waitFor(() => {
      expect(screen.getByText(/No approval requests in "pending"/i)).toBeInTheDocument();
    });
  });

  it('renders Stage 7 Execution Timeline, awaiting verification banner, and rollback control', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn().mockImplementation(async (input: RequestInfo | URL) => {
        const url = String(input);
        if (url.includes('/v1/auth/me')) {
          return {
            ok: true,
            status: 200,
            json: async () => ({
              success: true,
              data: {
                user: {
                  id: 'u-s7',
                  email: 'client@alpha.local',
                  display_name: 'Alpha Client',
                  role: 'CLIENT_ADMIN',
                  is_active: true,
                  last_login_at: null,
                  created_at: new Date().toISOString(),
                },
                organizations: [{ id: 'org-1', org_key: 'alpha-corp', name: 'Alpha Corp', is_active: true }],
              },
            }),
          };
        }
        if (url.includes('/v1/auth/csrf')) {
          return { ok: true, status: 200, json: async () => ({ success: true, data: { csrf_token: 'csrf-s7' } }) };
        }
        if (url.includes('/v1/recovery-plans') && !url.includes('/history')) {
          return {
            ok: true,
            status: 200,
            json: async () => ({
              success: true,
              data: {
                items: [
                  {
                    incident_id: 'inc-s7',
                    incident_number: 'INC-7010',
                    title: 'Sandbox Web Down',
                    category: 'availability',
                    severity: 'medium',
                    priority_score: 70,
                    priority_band: 'P2',
                    service_id: 'svc-s7',
                    service_name: 'Sandbox Web',
                    service_type: 'application',
                    investigation_status: 'completed',
                    recovery_plan: {
                      id: 'plan-s7',
                      organization_id: 'org-1',
                      environment_id: 'env-1',
                      service_id: 'svc-s7',
                      incident_id: 'inc-s7',
                      investigation_id: null,
                      investigation_revision: 1,
                      runbook_id: 'rb-1',
                      runbook_version: 1,
                      plan_revision: 1,
                      status: 'ready_for_safety_evaluation',
                      strategy_summary: 'Web Application Availability Recovery (v1)',
                      estimated_duration_seconds: 60,
                      risk_level: 'medium',
                      readiness_score: 90,
                      estimated_impact: 'Brief restart',
                      rollback_available: true,
                      rollback_status: 'available',
                      duration_source: 'configured_estimate',
                      content_hash: 'hash-s7',
                      is_active: true,
                      plan_data: {
                        selected_candidate: { runbook_name: 'Web Application Availability Recovery' },
                        candidates: [],
                        strategy_comparison: [],
                        duration_estimate: { label: '30–120s' },
                        historical_recovery: { verified_count: 0, failed_count: 0, message: 'No history' },
                      },
                      created_at: new Date().toISOString(),
                      updated_at: new Date().toISOString(),
                    },
                    safety_decision: {
                      id: 'dec-s7',
                      agent_mode: 'assisted',
                      decision: 'authorized_for_future_execution',
                      readiness_score: 90,
                      readiness_label: 'High readiness',
                      risk_level: 'medium',
                      approval_required: true,
                      is_active: true,
                      decision_data: { explanation: 'Authorized by Client Admin.' },
                      created_at: new Date().toISOString(),
                      updated_at: new Date().toISOString(),
                    },
                  },
                ],
                total: 1,
              },
            }),
          };
        }
        if (url.includes('/v1/executions')) {
          return {
            ok: true,
            status: 200,
            json: async () => ({
              success: true,
              data: {
                items: [
                  {
                    id: 'exe-s7-1',
                    organization_id: 'org-1',
                    environment_id: 'env-1',
                    service_id: 'svc-s7',
                    incident_id: 'inc-s7',
                    recovery_plan_id: 'plan-s7',
                    plan_revision: 1,
                    agent_mode: 'assisted',
                    trigger_source: 'manual',
                    parent_execution_id: null,
                    is_rollback: false,
                    rollback_eligible: true,
                    is_active: false,
                    status: 'awaiting_verification',
                    idempotency_key: 'exec:plan-s7:rev1',
                    pre_action_state: { mode: 'unavailable' },
                    verification_handoff: { awaiting_stage8_verification: true },
                    error_summary: null,
                    started_at: new Date().toISOString(),
                    completed_at: new Date().toISOString(),
                    created_at: new Date().toISOString(),
                    steps: [
                      {
                        id: 'st-1',
                        execution_id: 'exe-s7-1',
                        step_order: 1,
                        title: 'Restart web application service',
                        action_key: 'restart_application_service',
                        status: 'succeeded',
                        attempt_number: 1,
                        duration_ms: 42,
                        dispatched: true,
                        uncertain_outcome: false,
                        result_data: {},
                        error_message: null,
                      },
                    ],
                  },
                ],
                total: 1,
              },
            }),
          };
        }
        if (url.includes('/v1/system/status')) {
          return {
            ok: true,
            status: 200,
            json: async () => ({
              success: true,
              data: {
                application: 'OBSIDIAN AI',
                version: '0.1.0',
                environment: 'development',
                backend: { status: 'healthy', service: 'obsidian-backend', uptimeSeconds: 10 },
                database: { status: 'healthy', provider: 'postgresql', latencyMs: 2, message: 'OK' },
                aiProvider: { status: 'unconfigured', provider: null, model: null },
                targetEnvironment: { status: 'unconfigured', configured: false },
                timestamp: new Date().toISOString(),
              },
            }),
          };
        }
        return { ok: true, status: 200, json: async () => ({ success: true, data: { items: [], total: 0 } }) };
      }),
    );

    renderWithAuth(['/client/recovery']);
    await waitFor(() => {
      expect(screen.getByText('INC-7010')).toBeInTheDocument();
      expect(screen.getByRole('button', { name: /Execute Authorized Sandbox Plan/i })).toBeInTheDocument();
    });

    fireEvent.click(screen.getByRole('button', { name: /Execution \(1\)/i }));
    await waitFor(() => {
      expect(screen.getByText(/Action completed — awaiting independent verification/i)).toBeInTheDocument();
      expect(screen.getByRole('button', { name: /Execute Rollback/i })).toBeInTheDocument();
    });
  });

  it('renders Stage 8 Independent Verification tab with checks, before/after comparison, and stabilization status', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn().mockImplementation(async (input: RequestInfo | URL) => {
        const url = String(input);
        if (url.includes('/v1/auth/me')) {
          return {
            ok: true,
            status: 200,
            json: async () => ({
              success: true,
              data: {
                user: {
                  id: 'u-s8',
                  email: 'client@alpha.local',
                  display_name: 'Alpha Client',
                  role: 'CLIENT_ADMIN',
                  is_active: true,
                  last_login_at: null,
                  created_at: new Date().toISOString(),
                },
                organizations: [{ id: 'org-1', org_key: 'alpha-corp', name: 'Alpha Corp', is_active: true }],
              },
            }),
          };
        }
        if (url.includes('/v1/auth/csrf')) {
          return { ok: true, status: 200, json: async () => ({ success: true, data: { csrf_token: 'csrf-s8' } }) };
        }
        if (url.includes('/v1/recovery-plans') && !url.includes('/history')) {
          return {
            ok: true,
            status: 200,
            json: async () => ({
              success: true,
              data: {
                items: [
                  {
                    incident_id: 'inc-s8',
                    incident_number: 'INC-8010',
                    title: 'Sandbox Web Verified',
                    category: 'availability',
                    severity: 'high',
                    priority_score: 75,
                    priority_band: 'P1',
                    service_id: 'svc-s8',
                    service_name: 'Sandbox Web',
                    service_type: 'application',
                    investigation_status: 'completed',
                    recovery_plan: {
                      id: 'plan-s8',
                      organization_id: 'org-1',
                      environment_id: 'env-1',
                      service_id: 'svc-s8',
                      incident_id: 'inc-s8',
                      investigation_id: null,
                      investigation_revision: 1,
                      runbook_id: 'rb-1',
                      runbook_version: 1,
                      plan_revision: 1,
                      status: 'ready_for_safety_evaluation',
                      strategy_summary: 'Web Application Availability Recovery (v1)',
                      estimated_duration_seconds: 60,
                      risk_level: 'medium',
                      readiness_score: 95,
                      estimated_impact: 'Brief restart',
                      rollback_available: true,
                      rollback_status: 'available',
                      duration_source: 'configured_estimate',
                      content_hash: 'hash-s8',
                      is_active: true,
                      plan_data: {
                        selected_candidate: { runbook_name: 'Web Application Availability Recovery' },
                        candidates: [],
                        strategy_comparison: [],
                        duration_estimate: { label: '30–120s' },
                        historical_recovery: { verified_count: 1, failed_count: 0, message: '1 verified' },
                      },
                      created_at: new Date().toISOString(),
                      updated_at: new Date().toISOString(),
                    },
                    safety_decision: null,
                  },
                ],
                total: 1,
              },
            }),
          };
        }
        if (url.includes('/v1/verifications')) {
          return {
            ok: true,
            status: 200,
            json: async () => ({
              success: true,
              data: {
                items: [
                  {
                    id: 'vr-1',
                    organization_id: 'org-1',
                    environment_id: 'env-1',
                    service_id: 'svc-s8',
                    incident_id: 'inc-s8',
                    execution_id: 'exe-1',
                    verification_status: 'verified',
                    verification_score: 100,
                    recovery_attribution: 'obsidian_executed_recovery',
                    stabilization_required_count: 3,
                    stabilization_observed_count: 3,
                    stabilization_started_at: new Date().toISOString(),
                    last_observation_at: new Date().toISOString(),
                    verification_deadline: null,
                    is_active: false,
                    summary: 'Recovery independently verified after 3 distinct healthy observation(s).',
                    result_data: {
                      checks: [
                        {
                          check_id: 'http_availability',
                          name: 'HTTP Availability',
                          expected_condition: 'HTTP 2xx',
                          actual_observation: 'Health check status: healthy',
                          evidence_timestamp: new Date().toISOString(),
                          evidence_source: 'http',
                          mandatory: true,
                          result: 'pass',
                        },
                      ],
                      before_after: {
                        before: { health_status: 'unreachable', response_time_ms: null, timestamp: new Date().toISOString() },
                        after: { health_status: 'healthy', response_time_ms: 42, timestamp: new Date().toISOString() },
                      },
                      timeline: [{ timestamp: new Date().toISOString(), event: 'recovery_verified', detail: 'Verified 3/3' }],
                    },
                    started_at: new Date().toISOString(),
                    completed_at: new Date().toISOString(),
                  },
                ],
                total: 1,
              },
            }),
          };
        }
        if (url.includes('/v1/system/status')) {
          return {
            ok: true,
            status: 200,
            json: async () => ({
              success: true,
              data: {
                application: 'OBSIDIAN AI',
                version: '0.1.0',
                environment: 'development',
                backend: { status: 'healthy', service: 'obsidian-backend', uptimeSeconds: 10 },
                database: { status: 'healthy', provider: 'postgresql', latencyMs: 2, message: 'OK' },
                aiProvider: { status: 'unconfigured', provider: null, model: null },
                targetEnvironment: { status: 'unconfigured', configured: false },
                timestamp: new Date().toISOString(),
              },
            }),
          };
        }
        return { ok: true, status: 200, json: async () => ({ success: true, data: { items: [], total: 0 } }) };
      }),
    );

    renderWithAuth(['/client/recovery']);
    await waitFor(() => {
      expect(screen.getByText('INC-8010')).toBeInTheDocument();
      expect(screen.getByRole('button', { name: /Verification \(1\)/i })).toBeInTheDocument();
    });

    fireEvent.click(screen.getByRole('button', { name: /Verification \(1\)/i }));
    await waitFor(() => {
      expect(screen.getByText(/Coverage: 100\/100/i)).toBeInTheDocument();
      expect(screen.getByText(/HTTP Availability/i)).toBeInTheDocument();
      expect(screen.getByText(/Before Recovery/i)).toBeInTheDocument();
    });
  });

  it('renders Stage 9 Client Admin Failure Simulator with connected NOVA STORE sandbox and scenarios', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn().mockImplementation(async (input: RequestInfo | URL) => {
        const url = String(input);
        if (url.includes('/v1/auth/me')) {
          return {
            ok: true,
            status: 200,
            json: async () => ({
              success: true,
              data: {
                user: {
                  id: 'u-cli-9',
                  email: 'nova@novastore.example',
                  display_name: 'Nova Client Admin',
                  role: 'CLIENT_ADMIN',
                  is_active: true,
                  last_login_at: null,
                  created_at: new Date().toISOString(),
                },
                organizations: [{ id: 'org-nova', name: 'NOVA STORE Corp', slug: 'nova-store' }],
              },
            }),
          };
        }
        if (url.includes('/v1/auth/csrf')) {
          return { ok: true, status: 200, json: async () => ({ success: true, data: { csrf_token: 'c-9' } }) };
        }
        if (url.includes('/v1/system/status')) {
          return {
            ok: true,
            status: 200,
            json: async () => ({
              success: true,
              data: {
                application: 'OBSIDIAN AI',
                version: '0.1.0',
                environment: 'development',
                backend: { status: 'healthy', service: 'obsidian-backend', uptimeSeconds: 10 },
                database: { status: 'healthy', provider: 'postgresql', latencyMs: 2, message: 'OK' },
                aiProvider: { status: 'unconfigured', provider: null, model: null },
                targetEnvironment: { status: 'unconfigured', configured: false },
                timestamp: new Date().toISOString(),
              },
            }),
          };
        }
        if (url.includes('/v1/simulator/status')) {
          return {
            ok: true,
            status: 200,
            json: async () => ({
              success: true,
              data: {
                connected: true,
                reachable: true,
                sandbox: {
                  connection_id: 'conn-nova',
                  connection_name: 'NOVA STORE',
                  environment_id: 'env-nova',
                  environment_name: 'nova-sandbox',
                  environment_type: 'demonstration',
                  website_url: 'http://127.0.0.1:5174',
                  integration_api_url: 'http://127.0.0.1:8001',
                },
                active_scenario: null,
                scenario_started_at: null,
                scenario_expires_at: null,
                services: {
                  'nova-storefront': { health_status: 'healthy' },
                  'nova-api': { health_status: 'healthy' },
                },
                scenarios: [
                  {
                    id: 'api_unavailable',
                    code: 'B',
                    name: 'Application API Unavailable',
                    description: 'Makes NOVA Application API fail product and order requests.',
                    expected_symptoms: 'Product loading and checkout fail with HTTP 503.',
                    affected_service: 'nova-api',
                  },
                ],
                observed_incidents: [],
              },
            }),
          };
        }
        return { ok: true, status: 200, json: async () => ({ success: true, data: { items: [], total: 0 } }) };
      }),
    );

    renderWithAuth(['/client/failure-simulator']);
    await waitFor(() => {
      expect(screen.getByText('NOVA STORE')).toBeInTheDocument();
      expect(screen.getByText(/Scenario B: Application API Unavailable/i)).toBeInTheDocument();
      expect(screen.getByRole('button', { name: /Reset Demonstration/i })).toBeInTheDocument();
    });
  });

  it('shows diagnostic error with Retry instead of locking to /login when backend or database is unavailable', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn().mockImplementation(async (input: RequestInfo | URL) => {
        const url = String(input);
        if (url.includes('/v1/system/status')) {
          return {
            ok: true,
            status: 200,
            json: async () => ({
              success: true,
              data: {
                application: 'OBSIDIAN AI',
                version: '0.1.0',
                environment: 'development',
                backend: { status: 'healthy', service: 'obsidian-backend', uptimeSeconds: 10 },
                database: { status: 'unhealthy', provider: 'postgresql', message: 'PostgreSQL offline' },
                aiProvider: { status: 'unconfigured', provider: null, model: null },
                targetEnvironment: { status: 'unconfigured', configured: false },
                devAccessEnabled: true,
                timestamp: new Date().toISOString(),
              },
            }),
          };
        }
        return { ok: false, status: 401, json: async () => ({ success: false }) };
      }),
    );

    renderWithAuth(['/client/incidents']);
    await waitFor(() => {
      expect(screen.getByText('PostgreSQL Database Unavailable')).toBeInTheDocument();
      expect(screen.getByRole('button', { name: /Retry Connection/i })).toBeInTheDocument();
    });
  });

  it('renders Stage 10 Client Admin Reports & Analytics with KPIs, Business Impact, and PDF/CSV export links', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn().mockImplementation(async (input: RequestInfo | URL) => {
        const url = String(input);
        if (url.includes('/v1/auth/me')) {
          return {
            ok: true,
            status: 200,
            json: async () => ({
              success: true,
              data: {
                user: {
                  id: 'u-cli-10',
                  email: 's10@obsidian.local',
                  display_name: 'S10 Client',
                  role: 'CLIENT_ADMIN',
                  is_active: true,
                  last_login_at: null,
                  created_at: new Date().toISOString(),
                },
                organizations: [{ id: 'org-10', name: 'NOVA STORE Corp', slug: 'nova-store' }],
              },
            }),
          };
        }
        if (url.includes('/v1/auth/csrf')) {
          return { ok: true, status: 200, json: async () => ({ success: true, data: { csrf_token: 'c-10' } }) };
        }
        if (url.includes('/v1/system/status')) {
          return {
            ok: true,
            status: 200,
            json: async () => ({
              success: true,
              data: {
                application: 'OBSIDIAN AI',
                version: '0.1.0',
                environment: 'development',
                backend: { status: 'healthy', service: 'obsidian-backend', uptimeSeconds: 10 },
                database: { status: 'healthy', provider: 'postgresql', latencyMs: 2, message: 'OK' },
                aiProvider: { status: 'unconfigured', provider: null, model: null },
                targetEnvironment: { status: 'unconfigured', configured: false },
                devAccessEnabled: true,
                timestamp: new Date().toISOString(),
              },
            }),
          };
        }
        if (url.includes('/v1/analytics/overview')) {
          return {
            ok: true,
            status: 200,
            json: async () => ({
              success: true,
              data: {
                reporting_period: { start: new Date().toISOString(), end: new Date().toISOString() },
                data_freshness: null,
                total_incidents: 2,
                active_incidents: 1,
                verified_resolved_incidents: 1,
                mttd: { value: 15, unit: 'seconds', sample_count: 1, definition: 'MTTD', available: true, unavailable_reason: null },
                mtta: { value: null, unit: 'seconds', sample_count: 0, definition: 'MTTA', available: false, unavailable_reason: 'None' },
                mttr: { value: 120, unit: 'seconds', sample_count: 1, definition: 'MTTR', available: true, unavailable_reason: null },
                verified_automation_success_rate: { value: 100, unit: 'percent', sample_count: 1, definition: 'Auto', available: true, unavailable_reason: null },
                action_completion_rate: { value: 100, unit: 'percent', sample_count: 1, definition: 'Comp', available: true, unavailable_reason: null },
                recurrence_rate: { value: 0, unit: 'percent', sample_count: 2, definition: 'Rec', available: true, unavailable_reason: null },
                observed_availability: { value: 99.5, unit: 'percent', sample_count: 20, coverage_pct: 100, definition: 'Avail', available: true, unavailable_reason: null },
              },
            }),
          };
        }
        if (url.includes('/v1/analytics/business-impact')) {
          return {
            ok: true,
            status: 200,
            json: async () => ({
              success: true,
              data: {
                merged_downtime_minutes: 5,
                direct_impacts: [],
                potential_impacts: [],
                unmapped_affected_services: [],
                financial_estimate: { configured: false, label: 'Financial impact not configured.', estimated_downtime_cost: null, currency: null },
                reliability_objectives: [],
              },
            }),
          };
        }
        if (url.includes('/v1/analytics/incidents')) {
          return {
            ok: true,
            status: 200,
            json: async () => ({
              success: true,
              data: { total: 2, escalated: 0, recurrent: 0, trend: [], by_severity: [], by_category: [], by_source: [], top_services: [] },
            }),
          };
        }
        if (url.includes('/v1/analytics/recovery')) {
          return {
            ok: true,
            status: 200,
            json: async () => ({ success: true, data: { funnel: {}, runbooks: [], before_after_comparisons: [] } }),
          };
        }
        if (url.includes('/v1/analytics/reliability')) {
          return { ok: true, status: 200, json: async () => ({ success: true, data: { services: [], total_services: 0 } }) };
        }
        return { ok: true, status: 200, json: async () => ({ success: true, data: { items: [], total: 0 } }) };
      }),
    );

    renderWithAuth(['/client/reports']);
    await waitFor(() => {
      expect(screen.getByRole('heading', { name: 'Reports & Analytics' })).toBeInTheDocument();
      expect(screen.getByText('120s')).toBeInTheDocument();
      expect(screen.getByText('Not configured')).toBeInTheDocument();
    });

    fireEvent.click(screen.getByRole('button', { name: 'Reports' }));
    await waitFor(() => {
      expect(screen.getByText(/Operations PDF/i)).toBeInTheDocument();
      expect(screen.getByText(/incidents.csv/i)).toBeInTheDocument();
    });
  });
});
