import { render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { AppRoutes } from '../App';

describe('OBSIDIAN AI Frontend Foundation', () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it('renders the application shell and all seven navigation links', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn().mockImplementation(async (input: RequestInfo | URL) => {
        const url = String(input);
        if (url.includes('/v1/dashboard/summary')) {
          return {
            ok: true,
            status: 200,
            json: async () => ({
              success: true,
              data: {
                total_services: 0,
                total_incidents: 0,
                active_incidents: 0,
                critical_active_incidents: 0,
                verified_resolved_incidents: 0,
                seed_services_count: 0,
                seed_incidents_count: 0,
                service_health_distribution: {
                  unknown: 0,
                  healthy: 0,
                  degraded: 0,
                  unhealthy: 0,
                  unreachable: 0,
                },
                recent_incidents: [],
                mttr_seconds: null,
                automation_success_rate: null,
                ai_accuracy: null,
                metrics_status: 'unavailable_in_stage_1b',
              },
            }),
          };
        }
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
              database: {
                status: 'unconfigured',
                provider: 'postgresql',
                message: 'DATABASE_URL is not configured',
              },
              aiProvider: { status: 'unconfigured', provider: null, model: null },
              targetEnvironment: { status: 'unconfigured', configured: false },
              timestamp: new Date().toISOString(),
            },
          }),
        };
      }),
    );

    render(
      <MemoryRouter initialEntries={['/']}>
        <AppRoutes />
      </MemoryRouter>,
    );

    expect(screen.getByText('OBSIDIAN AI')).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'Overview' })).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'Incidents' })).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'AI Investigation' })).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'Runbooks & Recovery' })).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'Failure Simulator' })).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'Agent Control Center' })).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'Audit & Analytics' })).toBeInTheDocument();

    await waitFor(() => {
      expect(screen.getByText('Backend: Connected')).toBeInTheDocument();
    });
    expect(screen.getByText('PostgreSQL: Unconfigured')).toBeInTheDocument();
    await waitFor(() => {
      expect(screen.getByText('Registered Services')).toBeInTheDocument();
    });
    expect(screen.getByText('Active Incidents')).toBeInTheDocument();
  });

  it('displays PostgreSQL Healthy badge when backend reports healthy database', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn().mockImplementation(async (input: RequestInfo | URL) => {
        const url = String(input);
        if (url.includes('/v1/dashboard/summary')) {
          return {
            ok: true,
            status: 200,
            json: async () => ({
              success: true,
              data: {
                total_services: 2,
                total_incidents: 1,
                active_incidents: 1,
                critical_active_incidents: 0,
                verified_resolved_incidents: 0,
                seed_services_count: 0,
                seed_incidents_count: 0,
                service_health_distribution: {
                  unknown: 2,
                  healthy: 0,
                  degraded: 0,
                  unhealthy: 0,
                  unreachable: 0,
                },
                recent_incidents: [],
                mttr_seconds: null,
                automation_success_rate: null,
                ai_accuracy: null,
                metrics_status: 'unavailable_in_stage_1b',
              },
            }),
          };
        }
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
              database: {
                status: 'healthy',
                provider: 'postgresql',
                latencyMs: 2,
                message: 'PostgreSQL connection verified',
              },
              aiProvider: { status: 'unconfigured', provider: null, model: null },
              targetEnvironment: { status: 'unconfigured', configured: false },
              timestamp: new Date().toISOString(),
            },
          }),
        };
      }),
    );

    render(
      <MemoryRouter initialEntries={['/']}>
        <AppRoutes />
      </MemoryRouter>,
    );

    await waitFor(() => {
      expect(screen.getByText('PostgreSQL: Healthy')).toBeInTheDocument();
    });
    expect(screen.getByText('Live PostgreSQL')).toBeInTheDocument();
  });

  it('displays backend unavailable alert when API request fails', async () => {
    vi.stubGlobal('fetch', vi.fn().mockRejectedValue(new Error('Connection refused')));

    render(
      <MemoryRouter initialEntries={['/']}>
        <AppRoutes />
      </MemoryRouter>,
    );

    await waitFor(() => {
      expect(screen.getByRole('alert')).toBeInTheDocument();
    });
    expect(screen.getByText(/Backend API Unavailable/)).toBeInTheDocument();
    expect(screen.getByText('Backend: Unavailable')).toBeInTheDocument();
  });

  it('renders each deferred module route cleanly', async () => {
    vi.stubGlobal('fetch', vi.fn().mockRejectedValue(new Error('Offline')));

    const routes = [
      { path: '/incidents', heading: 'Incidents' },
      { path: '/investigation', heading: 'AI Investigation' },
      { path: '/runbooks', heading: 'Runbooks & Recovery' },
      { path: '/failure-simulator', heading: 'Failure Simulator' },
      { path: '/agent-control', heading: 'Agent Control Center' },
      { path: '/audit', heading: 'Audit & Analytics' },
    ];

    for (const route of routes) {
      const { unmount } = render(
        <MemoryRouter initialEntries={[route.path]}>
          <AppRoutes />
        </MemoryRouter>,
      );

      expect(screen.getByRole('heading', { name: route.heading })).toBeInTheDocument();
      unmount();
    }
  });
});
