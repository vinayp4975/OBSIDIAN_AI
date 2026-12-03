import { apiGet, apiPatch, apiPost, apiPut } from './apiClient';

export interface InfrastructureConnectionItem {
  id: string;
  organization_id: string;
  environment_id: string | null;
  name: string;
  connection_mode: 'quick_connect' | 'advanced_connect';
  website_url: string | null;
  integration_api_url: string | null;
  inbound_key_prefix: string | null;
  status: string;
  capabilities: Record<string, boolean>;
  discovered_inventory: {
    services?: Array<{ service_key: string; name: string; service_type: string; criticality?: string }>;
    dependencies?: Array<{ service_key: string; depends_on_service_key: string; dependency_type?: string }>;
  };
  last_verified_at: string | null;
  last_observation_at: string | null;
  last_error: string | null;
  is_active: boolean;
  created_at: string;
  updated_at: string;
}

export interface NotificationItem {
  id: string;
  organization_id: string | null;
  incident_id: string | null;
  environment_id: string | null;
  category: string;
  severity: 'low' | 'medium' | 'high' | 'critical';
  title: string;
  message: string;
  is_read: boolean;
  read_at: string | null;
  delivery_status: string;
  created_at: string;
}

export interface NotificationPreferenceData {
  in_app_enabled: boolean;
  email_enabled: boolean;
  email_address: string | null;
  min_severity: 'low' | 'medium' | 'high' | 'critical';
  investigation_notifications: boolean;
  integration_notifications: boolean;
  recovery_notifications: boolean;
}

export function listConnections(
  organizationId?: string,
): Promise<{ items: InfrastructureConnectionItem[]; total: number }> {
  const q = organizationId ? `?organization_id=${encodeURIComponent(organizationId)}` : '';
  return apiGet<{ items: InfrastructureConnectionItem[]; total: number }>(`/v1/connections${q}`);
}

export function quickConnect(payload: {
  organization_id?: string;
  application_name: string;
  website_url: string;
  environment_name: string;
  environment_type: 'development' | 'testing' | 'demonstration' | 'production';
}): Promise<{ connection: InfrastructureConnectionItem; initial_observation: { health: string; latency_ms: number | null } }> {
  return apiPost('/v1/connections/quick', payload);
}

export function testAdvancedConnection(payload: {
  organization_id?: string;
  application_name: string;
  website_url?: string;
  integration_api_url: string;
  connection_credential: string;
  recovery_credential?: string;
  simulator_credential?: string;
  environment_name: string;
  environment_type: 'development' | 'testing' | 'demonstration' | 'production';
}): Promise<{
  verified: boolean;
  contract_version: string;
  capabilities: Record<string, boolean>;
  discovered_services: Array<{ service_key: string; name: string; service_type: string; criticality?: string }>;
  discovered_dependencies: Array<{ service_key: string; depends_on_service_key: string; dependency_type?: string }>;
}> {
  return apiPost('/v1/connections/advanced/test', payload);
}

export function confirmAdvancedConnection(payload: {
  organization_id?: string;
  application_name: string;
  website_url?: string;
  integration_api_url: string;
  connection_credential: string;
  recovery_credential?: string;
  simulator_credential?: string;
  environment_name: string;
  environment_type: 'development' | 'testing' | 'demonstration' | 'production';
}): Promise<{
  connection: InfrastructureConnectionItem;
  inbound_ingestion_key: string;
  services_synced: number;
}> {
  return apiPost('/v1/connections/advanced/confirm', payload);
}

export function updateConnectionState(
  connectionId: string,
  action: 'pause' | 'resume' | 'disconnect',
): Promise<InfrastructureConnectionItem> {
  return apiPatch<InfrastructureConnectionItem>(`/v1/connections/${connectionId}`, { action });
}

export function listNotifications(
  organizationId?: string,
  unreadOnly = false,
): Promise<{ items: NotificationItem[]; total: number; unread_count: number }> {
  const params = new URLSearchParams();
  if (organizationId) params.set('organization_id', organizationId);
  if (unreadOnly) params.set('unread_only', 'true');
  const q = params.toString() ? `?${params.toString()}` : '';
  return apiGet(`/v1/notifications${q}`);
}

export function markNotificationRead(notificationId: string): Promise<NotificationItem> {
  return apiPost<NotificationItem>(`/v1/notifications/${notificationId}/read`);
}

export function markAllNotificationsRead(organizationId?: string): Promise<{ marked_read: number }> {
  const q = organizationId ? `?organization_id=${encodeURIComponent(organizationId)}` : '';
  return apiPost<{ marked_read: number }>(`/v1/notifications/read-all${q}`);
}

export function fetchNotificationPreferences(organizationId?: string): Promise<{
  preferences: NotificationPreferenceData;
  email_provider: { status: string; configured: boolean; smtp_host: string | null };
}> {
  const q = organizationId ? `?organization_id=${encodeURIComponent(organizationId)}` : '';
  return apiGet(`/v1/notifications/preferences${q}`);
}

export function updateNotificationPreferences(
  payload: NotificationPreferenceData & { organization_id?: string },
): Promise<NotificationPreferenceData> {
  return apiPut<NotificationPreferenceData>('/v1/notifications/preferences', payload);
}
