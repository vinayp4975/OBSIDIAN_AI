import { apiGet, apiPost, apiPut } from './apiClient';

export interface SafetyDecisionItem {
  id: string;
  organization_id: string | null;
  environment_id: string | null;
  incident_id: string;
  recovery_plan_id: string;
  plan_revision: number;
  plan_content_hash: string | null;
  policy_revision: number;
  agent_mode: 'observe' | 'assisted' | 'autonomous';
  decision: 'blocked' | 'observe_only' | 'approval_required' | 'authorized_for_future_execution' | 'escalation_required';
  readiness_score: number;
  readiness_label: string;
  risk_level: string;
  approval_required: boolean;
  is_active: boolean;
  valid_until: string | null;
  decision_data: {
    readiness?: {
      score: number;
      label: string;
      breakdown: Record<string, number>;
      deductions: string[];
      disclaimer: string;
    };
    mandatory_checks?: Array<{ code: string; message: string }>;
    passed_checks?: Array<{ code: string; message: string }>;
    failed_checks?: Array<{ code: string; message: string }>;
    unknown_checks?: Array<{ code: string; message: string }>;
    blocking_reasons?: string[];
    escalation_reasons?: string[];
    explanation?: string;
    effective_policy?: EffectivePolicyResponse;
  };
  created_at: string;
  updated_at: string;
}

export interface GlobalPolicyResponse {
  id: string;
  policy_key: string;
  name: string;
  policy_revision: number;
  is_paused: boolean;
  pause_reason: string | null;
  paused_by: string | null;
  paused_at: string | null;
  configuration: {
    allowed_action_categories: string[];
    allowed_modes: string[];
    max_automation_risk: string;
    require_approval_for_medium_and_above: boolean;
    min_evidence_count: number;
    max_evidence_age_minutes: number;
    allow_production_autonomous: boolean;
    require_rollback_for_autonomous: boolean;
    approval_expiry_minutes: number;
    max_authorizations_per_incident: number;
    max_concurrent_recoveries_per_env: number;
    cooldown_seconds: number;
  };
}

export interface EffectivePolicyResponse {
  policy_revision: number;
  global_policy_id: string;
  global_policy_revision: number;
  organization_policy_revision: number | null;
  environment_policy_revision: number | null;
  agent_mode: 'observe' | 'assisted' | 'autonomous';
  allowed_modes: string[];
  is_paused: boolean;
  pause_scope: string | null;
  pause_reason: string | null;
  human_takeover_active: boolean;
  human_takeover_reason: string | null;
  configuration: GlobalPolicyResponse['configuration'];
}

export interface AgentControlStatusResponse {
  environments: Array<{
    id: string;
    organization_id: string;
    name: string;
    environment_type: string;
    agent_mode: 'observe' | 'assisted' | 'autonomous';
    human_takeover_active: boolean;
    human_takeover_reason: string | null;
    human_takeover_by: string | null;
    human_takeover_at: string | null;
  }>;
  selected_environment_id: string | null;
  effective_policy: EffectivePolicyResponse;
  recent_decisions: SafetyDecisionItem[];
}

export interface ApprovalItem {
  id: string;
  organization_id: string | null;
  environment_id: string | null;
  service_id: string | null;
  incident_id: string;
  recovery_plan_id: string;
  plan_revision: number;
  plan_content_hash: string | null;
  policy_revision: number | null;
  requested_action: string | null;
  risk_level: string | null;
  readiness_score: number | null;
  status: 'pending' | 'approved' | 'rejected' | 'expired' | 'cancelled' | 'superseded';
  requested_by: string;
  decided_by: string | null;
  decision_reason: string | null;
  requested_at: string;
  decided_at: string | null;
  expires_at: string | null;
  approval_snapshot: {
    incident_number?: string;
    incident_title?: string;
    service_name?: string;
    runbook_key?: string;
    runbook_version?: number;
    expected_outcome?: string;
    estimated_duration_label?: string;
    rollback_status?: string;
    what_if_disruption?: string;
    verification_requirements?: Array<{ check: string; target: string; expected: string }>;
    mandatory_checks?: Array<{ code: string; message: string }>;
  };
}

export async function getGlobalPolicy(): Promise<GlobalPolicyResponse> {
  return apiGet('/v1/policies/global');
}

export async function updateGlobalPolicy(payload: Partial<GlobalPolicyResponse['configuration']>): Promise<GlobalPolicyResponse> {
  return apiPut('/v1/policies/global', payload);
}

export async function getSafetyActivity(): Promise<{
  total_evaluations: number;
  blocked_count: number;
  approval_required_count: number;
  authorized_count: number;
  global_policy_revision: number;
  global_is_paused: boolean;
}> {
  return apiGet('/v1/safety/activity');
}

export async function getAgentControlStatus(
  organizationId?: string | null,
  environmentId?: string | null,
): Promise<AgentControlStatusResponse> {
  const params = new URLSearchParams();
  if (organizationId) params.set('organization_id', organizationId);
  if (environmentId) params.set('environment_id', environmentId);
  const qs = params.toString() ? `?${params.toString()}` : '';
  return apiGet(`/v1/agent-control/status${qs}`);
}

export async function changeAgentMode(environmentId: string, agentMode: 'observe' | 'assisted' | 'autonomous') {
  return apiPost<{ environment_id: string; agent_mode: string; effective_policy: EffectivePolicyResponse }>(
    '/v1/agent-control/mode',
    { environment_id: environmentId, agent_mode: agentMode },
  );
}

export async function pauseAutomation(payload: {
  scope: 'global' | 'organization' | 'environment';
  organization_id?: string | null;
  environment_id?: string | null;
  reason: string;
}) {
  return apiPost('/v1/agent-control/pause', payload);
}

export async function resumeAutomation(payload: {
  scope: 'global' | 'organization' | 'environment';
  organization_id?: string | null;
  environment_id?: string | null;
}) {
  return apiPost('/v1/agent-control/resume', payload);
}

export async function activateHumanTakeover(environmentId: string, reason: string) {
  return apiPost('/v1/agent-control/takeover', { environment_id: environmentId, reason });
}

export async function releaseHumanTakeover(environmentId: string) {
  return apiPost('/v1/agent-control/release', { environment_id: environmentId });
}

export async function evaluatePlanSafety(planId: string) {
  return apiPost<{ safety_decision: SafetyDecisionItem; created_new: boolean }>(
    `/v1/recovery-plans/${planId}/safety-evaluate`,
    {},
  );
}

export async function listApprovals(
  organizationId?: string | null,
  status = 'all',
): Promise<{ items: ApprovalItem[]; counts: Record<string, number>; total: number }> {
  const params = new URLSearchParams();
  if (organizationId) params.set('organization_id', organizationId);
  if (status) params.set('status', status);
  return apiGet(`/v1/approvals?${params.toString()}`);
}

export async function getApprovalDetail(approvalId: string): Promise<{
  approval: ApprovalItem;
  plan_data: Record<string, unknown>;
  safety_decision: SafetyDecisionItem | null;
}> {
  return apiGet(`/v1/approvals/${approvalId}`);
}

export async function decideApproval(
  approvalId: string,
  decision: 'approve' | 'reject',
  reason?: string,
): Promise<{ approval: ApprovalItem; safety_decision: SafetyDecisionItem }> {
  return apiPost(`/v1/approvals/${approvalId}/decide`, { decision, reason });
}
