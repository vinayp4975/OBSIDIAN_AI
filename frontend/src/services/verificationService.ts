import { apiGet, apiPost } from './apiClient';

export interface VerificationCheckItem {
  check_id: string;
  name: string;
  expected_condition: string;
  actual_observation: string;
  evidence_timestamp: string | null;
  evidence_source: string;
  mandatory: boolean;
  result: 'pass' | 'fail' | 'unknown' | 'not_applicable';
}

export interface VerificationResultItem {
  id: string;
  organization_id: string | null;
  environment_id: string | null;
  service_id: string | null;
  incident_id: string;
  execution_id: string | null;
  verification_status:
    | 'pending'
    | 'verified'
    | 'partially_recovered'
    | 'failed'
    | 'unstable'
    | 'inconclusive'
    | 'escalated';
  verification_score: number;
  recovery_attribution: string;
  stabilization_required_count: number;
  stabilization_observed_count: number;
  stabilization_started_at: string | null;
  last_observation_at: string | null;
  verification_deadline: string | null;
  is_active: boolean;
  summary: string | null;
  result_data: {
    boundary_timestamp?: string;
    checks?: VerificationCheckItem[];
    before_after?: {
      before?: { health_status?: string; response_time_ms?: number | null; timestamp?: string | null };
      after?: { health_status?: string; response_time_ms?: number | null; timestamp?: string | null };
    };
    timeline?: Array<{ timestamp: string; event: string; detail: string }>;
    quick_connect_scope_note?: string | null;
  };
  started_at: string;
  completed_at: string | null;
}

export async function listVerifications(
  organizationId?: string | null,
  incidentId?: string | null,
): Promise<{ items: VerificationResultItem[]; total: number }> {
  const params = new URLSearchParams();
  if (organizationId) params.set('organization_id', organizationId);
  if (incidentId) params.set('incident_id', incidentId);
  const qs = params.toString() ? `?${params.toString()}` : '';
  return apiGet(`/v1/verifications${qs}`);
}

export async function startIncidentVerification(
  incidentId: string,
  attribution = 'human_reported_intervention',
): Promise<{ verification: VerificationResultItem; created_new: boolean }> {
  return apiPost(`/v1/incidents/${incidentId}/verifications/start`, { attribution });
}

export async function reassessVerification(verificationId: string): Promise<VerificationResultItem> {
  return apiPost(`/v1/verifications/${verificationId}/reassess`, {});
}
