import { apiGet, apiPatch, apiPost } from './apiClient';
import type { SafetyDecisionItem } from './safetyService';

export interface RunbookStepItem {
  id: string;
  step_order: number;
  title: string;
  description: string | null;
  action_key: string;
  action_parameters: Record<string, unknown>;
  timeout_seconds: number;
  max_retries: number;
  approval_required: boolean;
}

export interface RunbookItem {
  id: string;
  runbook_key: string;
  name: string;
  description: string | null;
  category: string;
  version: number;
  risk_level: string;
  is_enabled: boolean;
  approval_required: boolean;
  supported_incident_categories: string[];
  supported_service_types: string[];
  required_capabilities: string[];
  required_evidence_types: string[];
  preconditions: Array<{ key: string; label: string; mandatory: boolean }>;
  expected_outcome: string | null;
  verification_requirements: Array<{ check: string; target: string; expected: string }>;
  rollback_available: boolean;
  rollback_metadata: {
    status?: string;
    conditions?: string[];
    objective?: string;
    limitations?: string[];
    data_preservation?: string;
  };
  estimated_duration_range: {
    min_seconds?: number | null;
    max_seconds?: number | null;
    source?: string;
    label?: string;
  };
  is_diagnostic_only: boolean;
  steps: RunbookStepItem[];
}

export interface RecoveryCandidateItem {
  runbook_id: string;
  runbook_key: string;
  runbook_name: string;
  runbook_version: number;
  is_diagnostic_only: boolean;
  risk_level: string;
  approval_required: boolean;
  rollback_available: boolean;
  match_score: number;
  score_breakdown: Record<string, number>;
  match_explanation: string;
  supporting_evidence: string[];
  required_capabilities: string[];
  missing_capabilities: string[];
  missing_evidence: string[];
  eligible: boolean;
  ineligible_reasons: string[];
  llm_recommended?: boolean;
}

export interface WhatIfGraphNode {
  id: string;
  service_key: string;
  name: string;
  service_type: string;
  criticality: string;
  health_status: string;
  impact_role: string;
  hop: number;
  visual_state: string;
  purple_outline?: boolean;
  predicted_effect?: string;
  verification_required?: boolean;
}

export interface WhatIfSimulationResult {
  non_mutating: boolean;
  simulation_type: string;
  origin_service: {
    id: string;
    name: string;
    service_type: string;
    health_status: string;
    criticality: string;
  } | null;
  current_infrastructure: {
    label: string;
    nodes: WhatIfGraphNode[];
    edges: Array<{ id: string; source: string; target: string; dependency_type: string }>;
  };
  predicted_scenario: {
    label: string;
    nodes: WhatIfGraphNode[];
    edges: Array<{ id: string; source: string; target: string; dependency_type: string }>;
  };
  upstream_dependencies: Array<{
    id: string;
    name: string;
    service_type: string;
    health_status: string;
    dependency_type: string;
    must_be_healthy_first: boolean;
  }>;
  unhealthy_upstream_dependencies?: string[];
  direct_dependents: string[];
  indirect_dependents: string[];
  potentially_affected_services: string[];
  temporary_disruption_risk: string;
  expected_recovery_objectives: string[];
  missing_capabilities: string[];
  missing_information: string[];
  verification_requirements: Array<{ check: string; target: string; expected: string }>;
  rollback_available: boolean;
}

