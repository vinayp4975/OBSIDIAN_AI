"""Provider-independent AI integration contract for future investigation and triage stages.

Safety-critical decisions and execution authorization remain strictly in deterministic backend policies.
"""

from typing import Protocol
from pydantic import BaseModel


class EvidenceInput(BaseModel):
    source: str
    timestamp: str
    content: str


class AiAnalysisRequest(BaseModel):
    incident_id: str
    summary: str
    evidence_items: list[EvidenceInput]


class AiAnalysisResult(BaseModel):
    classification: str
    probable_root_cause: str
    confidence: float
    recommended_strategies: list[str]


class AiProviderAdapter(Protocol):
    provider_name: str

    async def analyze_incident(self, request: AiAnalysisRequest) -> AiAnalysisResult: ...
