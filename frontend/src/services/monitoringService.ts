import { apiGet, apiPost, apiPut } from './apiClient';
import type { PaginatedData } from '../types/operations';

export interface MonitoringStatusData {
  enabled: boolean;
  running: boolean;
  leader_lock_acquired?: boolean;
  interval_seconds: number;
  max_concurrent_checks?: number;
  retention_days?: number;
  cycles_completed?: number;
  last_cycle_started_at?: string | null;
  last_cycle_completed_at: string | null;
  last_cycle_duration_ms?: number | null;
  active_monitored_services: number;
  failed_collectors_last_cycle?: number;
  last_error?: string | null;
  freshness_status: 'fresh' | 'stale' | 'disabled';
}

export interface MonitoringConfigItem {
  id: string;
  service_id: string;
  organization_id: string | null;
  environment_id: string | null;
  collector_type: 'http' | 'database' | 'worker';
  target_url: string | null;
  health_endpoint: string | null;
  check_interval_seconds: number;
  timeout_seconds: number;
  failure_threshold: number;
  recovery_threshold: number;
  latency_threshold_ms: number;
  cpu_threshold_pct: number;
  memory_threshold_pct: number;
  heartbeat_ttl_seconds: number;
  grace_period_seconds: number;
  cooldown_seconds: number;
  maintenance_mode: boolean;
  is_enabled: boolean;
  is_approved: boolean;
  last_run_at: string | null;
  last_error: string | null;
  created_at: string;
  updated_at: string;
}

export interface HealthCheckItem {
  id: string;
  service_id: string;
  incident_id: string | null;
  check_type: string;
  status: string;
  response_time_ms: number | null;
  result_data: Record<string, unknown>;
  checked_at: string;
}

export interface MetricSampleItem {
  id: string;
  service_id: string;
  metric_name: string;
  value: number;
  unit: string;
  source: string;
  is_seed: boolean;
  recorded_at: string;
}

export interface ServiceMetricsResponse extends PaginatedData<MetricSampleItem> {
  summary: {
    cpu_utilization: number | null;
    memory_utilization: number | null;
    response_latency: number | null;
    db_connection_latency: number | null;
    worker_heartbeat_age: number | null;
    sample_count: number;
    availability_pct: number | null;
    error_rate_pct: number | null;
  };
}

export interface ServiceLogItem {
  id: string;
  service_id: string;
  level: string;
  component: string;
  message: string;
  error_code: string | null;
  correlation_id: string | null;
  request_id: string | null;
  source: string;
  is_seed: boolean;
  logged_at: string;
}

export interface IncidentCorrelationItem {
  id: string;
  correlation_group_id: string;
  incident_id: string;
  related_incident_id: string;
  related_incident_number: string | null;
  related_incident_title: string | null;
  related_incident_severity: string | null;
  related_incident_status: string | null;
  relationship_type: string;
  reason: string;
  created_at: string;
}

export interface PriorityBreakdownData {
  incident_id: string;
  incident_number: string;
  priority_score: number | null;
  priority_band: string | null;
  severity: string;
  severity_explanation: string | null;
  breakdown: {
    total_score?: number;
    priority_band?: string;
    model?: string;
    factors?: Record<string, Record<string, unknown>>;
  };
}

export function fetchMonitoringStatus(organizationId?: string): Promise<MonitoringStatusData> {
  const q = organizationId ? `?organization_id=${encodeURIComponent(organizationId)}` : '';
  return apiGet<MonitoringStatusData>(`/v1/monitoring/status${q}`);
}

export function triggerMonitoringCycle(): Promise<Record<string, unknown>> {
  return apiPost<Record<string, unknown>>('/v1/monitoring/cycle');
}

export function fetchServiceMonitoringConfig(
  serviceId: string,
): Promise<{ configured: boolean; config: MonitoringConfigItem | null }> {
  return apiGet<{ configured: boolean; config: MonitoringConfigItem | null }>(
    `/v1/services/${serviceId}/monitoring`,
  );
}

export function upsertServiceMonitoringConfig(
  serviceId: string,
  payload: Partial<MonitoringConfigItem> & { collector_type: 'http' | 'database' | 'worker' },
): Promise<MonitoringConfigItem> {
  return apiPut<MonitoringConfigItem>(`/v1/services/${serviceId}/monitoring`, payload);
}

export function fetchServiceHealthChecks(
  serviceId: string,
  limit = 15,
): Promise<PaginatedData<HealthCheckItem>> {
  return apiGet<PaginatedData<HealthCheckItem>>(`/v1/services/${serviceId}/health-checks?limit=${limit}`);
}

export function fetchServiceMetrics(serviceId: string, limit = 20): Promise<ServiceMetricsResponse> {
  return apiGet<ServiceMetricsResponse>(`/v1/services/${serviceId}/metrics?limit=${limit}`);
}

export function fetchServiceLogs(
  serviceId: string,
  limit = 20,
  level?: string,
): Promise<PaginatedData<ServiceLogItem>> {
  const q = level ? `&level=${encodeURIComponent(level)}` : '';
  return apiGet<PaginatedData<ServiceLogItem>>(`/v1/services/${serviceId}/logs?limit=${limit}${q}`);
}

export function fetchIncidentCorrelations(
  incidentId: string,
): Promise<{ items: IncidentCorrelationItem[]; total: number }> {
  return apiGet<{ items: IncidentCorrelationItem[]; total: number }>(
    `/v1/incidents/${incidentId}/correlations`,
  );
}

export function fetchIncidentPriorityBreakdown(incidentId: string): Promise<PriorityBreakdownData> {
  return apiGet<PriorityBreakdownData>(`/v1/incidents/${incidentId}/priority-breakdown`);
}
