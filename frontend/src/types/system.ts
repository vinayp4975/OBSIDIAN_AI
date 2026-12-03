export type DependencyStatus =
  | 'healthy'
  | 'unhealthy'
  | 'unconfigured'
  | 'not_connected'
  | 'not_checked';

export interface ApiSuccessEnvelope<T> {
  success: true;
  data: T;
}

export interface ApiErrorEnvelope {
  success: false;
  error: {
    code: string;
    message: string;
    details?: unknown;
  };
}

export interface BackendHealthData {
  service: string;
  status: 'healthy';
  version: string;
  timestamp: string;
}

export interface SystemStatusData {
  application: string;
  version: string;
  environment: string;
  backend: {
    status: 'healthy';
    service: string;
    uptimeSeconds: number;
  };
  database: {
    status: 'healthy' | 'unhealthy' | 'unconfigured';
    provider: 'postgresql';
    latencyMs?: number;
    message: string;
  };
  aiProvider: {
    status: 'configured' | 'unconfigured';
    provider: string | null;
    model: string | null;
  };
  targetEnvironment: {
    status: 'not_connected' | 'unconfigured';
    configured: boolean;
  };
  devAccessEnabled?: boolean;
  timestamp: string;
}

export interface ServiceHealthDistribution {
  unknown: number;
  healthy: number;
  degraded: number;
  unhealthy: number;
  unreachable: number;
}

export interface SeverityBreakdown {
  critical: number;
  high: number;
  medium: number;
  low: number;
}

export interface IncidentTrendPoint {
  date: string;
  label: string;
  critical: number;
  high: number;
  medium: number;
  low: number;
  total: number;
}

export interface RecoveryStats {
  executed: number;
  successful: number;
  escalated: number;
}

export interface IncidentSummaryItem {
  id: string;
  organization_id: string | null;
  environment_id: string | null;
  incident_number: string;
  title: string;
  description: string | null;
  source: string;
  category: string | null;
  severity: 'low' | 'medium' | 'high' | 'critical';
  priority_score: number | null;
  status: string;
  primary_service_id: string | null;
  correlation_group_id?: string | null;
  detection_source?: string | null;
  detection_rule?: string | null;
  occurrence_count?: number;
  first_observed_at?: string | null;
  last_observed_at?: string | null;
  severity_explanation?: string | null;
  priority_breakdown?: Record<string, unknown>;
  is_seed: boolean;
  detected_at: string;
  resolved_at: string | null;
  escalated_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface DashboardSummaryData {
  active_clients: number;
  total_services: number;
  total_incidents: number;
  active_incidents: number;
  critical_active_incidents: number;
  verified_resolved_incidents: number;
  seed_services_count: number;
  seed_incidents_count: number;
  service_health_distribution: ServiceHealthDistribution;
  severity_breakdown: SeverityBreakdown;
  incident_trend_7d: IncidentTrendPoint[];
  recovery_stats: RecoveryStats;
  recent_incidents: IncidentSummaryItem[];
  mttr_seconds: number | null;
  automation_success_rate: number | null;
  ai_accuracy: number | null;
  metrics_status: string;
}
