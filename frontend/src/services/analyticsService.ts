import { apiGet, apiPut } from './apiClient';

export interface KpiMetric {
  value: number | null;
  unit: string;
  sample_count: number;
  definition: string;
  available: boolean;
  unavailable_reason: string | null;
  coverage_pct?: number;
  verified_success_count?: number;
  pending_verification_count?: number;
  uncertain_count?: number;
  recurrent_count?: number;
}

export interface AnalyticsOverviewData {
  reporting_period: { start: string; end: string };
  data_freshness: string | null;
  total_incidents: number;
  active_incidents: number;
  verified_resolved_incidents: number;
  mttd: KpiMetric;
  mtta: KpiMetric;
  mttr: KpiMetric;
  verified_automation_success_rate: KpiMetric;
  action_completion_rate: KpiMetric;
  recurrence_rate: KpiMetric;
  observed_availability: KpiMetric;
}

export interface ServiceReliabilityItem {
  service_id: string;
  service_name: string;
  service_key: string;
  service_type: string;
  health_status: string;
  observed_availability_pct: number | null;
  total_observations: number;
  avg_latency_ms: number | null;
  incident_count: number;
  verified_recovery_count: number;
  recurrence_count: number;
  last_healthy_at: string | null;
}

export interface IncidentIntelligenceData {
  total: number;
  escalated: number;
  recurrent: number;
  trend: { date: string; count: number }[];
  by_severity: { name: string; value: number }[];
  by_category: { name: string; value: number }[];
  by_source: { name: string; value: number }[];
  top_services: { service_name: string; incident_count: number }[];
}

export interface RecoveryEffectivenessData {
  funnel: Record<string, number>;
  runbooks: Array<{
    runbook_key: string;
    name: string;
    version: number | null;
    usage_count: number;
    executions: number;
    verified_recoveries: number;
    determinate_failures: number;
    pending_or_unknown: number;
  }>;
  before_after_comparisons: Array<{
    verification_id: string;
    incident_id: string;
    verification_status: string;
    verification_score: number;
    before_after: {
      before?: { health_status?: string; response_time_ms?: number | null };
      after?: { health_status?: string; response_time_ms?: number | null };
    };
  }>;
}

export interface BusinessImpactData {
  merged_downtime_minutes: number;
  direct_impacts: Array<{
    incident_id: string;
    incident_number: string;
    business_function: string;
    criticality: string;
    impact_type: string;
    duration_minutes: number;
    status: string;
  }>;
  potential_impacts: Array<{
    incident_id: string;
    incident_number: string;
    business_function: string;
    impact_type: string;
    dependency_type: string;
  }>;
  unmapped_affected_services: string[];
  financial_estimate: {
    configured: boolean;
    label: string;
    is_demo_estimate?: boolean;
    currency: string | null;
    cost_per_minute?: number;
    merged_downtime_minutes?: number;
    estimated_downtime_cost: number | null;
    formula?: string;
    assumptions?: string;
    limitations?: string;
  };
  reliability_objectives: Array<{
    objective: string;
    target: string;
    measured: string;
    status: 'met' | 'missed' | 'insufficient_data';
  }>;
}

export interface PlatformAnalyticsData {
  reporting_period: { start: string; end: string };
  organizations_total: number;
  organizations_active: number;
  environments_total: number;
  services_total: number;
  connections_active: number;
  incidents_in_period: number;
  investigations_in_period: number;
  executions_in_period: number;
  verifications_in_period: number;
  notifications_in_period: number;
  audit_events_in_period: number;
}

export interface IncidentTimelineItem {
  timestamp: string;
  category: string;
  actor_type: string;
  actor_id: string;
  outcome: string;
  title: string;
  explanation: string;
  reference: string;
}

function buildParams(params: Record<string, string | undefined>): string {
  const qs = new URLSearchParams();
  Object.entries(params).forEach(([k, v]) => {
    if (v) qs.set(k, v);
  });
  const s = qs.toString();
  return s ? `?${s}` : '';
}

export function fetchAnalyticsOverview(params: {
  organization_id?: string;
  environment_id?: string;
  period?: string;
}): Promise<AnalyticsOverviewData> {
  return apiGet(`/v1/analytics/overview${buildParams(params)}`);
}

export function fetchInfrastructureReliability(params: {
  organization_id?: string;
  environment_id?: string;
  period?: string;
}): Promise<{ services: ServiceReliabilityItem[]; total_services: number }> {
  return apiGet(`/v1/analytics/reliability${buildParams(params)}`);
}

export function fetchIncidentIntelligence(params: {
  organization_id?: string;
  environment_id?: string;
  period?: string;
}): Promise<IncidentIntelligenceData> {
  return apiGet(`/v1/analytics/incidents${buildParams(params)}`);
}

export function fetchRecoveryEffectiveness(params: {
  organization_id?: string;
  environment_id?: string;
  period?: string;
}): Promise<RecoveryEffectivenessData> {
  return apiGet(`/v1/analytics/recovery${buildParams(params)}`);
}

export function fetchBusinessImpact(params: {
  organization_id?: string;
  environment_id?: string;
  period?: string;
}): Promise<BusinessImpactData> {
  return apiGet(`/v1/analytics/business-impact${buildParams(params)}`);
}

export function fetchPlatformAnalytics(period = '7d'): Promise<PlatformAnalyticsData> {
  return apiGet(`/v1/analytics/platform?period=${encodeURIComponent(period)}`);
}

export function upsertBusinessMapping(payload: {
  organization_id?: string;
  service_id: string;
  business_function_name: string;
  business_criticality: 'low' | 'medium' | 'high' | 'critical';
  impact_description?: string;
  is_demo_data?: boolean;
}): Promise<{ id: string }> {
  return apiPut('/v1/analytics/business-mappings', payload);
}

export function upsertCostModel(payload: {
  organization_id?: string;
  environment_id?: string;
  currency: string;
  cost_per_minute: number;
  assumptions?: string;
  is_demo_estimate?: boolean;
}): Promise<{ id: string }> {
  return apiPut('/v1/analytics/cost-model', payload);
}

export function fetchIncidentTimeline(incidentId: string): Promise<{
  incident_number: string;
  timeline: IncidentTimelineItem[];
}> {
  return apiGet(`/v1/analytics/incidents/${incidentId}/timeline`);
}

export function fetchIncidentReportPreview(incidentId: string): Promise<Record<string, unknown>> {
  return apiGet(`/v1/analytics/reports/incident/${incidentId}`);
}
