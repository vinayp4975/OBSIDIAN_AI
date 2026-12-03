import { apiGet, apiPost } from './apiClient';

export interface PrimaryHypothesis {
  title?: string;
  cause_type?: 'probable_root_cause' | 'contributing_factor' | 'unknown';
  explanation?: string;
  supporting_evidence?: string[];
  contradictory_evidence?: string[];
  limitations?: string[];
}

export interface AlternativeHypothesis {
  title: string;
  explanation: string;
  supporting_evidence: string[];
  contradictory_evidence: string[];
  missing_evidence: string[];
  diagnostic_checks: string[];
}

export interface RecoveryRecommendationItem {
  objective: string;
  affected_service: string;
  justification: string;
  supporting_evidence: string[];
  preconditions: string[];
  operational_risk: 'low' | 'medium' | 'high' | 'critical';
  additional_checks_required: string[];
  human_review_required: boolean;
}

export interface EvidenceRefItem {
  evidence_id: string;
  source_type: string;
  source: string;
  timestamp: string;
  summary: string;
  record_id?: string | null;
}

export interface InvestigationTimelineItem {
  event_type: string;
  title: string;
  details?: string | null;
  timestamp: string;
}

export interface InvestigationItem {
  id: string;
  incident_id: string;
  organization_id: string | null;
  revision: number;
  is_latest: boolean;
  investigation_status: string;
  context_hash: string | null;
  prompt_version: string | null;
  summary: string | null;
  probable_root_cause: string | null;
  confidence_indicator: number | null;
  evidence_support_score: number | null;
  evidence_support_label: string | null;
  confidence_explanation: {
    score?: number;
    label?: string;
    note?: string;
    factors?: Record<string, Record<string, unknown>>;
    caps_applied?: string[];
  };
  primary_hypothesis: PrimaryHypothesis;
  alternative_hypotheses: AlternativeHypothesis[];
  observed_symptoms: string[];
  evidence_references: EvidenceRefItem[];
  supporting_evidence: string[];
  missing_evidence: string[];
  contradictory_evidence: string[];
  recommended_diagnostic_checks: Array<{ title: string; target_service: string; rationale: string }>;
  recovery_recommendations: RecoveryRecommendationItem[];
  uncertainties: string[];
  similar_incidents: SimilarIncidentItem[];
  blast_radius_snapshot: BlastRadiusData | Record<string, never>;
  timeline_events: InvestigationTimelineItem[];
  usage_metadata: Record<string, unknown>;
  escalation_required: boolean;
  ai_provider: string | null;
  ai_model: string | null;
  error_category: string | null;
  error_message: string | null;
  started_at: string | null;
  created_at: string;
  completed_at: string | null;
}

export interface BlastRadiusNode {
  id: string;
  service_key: string;
  name: string;
  service_type: string;
  criticality: string;
  health_status: string;
  impact_role: 'origin' | 'direct_dependent' | 'indirect_dependent';
  observed_affected?: boolean;
  hop: number;
}

export interface BlastRadiusEdge {
  id: string;
  source: string;
  target: string;
  dependency_type: string;
  criticality: string;
}

export interface BlastRadiusData {
  origin_service_id: string | null;
  origin_service_name?: string;
  nodes: BlastRadiusNode[];
  edges: BlastRadiusEdge[];
  paths: string[];
  summary: {
    direct_dependents: number;
    indirect_dependents: number;
    observed_affected: number;
    potentially_affected: number;
    unknown_impact: number;
  };
}

export interface SimilarIncidentItem {
  incident_id: string;
  incident_number: string;
  title: string;
  category: string | null;
  severity: string;
  status: string;
  similarity_score: number;
  similarity_reasons: string[];
  previous_hypothesis: string | null;
  outcome: string;
  verified_recovery: boolean;
  detected_at: string;
  resolved_at: string | null;
}

export function triggerInvestigation(
  incidentId: string,
  force = false,
): Promise<{ investigation: InvestigationItem; created: boolean }> {
  return apiPost<{ investigation: InvestigationItem; created: boolean }>(
    `/v1/incidents/${incidentId}/investigations`,
    { force },
  );
}

export function listIncidentInvestigations(
  incidentId: string,
): Promise<{ items: InvestigationItem[]; total: number }> {
  return apiGet<{ items: InvestigationItem[]; total: number }>(
    `/v1/incidents/${incidentId}/investigations`,
  );
}

export function fetchIncidentBlastRadius(incidentId: string): Promise<BlastRadiusData> {
  return apiGet<BlastRadiusData>(`/v1/incidents/${incidentId}/blast-radius`);
}

export function fetchSimilarIncidents(
  incidentId: string,
): Promise<{ items: SimilarIncidentItem[]; total: number }> {
  return apiGet<{ items: SimilarIncidentItem[]; total: number }>(
    `/v1/incidents/${incidentId}/similar-incidents`,
  );
}
