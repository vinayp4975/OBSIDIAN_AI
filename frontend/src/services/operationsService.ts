import { apiGet, apiPatch, apiPost } from './apiClient';
import type {
  AuditEventItem,
  EvidenceItem,
  IncidentEventItem,
  MembershipItem,
  OrganizationItem,
  PaginatedData,
  ServiceDependencyItem,
  ServiceItem,
  TargetEnvironmentItem,
  TopologyData,
} from '../types/operations';
import type { IncidentSummaryItem } from '../types/system';

export function listMyOrganizations() {
  return apiGet<{ items: OrganizationItem[] }>('/v1/organizations/me');
}

export function listOrganizations(params?: { q?: string; is_active?: boolean; limit?: number; offset?: number }) {
  const qs = new URLSearchParams();
  if (params?.q) qs.set('q', params.q);
  if (params?.is_active !== undefined) qs.set('is_active', String(params.is_active));
  if (params?.limit !== undefined) qs.set('limit', String(params.limit));
  if (params?.offset !== undefined) qs.set('offset', String(params.offset));
  const query = qs.toString() ? `?${qs.toString()}` : '';
  return apiGet<PaginatedData<OrganizationItem>>(`/v1/organizations${query}`);
}

export function createOrganization(payload: {
  org_key: string;
  name: string;
  description?: string;
  contact_email?: string;
  is_active?: boolean;
}) {
  return apiPost<OrganizationItem>('/v1/organizations', payload);
}

export function updateOrganization(
  organizationId: string,
  payload: { name?: string; description?: string; contact_email?: string; is_active?: boolean },
) {
  return apiPatch<OrganizationItem>(`/v1/organizations/${organizationId}`, payload);
}

export function listOrganizationMembers(organizationId: string) {
  return apiGet<{ items: MembershipItem[] }>(`/v1/organizations/${organizationId}/members`);
}

export function createClientAdminMember(
  organizationId: string,
  payload: { email: string; display_name: string; password: string; is_active?: boolean },
) {
  return apiPost<MembershipItem>(`/v1/organizations/${organizationId}/members`, payload);
}

export function updateMembershipStatus(organizationId: string, membershipId: string, isActive: boolean) {
  return apiPatch<{ id: string; is_active: boolean }>(
    `/v1/organizations/${organizationId}/members/${membershipId}`,
    { is_active: isActive },
  );
}

export function listOrganizationEnvironments(organizationId: string) {
  return apiGet<{ items: TargetEnvironmentItem[] }>(`/v1/organizations/${organizationId}/environments`);
}

export function createTargetEnvironment(
  organizationId: string,
  payload: {
    environment_key: string;
    name: string;
    description?: string;
    environment_type: 'development' | 'testing' | 'demonstration' | 'production';
    base_url?: string;
  },
) {
  return apiPost<TargetEnvironmentItem>(`/v1/organizations/${organizationId}/environments`, payload);
}

export function listServices(params?: {
  organization_id?: string;
  service_type?: string;
  health_status?: string;
  limit?: number;
  offset?: number;
}) {
  const qs = new URLSearchParams();
  if (params?.organization_id) qs.set('organization_id', params.organization_id);
  if (params?.service_type) qs.set('service_type', params.service_type);
  if (params?.health_status) qs.set('health_status', params.health_status);
  if (params?.limit !== undefined) qs.set('limit', String(params.limit));
  if (params?.offset !== undefined) qs.set('offset', String(params.offset));
  const query = qs.toString() ? `?${qs.toString()}` : '';
  return apiGet<PaginatedData<ServiceItem>>(`/v1/services${query}`);
}

export function createService(payload: {
  organization_id?: string;
  environment_id?: string;
  service_key: string;
  name: string;
  description?: string;
  service_type: ServiceItem['service_type'];
  environment?: string;
  criticality: ServiceItem['criticality'];
}) {
  return apiPost<ServiceItem>('/v1/services', payload);
}

