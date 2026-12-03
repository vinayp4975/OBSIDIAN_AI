import asyncio
import json
import time
from typing import Any, Optional
import httpx
from pydantic import ValidationError
from app.config.settings import get_settings
from app.integrations.llm.base import BaseLlmProvider, LlmProviderError, LlmProviderResult
from app.integrations.llm.prompts import PROMPT_VERSION, SYSTEM_INVESTIGATION_PROMPT, build_user_prompt
from app.integrations.llm.schemas import LlmInvestigationOutput


def _strip_json_fences(raw: str) -> str:
    text = raw.strip()
    if text.startswith("```"):
        lines = text.splitlines()
        if lines and lines[0].startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].strip() == "```":
            lines = lines[:-1]
        text = "\n".join(lines).strip()
    return text


class GeminiLlmProvider:
    provider_name = "gemini"

    def __init__(self, api_key: str, model_name: str) -> None:
        self._api_key = api_key
        self.model_name = model_name

    async def generate_structured_investigation(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        timeout_seconds: int,
    ) -> tuple[str, dict[str, Any]]:
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{self.model_name}:generateContent"
        body = {
            "systemInstruction": {"parts": [{"text": system_prompt}]},
            "contents": [{"role": "user", "parts": [{"text": user_prompt}]}],
            "generationConfig": {
                "temperature": 0.1,
                "responseMimeType": "application/json",
            },
        }
        try:
            async with httpx.AsyncClient(timeout=float(timeout_seconds)) as client:
                resp = await client.post(
                    url,
                    headers={"x-goog-api-key": self._api_key, "Content-Type": "application/json"},
                    json=body,
                )
        except httpx.TimeoutException as exc:
            raise LlmProviderError("Gemini request timed out", category="timeout") from exc
        except httpx.RequestError as exc:
            raise LlmProviderError(f"Gemini network error: {type(exc).__name__}", category="provider_unavailable") from exc

        if resp.status_code in {401, 403}:
            raise LlmProviderError("Gemini authentication failed", category="auth_failed")
        if resp.status_code == 429:
            raise LlmProviderError("Gemini rate limit exceeded", category="rate_limited")
        if resp.status_code >= 400:
            raise LlmProviderError(f"Gemini API error ({resp.status_code})", category="provider_unavailable")

        data = resp.json()
        candidates = data.get("candidates") or []
        if not candidates:
            raise LlmProviderError("Gemini returned no candidates", category="provider_unavailable")
        parts = candidates[0].get("content", {}).get("parts") or []
        text = "".join(p.get("text", "") for p in parts if isinstance(p, dict)).strip()
        if not text:
            raise LlmProviderError("Gemini returned empty content", category="invalid_json")

        usage_raw = data.get("usageMetadata") or {}
        usage = {
            "input_tokens": usage_raw.get("promptTokenCount"),
            "output_tokens": usage_raw.get("candidatesTokenCount"),
        }
        return text, usage


class OpenAILlmProvider:
    provider_name = "openai"

    def __init__(self, api_key: str, model_name: str) -> None:
        self._api_key = api_key
        self.model_name = model_name

    async def generate_structured_investigation(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        timeout_seconds: int,
    ) -> tuple[str, dict[str, Any]]:
        url = "https://api.openai.com/v1/chat/completions"
        body = {
            "model": self.model_name,
            "temperature": 0.1,
            "response_format": {"type": "json_object"},
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
        }
        try:
            async with httpx.AsyncClient(timeout=float(timeout_seconds)) as client:
                resp = await client.post(
                    url,
                    headers={"Authorization": f"Bearer {self._api_key}", "Content-Type": "application/json"},
                    json=body,
                )
        except httpx.TimeoutException as exc:
            raise LlmProviderError("OpenAI request timed out", category="timeout") from exc
        except httpx.RequestError as exc:
            raise LlmProviderError(f"OpenAI network error: {type(exc).__name__}", category="provider_unavailable") from exc

        if resp.status_code in {401, 403}:
            raise LlmProviderError("OpenAI authentication failed", category="auth_failed")
        if resp.status_code == 429:
            raise LlmProviderError("OpenAI rate limit exceeded", category="rate_limited")
        if resp.status_code >= 400:
            raise LlmProviderError(f"OpenAI API error ({resp.status_code})", category="provider_unavailable")

        data = resp.json()
        choices = data.get("choices") or []
        if not choices:
            raise LlmProviderError("OpenAI returned no choices", category="provider_unavailable")
        text = (choices[0].get("message", {}).get("content") or "").strip()
        if not text:
            raise LlmProviderError("OpenAI returned empty content", category="invalid_json")

        usage_raw = data.get("usage") or {}
        usage = {
            "input_tokens": usage_raw.get("prompt_tokens"),
            "output_tokens": usage_raw.get("completion_tokens"),
        }
        return text, usage


