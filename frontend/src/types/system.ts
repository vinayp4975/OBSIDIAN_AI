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

export interface ServiceHealthDistribution {
  unknown: number;
  healthy: number;
  degraded: number;
  unhealthy: number;
  unreachable: number;
}

export interface IncidentSummaryItem {
  id: string;
  incident_number: string;
  title: string;
  severity: string;
  status: string;
  source: string;
  is_seed: boolean;
  detected_at: string;
}

export interface DashboardSummaryData {
  total_services: number;
  total_incidents: number;
  active_incidents: number;
  critical_active_incidents: number;
  verified_resolved_incidents: number;
  seed_services_count: number;
  seed_incidents_count: number;
  service_health_distribution: ServiceHealthDistribution;
  recent_incidents: IncidentSummaryItem[];
  mttr_seconds: number | null;
  automation_success_rate: number | null;
  ai_accuracy: number | null;
  metrics_status: string;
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
  timestamp: string;
}
