import asyncio
import ipaddress
import json
import re
import time
from typing import Any, Optional
from urllib.parse import urlparse
import httpx
from pydantic import ValidationError
from app.config.settings import get_settings
from app.integrations.llm.base import BaseLlmProvider, LlmProviderError, LlmProviderResult
from app.integrations.llm.prompts import PROMPT_VERSION, SYSTEM_INVESTIGATION_PROMPT, build_user_prompt
from app.integrations.llm.schemas import LlmInvestigationOutput

_THINK_BLOCK_RE = re.compile(r"<think>.*?</think>", re.IGNORECASE | re.DOTALL)


def _is_loopback_url(url: str) -> bool:
    host = (urlparse(url).hostname or "").strip("[]").lower()
    if host in {"localhost", "127.0.0.1", "::1"}:
        return True
    try:
        ip_obj = ipaddress.ip_address(host)
        return ip_obj.is_loopback or ip_obj.is_private
    except ValueError:
        return False


def _raise_for_provider_status(resp: httpx.Response, provider_label: str) -> None:
    if resp.status_code in {401, 403}:
        raise LlmProviderError(f"{provider_label} authentication failed", category="auth_failed")
    if resp.status_code == 429:
        raise LlmProviderError(f"{provider_label} rate limit exceeded", category="rate_limited")
    if resp.status_code >= 400:
        raise LlmProviderError(f"{provider_label} API error ({resp.status_code})", category="provider_unavailable")


def _strip_json_fences(raw: str) -> str:
    text = _THINK_BLOCK_RE.sub("", raw).strip()
    if text.startswith("```"):
        lines = text.splitlines()
        if lines and lines[0].startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].strip() == "```":
            lines = lines[:-1]
        text = "\n".join(lines).strip()
    if not text.startswith("{") and "{" in text and "}" in text:
        text = text[text.find("{") : text.rfind("}") + 1].strip()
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
    def __init__(
        self,
        api_key: Optional[str],
        model_name: str,
        *,
        base_url: Optional[str] = None,
        provider_name: str = "openai",
    ) -> None:
        self._api_key = api_key
        self.model_name = model_name
        self.provider_name = provider_name
        base = (base_url or "https://api.openai.com/v1").rstrip("/")
        if base.endswith("/chat/completions"):
            self._url = base
        elif base.endswith("/v1"):
            self._url = f"{base}/chat/completions"
        else:
            self._url = f"{base}/v1/chat/completions"

    async def generate_structured_investigation(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        timeout_seconds: int,
    ) -> tuple[str, dict[str, Any]]:
        body = {
            "model": self.model_name,
            "temperature": 0.1,
            "response_format": {"type": "json_object"},
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
        }
        headers = {"Content-Type": "application/json"}
        if self._api_key:
            headers["Authorization"] = f"Bearer {self._api_key}"

        try:
            async with httpx.AsyncClient(
                timeout=float(timeout_seconds),
                trust_env=not _is_loopback_url(self._url),
            ) as client:
                resp = await client.post(self._url, headers=headers, json=body)
        except httpx.TimeoutException as exc:
            raise LlmProviderError(f"{self.provider_name} request timed out", category="timeout") from exc
        except httpx.RequestError as exc:
            raise LlmProviderError(
                f"{self.provider_name} network error: {type(exc).__name__}",
                category="provider_unavailable",
            ) from exc

        _raise_for_provider_status(resp, self.provider_name)

        data = resp.json()
        choices = data.get("choices") or []
        if not choices:
            raise LlmProviderError(f"{self.provider_name} returned no choices", category="provider_unavailable")
        text = (choices[0].get("message", {}).get("content") or "").strip()
        if not text:
            raise LlmProviderError(f"{self.provider_name} returned empty content", category="invalid_json")

        usage_raw = data.get("usage") or {}
        usage = {
            "input_tokens": usage_raw.get("prompt_tokens"),
            "output_tokens": usage_raw.get("completion_tokens"),
        }
        return text, usage


