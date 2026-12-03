from dataclasses import dataclass, field
from typing import Any, Optional, Protocol
from app.integrations.llm.schemas import LlmInvestigationOutput


class LlmProviderError(Exception):
    def __init__(self, message: str, category: str = "provider_unavailable") -> None:
        super().__init__(message)
        self.category = category


@dataclass
class LlmProviderResult:
    output: LlmInvestigationOutput
    provider: str
    model: str
    prompt_version: str
    latency_ms: int
    input_tokens: Optional[int] = None
    output_tokens: Optional[int] = None
    raw_usage: dict[str, Any] = field(default_factory=dict)


class BaseLlmProvider(Protocol):
    provider_name: str
    model_name: str

    async def generate_structured_investigation(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        timeout_seconds: int,
    ) -> tuple[str, dict[str, Any]]:
        """Return (raw_json_text, usage_metadata)."""
        ...