class LlmClient:
    def __init__(self, provider_override: Optional[BaseLlmProvider] = None) -> None:
        self._provider_override = provider_override
        self._semaphore: Optional[asyncio.Semaphore] = None

    def _get_provider(self) -> BaseLlmProvider:
        if self._provider_override is not None:
            return self._provider_override
        settings = get_settings()
        enabled, provider_name, model_name, api_key = settings.resolve_llm_config()
        if not enabled or not provider_name or not api_key or not model_name:
            raise LlmProviderError(
                "No external LLM provider is enabled and configured. Set LLM_ENABLED=true, LLM_PROVIDER, LLM_MODEL, and LLM_API_KEY.",
                category="unconfigured" if not api_key else "disabled",
            )
        if provider_name == "gemini":
            return GeminiLlmProvider(api_key=api_key, model_name=model_name)
        if provider_name == "openai":
            return OpenAILlmProvider(api_key=api_key, model_name=model_name)
        raise LlmProviderError(f"Unsupported LLM provider '{provider_name}'", category="unconfigured")

    async def analyze_context(self, context_payload: dict[str, Any]) -> LlmProviderResult:
        settings = get_settings()
        provider = self._get_provider()
        if self._semaphore is None:
            self._semaphore = asyncio.Semaphore(settings.llm_max_concurrent_requests)

        correction_note: Optional[str] = None
        last_error: Optional[LlmProviderError] = None
        max_attempts = 1 + settings.llm_max_retries

        async with self._semaphore:
            for _attempt in range(max_attempts):
                started = time.perf_counter()
                user_prompt = build_user_prompt(context_payload, correction_note=correction_note)
                try:
                    raw_text, usage = await provider.generate_structured_investigation(
                        system_prompt=SYSTEM_INVESTIGATION_PROMPT,
                        user_prompt=user_prompt,
                        timeout_seconds=settings.llm_timeout_seconds,
                    )
                    cleaned = _strip_json_fences(raw_text)
                    parsed_dict = json.loads(cleaned)
                    validated = LlmInvestigationOutput.model_validate(parsed_dict)
                    latency_ms = max(1, int((time.perf_counter() - started) * 1000))
                    return LlmProviderResult(
                        output=validated,
                        provider=provider.provider_name,
                        model=provider.model_name,
                        prompt_version=PROMPT_VERSION,
                        latency_ms=latency_ms,
                        input_tokens=usage.get("input_tokens"),
                        output_tokens=usage.get("output_tokens"),
                        raw_usage=usage,
                    )
                except json.JSONDecodeError as exc:
                    correction_note = f"Invalid JSON syntax: {exc}"
                    last_error = LlmProviderError(correction_note, category="invalid_json")
                except ValidationError as exc:
                    correction_note = f"Schema validation error: {exc.errors()[0].get('msg', 'invalid schema')}"
                    last_error = LlmProviderError(correction_note, category="schema_validation_failed")
                except LlmProviderError as exc:
                    last_error = exc
                    if exc.category in {"auth_failed", "unconfigured", "disabled"}:
                        raise

        assert last_error is not None
        raise last_error