class OllamaLlmProvider:
    provider_name = "ollama"

    def __init__(
        self,
        model_name: str,
        *,
        base_url: Optional[str] = None,
        api_key: Optional[str] = None,
        num_ctx: Optional[int] = None,
        num_predict: Optional[int] = None,
        think: Optional[bool] = None,
    ) -> None:
        self.model_name = model_name
        self._api_key = api_key
        self._num_ctx = num_ctx
        self._num_predict = num_predict
        self._think = think
        base = (base_url or "http://127.0.0.1:11434").rstrip("/")
        self._base_url = base[:-3] if base.endswith("/v1") else (base[:-9] if base.endswith("/api/chat") else base)
        if base.endswith("/api/chat"):
            self._url = base
        elif base.endswith("/v1"):
            self._url = f"{base[:-3]}/api/chat"
        else:
            self._url = f"{base}/api/chat"

    async def generate_structured_investigation(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        timeout_seconds: int,
        num_predict_override: Optional[int] = None,
    ) -> tuple[str, dict[str, Any]]:
        options: dict[str, Any] = {"temperature": 0.1}
        if self._num_ctx is not None:
            options["num_ctx"] = self._num_ctx
        effective_num_predict = num_predict_override if num_predict_override is not None else self._num_predict
        if effective_num_predict is not None:
            options["num_predict"] = effective_num_predict

        body: dict[str, Any] = {
            "model": self.model_name,
            "stream": False,
            "format": LlmInvestigationOutput.model_json_schema(),
            "options": options,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
        }
        if self._think is not None:
            body["think"] = self._think
        headers = {"Content-Type": "application/json"}
        if self._api_key:
            headers["Authorization"] = f"Bearer {self._api_key}"

        try:
            async with httpx.AsyncClient(
                timeout=float(timeout_seconds),
                trust_env=not _is_loopback_url(self._url),
            ) as client:
                resp = await client.post(self._url, headers=headers, json=body)
        except httpx.TimeoutException as exc:
            raise LlmProviderError("Ollama request timed out", category="timeout") from exc
        except httpx.RequestError as exc:
            raise LlmProviderError(f"Ollama network error: {type(exc).__name__}", category="provider_unavailable") from exc

        _raise_for_provider_status(resp, "Ollama")

        data = resp.json()
        done_reason = (data.get("done_reason") or "").strip().lower()
        if done_reason == "length" or data.get("done") is False:
            raise LlmProviderError(
                f"Ollama output truncated before completing JSON (done_reason={done_reason or 'incomplete'})",
                category="output_truncated",
            )
        text = (data.get("message", {}).get("content") or "").strip()
        if not text:
            raise LlmProviderError("Ollama returned empty content", category="invalid_json")

        usage = {
            "input_tokens": data.get("prompt_eval_count"),
            "output_tokens": data.get("eval_count"),
        }
        return text, usage


def check_ollama_health(
    base_url: str,
    model_name: Optional[str] = None,
    *,
    api_key: Optional[str] = None,
    timeout_seconds: float = 2.0,
) -> dict[str, Any]:
    """Probe Ollama /api/tags to verify endpoint reachability and requested model availability."""
    clean_base = base_url.rstrip("/")
    if clean_base.endswith("/v1"):
        clean_base = clean_base[:-3]
    elif clean_base.endswith("/api/chat"):
        clean_base = clean_base[:-9]
    tags_url = f"{clean_base}/api/tags"
    headers = {"Accept": "application/json"}
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"

    started = time.perf_counter()
    try:
        with httpx.Client(timeout=timeout_seconds, trust_env=not _is_loopback_url(tags_url)) as client:
            resp = client.get(tags_url, headers=headers)
        latency_ms = max(1, int((time.perf_counter() - started) * 1000))
        if resp.status_code >= 400:
            return {
                "reachable": False,
                "model_available": False if model_name else None,
                "installed_models": [],
                "latency_ms": latency_ms,
                "error": f"Ollama returned HTTP {resp.status_code}",
            }
        payload = resp.json() if resp.content else {}
        raw_models = payload.get("models") or []
        installed = [str(m.get("name") or "") for m in raw_models if isinstance(m, dict) and m.get("name")]
        model_ok: Optional[bool] = None
        if model_name:
            normalized_req = model_name.strip()
            model_ok = any(
                m == normalized_req or (":" not in normalized_req and m == f"{normalized_req}:latest")
                for m in installed
            )
        return {
            "reachable": True,
            "model_available": model_ok,
            "installed_models": installed[:20],
            "latency_ms": latency_ms,
            "error": None if (model_ok is not False) else f"Model '{model_name}' not found on Ollama host",
        }
    except Exception as exc:
        return {
            "reachable": False,
            "model_available": False if model_name else None,
            "installed_models": [],
            "latency_ms": max(1, int((time.perf_counter() - started) * 1000)),
            "error": f"{type(exc).__name__}: {exc}",
        }