export interface RecoveryPlanItem {
  id: string;
  organization_id: string | null;
  environment_id: string | null;
  service_id: string | null;
  incident_id: string;
  investigation_id: string | null;
  investigation_revision: number | null;
  runbook_id: string | null;
  runbook_version: number | null;
  plan_revision: number;
  status: string;
  strategy_summary: string;
  estimated_duration_seconds: number | null;
  risk_level: string;
  readiness_score: number | null;
  estimated_impact: string | null;
  rollback_available: boolean;
  rollback_status: string | null;
  duration_source: string | null;
  content_hash: string | null;
  is_active: boolean;
  plan_data: {
    planning_source?: string;
    selected_candidate?: RecoveryCandidateItem | null;
    candidates?: RecoveryCandidateItem[];
    strategy_comparison?: Array<{
      strategy_id: string;
      runbook_id: string | null;
      name: string;
      strategy_type: string;
      match_score: number | null;
      eligible: boolean;
      risk_level: string;
      required_capabilities: string[];
      missing_capabilities: string[];
      missing_evidence: string[];
      expected_impact: string;
      estimated_duration_label: string;
      rollback_available: boolean;
      approval_recommendation: string;
      ineligible_reasons: string[];
    }>;
    preconditions?: Array<{ key: string; label: string; status: string; mandatory: boolean }>;
    risk_assessment?: { risk_level: string; factors: string[]; advisory_note: string };
    what_if_simulation?: WhatIfSimulationResult;
    dry_run_preview?: {
      non_mutating: boolean;
      preview_disclaimer: string;
      proposed_objective: string;
      target_environment: { name: string; environment_type: string; connection_mode: string };
      target_service: { name: string; service_type: string };
      selected_runbook: { name: string; version: number | null; runbook_key: string | null };
      proposed_action_sequence: Array<{
        step_order: number;
        title: string;
        action_key: string;
        description: string | null;
        timeout_seconds: number;
        approval_required: boolean;
      }>;
      required_capabilities: Array<{
        capability: string;
        advertised: boolean;
        validated: boolean;
        status: string;
        reason: string;
      }>;
      preconditions: Array<{ key: string; label: string; status: string; mandatory: boolean }>;
      potential_side_effects: string;
      expected_verification_checks: Array<{ check: string; target: string; expected: string }>;
      rollback: { status: string; conditions?: string[]; objective?: string; limitations?: string[]; data_preservation?: string };
      unresolved_risks: string[];
    };
    duration_estimate?: { min_seconds?: number | null; max_seconds?: number | null; source?: string; label?: string };
    rollback_assessment?: { status: string; conditions?: string[]; objective?: string; limitations?: string[]; data_preservation?: string };
    historical_recovery?: { verified_count: number; failed_count: number; message: string };
    evidence_references?: string[];
  };
  created_at: string;
  updated_at: string;
}

export interface RecoveryQueueRow {
  incident_id: string;
  incident_number: string;
  title: string;
  category: string;
  severity: string;
  priority_score: number;
  priority_band: string;
  service_id: string | null;
  service_name: string | null;
  service_type: string | null;
  investigation_status: string;
  recovery_plan: RecoveryPlanItem | null;
  safety_decision?: SafetyDecisionItem | null;
}

export async function listRunbooks(includeDisabled = true): Promise<{ items: RunbookItem[]; total: number }> {
  return apiGet(`/v1/runbooks?include_disabled=${includeDisabled}`);
}

export async function updateRunbookStatus(runbookId: string, isEnabled: boolean): Promise<RunbookItem> {
  return apiPatch(`/v1/runbooks/${runbookId}/status`, { is_enabled: isEnabled });
}

export async function listRecoveryQueue(organizationId?: string | null): Promise<{ items: RecoveryQueueRow[]; total: number }> {
  const qs = organizationId ? `?organization_id=${encodeURIComponent(organizationId)}` : '';
  return apiGet(`/v1/recovery-plans${qs}`);
}

export async function getIncidentRecoveryCandidates(incidentId: string): Promise<{
  planning_source: string;
  candidates: RecoveryCandidateItem[];
  historical_recovery: { verified_count: number; failed_count: number; message: string };
}> {
  return apiGet(`/v1/incidents/${incidentId}/recovery-candidates`);
}

export async function getActiveRecoveryPlan(incidentId: string): Promise<{ recovery_plan: RecoveryPlanItem | null }> {
  return apiGet(`/v1/incidents/${incidentId}/recovery-plan`);
}

export async function getRecoveryPlanHistory(incidentId: string): Promise<{ items: RecoveryPlanItem[]; total: number }> {
  return apiGet(`/v1/incidents/${incidentId}/recovery-plans/history`);
}

export async function evaluateRecoveryPlan(
  incidentId: string,
  payload: { runbook_id?: string | null; force?: boolean },
): Promise<{ recovery_plan: RecoveryPlanItem; created_new_revision: boolean }> {
  return apiPost(`/v1/incidents/${incidentId}/recovery-plans/evaluate`, payload);
}

export async function runWhatIfSimulation(
  incidentId: string,
  payload: { runbook_id?: string | null },
): Promise<{
  non_mutating: boolean;
  what_if_simulation: WhatIfSimulationResult;
  dry_run_preview: RecoveryPlanItem['plan_data']['dry_run_preview'];
  risk_assessment: RecoveryPlanItem['plan_data']['risk_assessment'];
  duration_estimate: RecoveryPlanItem['plan_data']['duration_estimate'];
  rollback_assessment: RecoveryPlanItem['plan_data']['rollback_assessment'];
}> {
  return apiPost(`/v1/incidents/${incidentId}/what-if`, payload);
}
