import { apiGet, apiPost } from './apiClient';

export interface ExecutionStepItem {
  id: string;
  execution_id: string;
  step_order: number;
  title: string | null;
  action_key: string;
  idempotency_key: string | null;
  external_operation_id: string | null;
  status: string;
  attempt_number: number;
  duration_ms: number | null;
  dispatched: boolean;
  uncertain_outcome: boolean;
  result_data: Record<string, unknown>;
  error_message: string | null;
  started_at: string | null;
  completed_at: string | null;
}

export interface ExecutionItem {
  id: string;
  organization_id: string | null;
  environment_id: string | null;
  service_id: string | null;
  incident_id: string;
  recovery_plan_id: string | null;
  plan_revision: number | null;
  agent_mode: string | null;
  trigger_source: string;
  parent_execution_id: string | null;
  is_rollback: boolean;
  rollback_eligible: boolean;
  is_active: boolean;
  status: string;
  idempotency_key: string;
  pre_action_state: Record<string, unknown>;
  verification_handoff: Record<string, unknown>;
  error_summary: string | null;
  started_at: string | null;
  completed_at: string | null;
  created_at: string;
  steps: ExecutionStepItem[];
}

export interface ExecutionBudgetStatus {
  active_executions: number;
  max_concurrent_recoveries_per_env: number;
  max_authorizations_per_incident: number;
  is_paused: boolean;
  human_takeover_active: boolean;
  circuit_breakers: Array<{
    connection_id: string;
    name: string;
    circuit_state: string;
    consecutive_failures: number;
    circuit_last_error: string | null;
  }>;
}

export async function listExecutions(
  organizationId?: string | null,
  incidentId?: string | null,
): Promise<{ items: ExecutionItem[]; total: number }> {
  const params = new URLSearchParams();
  if (organizationId) params.set('organization_id', organizationId);
  if (incidentId) params.set('incident_id', incidentId);
  const qs = params.toString() ? `?${params.toString()}` : '';
  return apiGet(`/v1/executions${qs}`);
}

export async function executeRecoveryPlan(
  planId: string,
  idempotencyKey?: string,
): Promise<{ execution: ExecutionItem; created_new: boolean }> {
  return apiPost(`/v1/recovery-plans/${planId}/execute`, { idempotency_key: idempotencyKey });
}

export async function rollbackExecution(
  executionId: string,
): Promise<{ rollback_execution: ExecutionItem }> {
  return apiPost(`/v1/executions/${executionId}/rollback`, {});
}

export async function getExecutionBudgetStatus(
  organizationId?: string | null,
): Promise<ExecutionBudgetStatus> {
  const qs = organizationId ? `?organization_id=${encodeURIComponent(organizationId)}` : '';
  return apiGet(`/v1/executions/budgets/status${qs}`);
}
