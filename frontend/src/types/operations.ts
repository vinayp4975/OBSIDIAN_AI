export interface PaginatedData<T> {
  items: T[];
  total: number;
  limit: number;
  offset: number;
}

export interface OrganizationItem {
  id: string;
  org_key: string;
  name: string;
  description: string | null;
  contact_email: string | null;
  is_active: boolean;
  created_at: string;
  updated_at: string;
}

export interface MembershipItem {
  id: string;
  user_id: string;
  organization_id: string;
  email: string;
  display_name: string;
  role: 'PROJECT_ADMIN' | 'CLIENT_ADMIN';
  user_is_active: boolean;
  membership_is_active: boolean;
  created_at: string;
}

export interface TargetEnvironmentItem {
  id: string;
  organization_id: string;
  environment_key: string;
  name: string;
  description: string | null;
  environment_type: 'development' | 'testing' | 'demonstration' | 'production';
  base_url: string | null;
  connection_status: 'not_connected' | 'connected' | 'unreachable' | 'unconfigured';
  is_active: boolean;
  created_at: string;
  updated_at: string;
}

export interface ServiceItem {
  id: string;
  organization_id: string | null;
  environment_id: string | null;
  service_key: string;
  name: string;
  description: string | null;
  service_type: 'application' | 'api' | 'database' | 'worker' | 'cache' | 'gateway' | 'other';
  environment: string;
  criticality: 'low' | 'medium' | 'high' | 'critical';
  health_status: 'unknown' | 'healthy' | 'degraded' | 'unhealthy' | 'unreachable';
  monitoring_status?: string;
  consecutive_failures?: number;
  consecutive_successes?: number;
  last_checked_at: string | null;
  last_health_transition_at?: string | null;
  metadata: Record<string, unknown>;
  is_active: boolean;
  is_seed: boolean;
  created_at: string;
  updated_at: string;
}

export interface ServiceDependencyItem {
  id: string;
  service_id: string;
  depends_on_service_id: string;
  dependency_type: 'hard' | 'soft' | 'data' | 'async';
  criticality: 'low' | 'medium' | 'high' | 'critical';
  created_at: string;
}

export interface TopologyData {
  services: ServiceItem[];
  dependencies: ServiceDependencyItem[];
}

export interface IncidentEventItem {
  id: string;
  incident_id: string;
  event_type: string;
  title: string;
  description: string | null;
  actor_type: string;
  actor_id: string | null;
  event_data: Record<string, unknown>;
  created_at: string;
}

export interface EvidenceItem {
  id: string;
  incident_id: string;
  service_id: string | null;
  evidence_type: 'log' | 'metric' | 'health_check' | 'error' | 'operator_observation' | 'system_event';
  source: string;
  content: string;
  structured_data: Record<string, unknown>;
  observed_at: string;
  collected_at: string;
}

export interface AuditEventItem {
  id: string;
  actor_type: string;
  actor_id: string | null;
  action: string;
  entity_type: string;
  entity_id: string | null;
  organization_id: string | null;
  incident_id: string | null;
  outcome: string;
  event_data: Record<string, unknown>;
  request_id: string | null;
  created_at: string;
}
