import { apiGet } from './apiClient';
import type { BackendHealthData, DashboardSummaryData, SystemStatusData } from '../types/system';

export function fetchBackendHealth(): Promise<BackendHealthData> {
  return apiGet<BackendHealthData>('/health');
}

export function fetchSystemStatus(): Promise<SystemStatusData> {
  return apiGet<SystemStatusData>('/v1/system/status');
}

export function fetchDashboardSummary(): Promise<DashboardSummaryData> {
  return apiGet<DashboardSummaryData>('/v1/dashboard/summary');
}
