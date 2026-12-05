export type ServiceHealthState = 'HEALTHY' | 'DEGRADED' | 'UNHEALTHY' | 'UNKNOWN';

export type SeverityCode = 'SEV-1' | 'SEV-2' | 'SEV-3' | 'SEV-4';

export type LifecycleStatus =
  | 'IDLE'
  | 'ACTIVATING'
  | 'ACTIVE'
  | 'RECOVERING'
  | 'RESOLVED'
  | 'FAILED';

export interface ServiceOverviewItem {
  key: string;
  name: string;
  status: ServiceHealthState;
  response_time_ms: number | null;
  last_checked_at: string;
  active_incidents: number;
  simulation_state: string;
}

export interface MonitoringMetrics {
  api_response_time_ms: number | null;
  api_error_count: number;
  api_total_requests: number;
  api_error_rate_percent: number;
  worker_heartbeat_age_seconds: number | null;
  db_connected: boolean;
  integration_connected: boolean;
  active_scenario_count: number;
  pending_orders: number;
  processed_orders: number;
}

export interface ControlCenterOverview {
  observed_at: string;
  services: ServiceOverviewItem[];
  monitoring: MonitoringMetrics;
}

export interface ControlScenario {
  id: string;
  name: string;
  description: string;
  severity: SeverityCode;
  severity_label: string;
  affected_service: string;
  expected_impact: string;
  expected_obsidian_detection: string;
  reused_sandbox_scenario: string | null;
  requires_confirmation: boolean;
  lifecycle_status: LifecycleStatus;
  activated_at: string | null;
  expires_at: string | null;
}

export interface ScenarioHistoryEntry {
  id: string;
  scenario_id: string;
  scenario_name: string;
  severity: SeverityCode;
  affected_service: string;
  activated_at: string;
  recovered_at: string | null;
  duration_seconds: number;
  lifecycle_status: LifecycleStatus;
  operator_action: string;
  outcome: string;
  is_simulated: boolean;
}
