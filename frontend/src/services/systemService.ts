import { apiGet } from './apiClient';
import type { BackendHealthData, DashboardSummaryData, SystemStatusData } from '../types/system';

export function fetchBackendHealth(): Promise<BackendHealthData> {
  return apiGet<BackendHealthData>('/health');
}

export function fetchSystemStatus(): Promise<SystemStatusData> {
  return apiGet<SystemStatusData>('/v1/system/status');
}

export function fetchDashboardSummary(organizationId?: string): Promise<DashboardSummaryData> {
  const qs = organizationId ? `?organization_id=${encodeURIComponent(organizationId)}` : '';
  return apiGet<DashboardSummaryData>(`/v1/dashboard/summary${qs}`);
}
