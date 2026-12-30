"""Unit tests for modular local/Ollama LLM configuration, parsing, and error handling."""

import json
import httpx
import pytest
from app.config.settings import Settings, get_settings
from app.integrations.llm.base import LlmProviderError
from app.integrations.llm.provider import (
    LlmClient,
    OllamaLlmProvider,
    OpenAILlmProvider,
    _strip_json_fences,
)


def _sample_valid_json() -> str:
    return json.dumps(
        {
            "summary": "Database connectivity failure on Orders DB.",
            "primary_hypothesis": {
                "title": "Orders DB unreachable",
                "cause_type": "probable_root_cause",
                "explanation": "Health checks and logs confirm database unavailability.",
                "supporting_evidence": ["E001"],
                "contradictory_evidence": [],
                "limitations": [],
            },
            "alternative_hypotheses": [],
            "observed_symptoms": ["HTTP 503 from API"],
            "missing_evidence": [],
            "recommended_diagnostic_checks": [],
            "recovery_recommendations": [],
            "uncertainties": [],
        }
    )


def test_settings_allows_local_ollama_without_api_key(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LLM_ENABLED", "true")
    monkeypatch.setenv("LLM_PROVIDER", "ollama")
    monkeypatch.setenv("LLM_MODEL", "qwen3:8b")
    monkeypatch.setenv("LLM_BASE_URL", "http://127.0.0.1:11434/")
    monkeypatch.delenv("LLM_API_KEY", raising=False)

    s = Settings(_env_file=None)
    enabled, provider, model, api_key = s.resolve_llm_config()
    assert enabled is True
    assert provider == "ollama"
    assert model == "qwen3:8b"
    assert api_key is None
    assert s.resolve_llm_base_url(provider) == "http://127.0.0.1:11434"
    assert s.get_ai_configuration_status() == {
        "status": "configured",
        "provider": "ollama",
        "model": "qwen3:8b",
    }


def test_strip_json_fences_handles_think_blocks_and_markdown() -> None:
    raw = f"<think>\nLet me analyze the logs...\n</think>\n```json\n{_sample_valid_json()}\n```"
    cleaned = _strip_json_fences(raw)
    parsed = json.loads(cleaned)
    assert parsed["primary_hypothesis"]["cause_type"] == "probable_root_cause"


def test_llm_client_selects_ollama_and_openai_compatible_without_key(monkeypatch: pytest.MonkeyPatch) -> None:
    get_settings.cache_clear()
    try:
        monkeypatch.setenv("LLM_ENABLED", "true")
        monkeypatch.setenv("LLM_PROVIDER", "ollama")
        monkeypatch.setenv("LLM_MODEL", "qwen3:8b")
        monkeypatch.setenv("LLM_BASE_URL", "http://localhost:11434")
        monkeypatch.delenv("LLM_API_KEY", raising=False)
        get_settings.cache_clear()

        provider = LlmClient()._get_provider()
        assert isinstance(provider, OllamaLlmProvider)
        assert provider.model_name == "qwen3:8b"
        assert provider._url == "http://localhost:11434/api/chat"

        monkeypatch.setenv("LLM_PROVIDER", "openai_compatible")
        monkeypatch.setenv("LLM_BASE_URL", "http://127.0.0.1:11434/v1")
        get_settings.cache_clear()

        compat_provider = LlmClient()._get_provider()
        assert isinstance(compat_provider, OpenAILlmProvider)
        assert compat_provider.provider_name == "openai_compatible"
        assert compat_provider._url == "http://127.0.0.1:11434/v1/chat/completions"
    finally:
        get_settings.cache_clear()


@pytest.mark.anyio
async def test_ollama_provider_parses_response_and_maps_errors(monkeypatch: pytest.MonkeyPatch) -> None:
    captured: dict[str, object] = {}

    class _FakeAsyncClient:
        def __init__(self, *, timeout: float, trust_env: bool) -> None:
            captured["timeout"] = timeout
            captured["trust_env"] = trust_env

        async def __aenter__(self):
            return self

        async def __aexit__(self, *_args):
            return False

        async def post(self, url: str, *, headers: dict[str, str], json: dict[str, object]):
            captured["url"] = url
            captured["headers"] = headers
            captured["body"] = json
            return httpx.Response(
                200,
                json={
                    "message": {"content": _sample_valid_json()},
                    "prompt_eval_count": 210,
                    "eval_count": 95,
                },
            )

    monkeypatch.setattr(httpx, "AsyncClient", _FakeAsyncClient)
    provider = OllamaLlmProvider(model_name="qwen3:8b", base_url="http://127.0.0.1:11434")
    text, usage = await provider.generate_structured_investigation(
        system_prompt="sys",
        user_prompt="usr",
        timeout_seconds=45,
    )
    assert json.loads(text)["summary"] == "Database connectivity failure on Orders DB."
    assert usage == {"input_tokens": 210, "output_tokens": 95}
    assert captured["trust_env"] is False
    assert "Authorization" not in captured["headers"]  # type: ignore[operator]
    assert isinstance(captured["body"]["format"], dict)  # type: ignore[index]

    class _TimeoutAsyncClient(_FakeAsyncClient):
        async def post(self, url: str, *, headers: dict[str, str], json: dict[str, object]):
            raise httpx.ReadTimeout("timed out")

    monkeypatch.setattr(httpx, "AsyncClient", _TimeoutAsyncClient)
    with pytest.raises(LlmProviderError) as exc_info:
        await provider.generate_structured_investigation(
            system_prompt="sys",
            user_prompt="usr",
            timeout_seconds=10,
        )
    assert exc_info.value.category == "timeout"