export function updateService(
  serviceId: string,
  payload: {
    name?: string;
    description?: string;
    service_type?: ServiceItem['service_type'];
    criticality?: ServiceItem['criticality'];
    is_active?: boolean;
  },
) {
  return apiPatch<ServiceItem>(`/v1/services/${serviceId}`, payload);
}

export function createServiceDependency(
  serviceId: string,
  payload: {
    depends_on_service_id: string;
    dependency_type: ServiceDependencyItem['dependency_type'];
    criticality: ServiceDependencyItem['criticality'];
  },
) {
  return apiPost<ServiceDependencyItem>(`/v1/services/${serviceId}/dependencies`, payload);
}

export function fetchTopology(organizationId?: string) {
  const qs = organizationId ? `?organization_id=${encodeURIComponent(organizationId)}` : '';
  return apiGet<TopologyData>(`/v1/topology${qs}`);
}

export function listIncidents(params?: {
  organization_id?: string;
  severity?: string;
  status?: string;
  service_id?: string;
  limit?: number;
  offset?: number;
}) {
  const qs = new URLSearchParams();
  if (params?.organization_id) qs.set('organization_id', params.organization_id);
  if (params?.severity) qs.set('severity', params.severity);
  if (params?.status) qs.set('status', params.status);
  if (params?.service_id) qs.set('service_id', params.service_id);
  if (params?.limit !== undefined) qs.set('limit', String(params.limit));
  if (params?.offset !== undefined) qs.set('offset', String(params.offset));
  const query = qs.toString() ? `?${qs.toString()}` : '';
  return apiGet<PaginatedData<IncidentSummaryItem>>(`/v1/incidents${query}`);
}

export function createIncident(payload: {
  organization_id?: string;
  environment_id?: string;
  title: string;
  description?: string;
  severity: 'low' | 'medium' | 'high' | 'critical';
  category?: string;
  primary_service_id?: string;
}) {
  return apiPost<IncidentSummaryItem>('/v1/incidents', payload);
}

export function updateIncident(
  incidentId: string,
  payload: { title?: string; description?: string; category?: string; severity?: string; status?: string },
) {
  return apiPatch<IncidentSummaryItem>(`/v1/incidents/${incidentId}`, payload);
}

export function listIncidentEvents(incidentId: string) {
  return apiGet<PaginatedData<IncidentEventItem>>(`/v1/incidents/${incidentId}/events?limit=100`);
}

export function listIncidentEvidence(incidentId: string) {
  return apiGet<PaginatedData<EvidenceItem>>(`/v1/incidents/${incidentId}/evidence?limit=100`);
}

export function createIncidentEvidence(
  incidentId: string,
  payload: {
    service_id?: string;
    evidence_type: EvidenceItem['evidence_type'];
    source: string;
    content: string;
    observed_at: string;
  },
) {
  return apiPost<EvidenceItem>(`/v1/incidents/${incidentId}/evidence`, payload);
}

export function listAuditEvents(params?: {
  organization_id?: string;
  entity_type?: string;
  action?: string;
  limit?: number;
  offset?: number;
}) {
  const qs = new URLSearchParams();
  if (params?.organization_id) qs.set('organization_id', params.organization_id);
  if (params?.entity_type) qs.set('entity_type', params.entity_type);
  if (params?.action) qs.set('action', params.action);
  if (params?.limit !== undefined) qs.set('limit', String(params.limit));
  if (params?.offset !== undefined) qs.set('offset', String(params.offset));
  const query = qs.toString() ? `?${qs.toString()}` : '';
  return apiGet<PaginatedData<AuditEventItem>>(`/v1/audit/events${query}`);
}

export function changePassword(currentPassword: string, newPassword: string) {
  return apiPost<{ password_updated: boolean }>('/v1/auth/change-password', {
    current_password: currentPassword,
    new_password: newPassword,
  });
}
