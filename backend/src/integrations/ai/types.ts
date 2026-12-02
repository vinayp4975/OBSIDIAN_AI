/**
 * Provider-independent AI integration contract for future investigation and triage stages.
 * Safety-critical decisions and execution authorization remain strictly in deterministic backend policies.
 */
export interface AiAnalysisRequest {
  incidentId: string;
  summary: string;
  evidenceItems: Array<{
    source: string;
    timestamp: string;
    content: string;
  }>;
}

export interface AiAnalysisResult {
  classification: string;
  probableRootCause: string;
  confidence: number;
  recommendedStrategies: string[];
}

export interface AiProviderAdapter {
  readonly providerName: string;
  analyzeIncident(request: AiAnalysisRequest): Promise<AiAnalysisResult>;
}
