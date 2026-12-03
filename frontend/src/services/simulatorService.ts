import { apiGet, apiPost } from './apiClient';

export interface SimulatorScenario {
  id: string;
  code: string;
  name: string;
  description: string;
  expected_symptoms: string;
  affected_service: string;
}

export interface SimulatorObservedIncident {
  id: string;
  incident_number: string;
  title: string;
  status: string;
  severity: string;
  detected_at: string;
  verification_status: string | null;
  verification_score: number | null;
  is_active: boolean;
}

export interface SimulatorStatusResponse {
  connected: boolean;
  reachable?: boolean;
  sandbox: {
    connection_id: string;
    connection_name: string;
    environment_id: string;
    environment_name: string;
    environment_type: string;
    website_url: string | null;
    integration_api_url: string | null;
  } | null;
  active_scenario: string | null;
  scenario_started_at: string | null;
  scenario_expires_at: string | null;
  services: Record<string, { health_status: string; [key: string]: unknown }>;
  scenarios: SimulatorScenario[];
  observed_incidents: SimulatorObservedIncident[];
}

export function getSimulatorStatus(organizationId?: string): Promise<SimulatorStatusResponse> {
  const q = organizationId ? `?organization_id=${encodeURIComponent(organizationId)}` : '';
  return apiGet<SimulatorStatusResponse>(`/v1/simulator/status${q}`);
}

export function activateSimulatorScenario(payload: {
  connection_id: string;
  scenario_id: string;
  duration_seconds?: number;
}): Promise<{ activated: boolean; scenario_id: string; scenario_started_at: string }> {
  return apiPost('/v1/simulator/activate', payload);
}

export function resetSimulatorSandbox(connectionId: string): Promise<{ reset: boolean; reset_at: string }> {
  return apiPost('/v1/simulator/reset', { connection_id: connectionId });
}