class LlmClient:
    def __init__(self, provider_override: Optional[BaseLlmProvider] = None) -> None:
        self._provider_override = provider_override
        self._semaphore: Optional[asyncio.Semaphore] = None

    def _get_provider(self) -> BaseLlmProvider:
        if self._provider_override is not None:
            return self._provider_override
        settings = get_settings()
        enabled, provider_name, model_name, api_key = settings.resolve_llm_config()
        is_local = provider_name in {"ollama", "openai_compatible", "qwen_local", "local_openai"}
        if not enabled or not provider_name or not model_name or (not api_key and not is_local):
            raise LlmProviderError(
                "No external LLM provider is enabled and configured. Set LLM_ENABLED=true, LLM_PROVIDER, LLM_MODEL, and LLM_API_KEY (or LLM_BASE_URL for local providers).",
                category="unconfigured" if (not api_key and not is_local) else "disabled",
            )
        base_url = settings.resolve_llm_base_url(provider_name)
        if provider_name == "gemini":
            assert api_key is not None
            return GeminiLlmProvider(api_key=api_key, model_name=model_name)
        if provider_name == "openai":
            return OpenAILlmProvider(api_key=api_key, model_name=model_name, base_url=base_url, provider_name="openai")
        if provider_name == "ollama":
            return OllamaLlmProvider(
                model_name=model_name,
                base_url=base_url,
                api_key=api_key,
                num_ctx=settings.llm_num_ctx,
                num_predict=settings.llm_num_predict,
                think=settings.llm_think,
            )
        if provider_name in {"openai_compatible", "qwen_local", "local_openai"}:
            return OpenAILlmProvider(
                api_key=api_key,
                model_name=model_name,
                base_url=base_url or "http://127.0.0.1:11434/v1",
                provider_name=provider_name,
            )
        raise LlmProviderError(f"Unsupported LLM provider '{provider_name}'", category="unconfigured")

    async def analyze_context(self, context_payload: dict[str, Any]) -> LlmProviderResult:
        settings = get_settings()
        provider = self._get_provider()
        if self._semaphore is None:
            self._semaphore = asyncio.Semaphore(settings.llm_max_concurrent_requests)

        correction_note: Optional[str] = None
        last_error: Optional[LlmProviderError] = None
        max_attempts = 1 + settings.llm_max_retries
        compact_mode = False
        truncation_retried = False
        num_predict_override: Optional[int] = None

        async with self._semaphore:
            for _attempt in range(max_attempts):
                started = time.perf_counter()
                user_prompt = build_user_prompt(context_payload, correction_note=correction_note, compact=compact_mode)
                try:
                    gen_kwargs: dict[str, Any] = {
                        "system_prompt": SYSTEM_INVESTIGATION_PROMPT,
                        "user_prompt": user_prompt,
                        "timeout_seconds": settings.llm_timeout_seconds,
                    }
                    if num_predict_override is not None and isinstance(provider, OllamaLlmProvider):
                        gen_kwargs["num_predict_override"] = num_predict_override
                    raw_text, usage = await provider.generate_structured_investigation(**gen_kwargs)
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
                    if exc.category == "output_truncated":
                        if truncation_retried:
                            raise
                        truncation_retried = True
                        compact_mode = True
                        base_predict = settings.llm_num_predict or 1024
                        num_predict_override = min(1536, max(base_predict + 256, 1280))

        assert last_error is not None
        raise last_error
