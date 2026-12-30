"""Regression tests for Ollama done_reason=length truncation handling, compact retry, and error categories."""

import asyncio
import json
from typing import Any
from unittest.mock import patch
import httpx
import pytest
from app.integrations.llm.base import LlmProviderError
from app.integrations.llm.prompts import build_user_prompt
from app.integrations.llm.provider import LlmClient, OllamaLlmProvider
from app.integrations.llm.schemas import LlmInvestigationOutput


def _valid_payload() -> dict[str, Any]:
    return {
        "summary": "NOVA Storefront timed out during HTTP health checks.",
        "primary_hypothesis": {
            "title": "Storefront endpoint unreachable",
            "cause_type": "probable_root_cause",
            "explanation": "Three consecutive HTTP checks timed out.",
            "supporting_evidence": ["E001"],
            "contradictory_evidence": [],
            "limitations": [],
        },
        "alternative_hypotheses": [],
        "observed_symptoms": ["HTTP timeout after 3000ms"],
        "missing_evidence": [],
        "recommended_diagnostic_checks": [
            {"title": "Check storefront port", "target_service": "nova-storefront", "rationale": "Verify listener"}
        ],
        "recovery_recommendations": [],
        "uncertainties": [],
    }


def _large_context() -> dict[str, Any]:
    return {
        "incident": {"incident_number": "INC-0027", "title": "Storefront timeout"},
        "evidence_catalog": [
            {
                "evidence_id": f"E{i:03d}",
                "source_type": "health_check",
                "source": "http_collector",
                "timestamp": "2026-12-05T00:00:00Z",
                "summary": "X" * 450,
                "record_id": f"rec-{i}",
                "metadata": {"extra": "Y" * 100},
            }
            for i in range(1, 20)
        ],
    }


def test_ollama_done_reason_length_raises_output_truncated_and_retries_once_compact(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("LLM_ENABLED", "true")
    monkeypatch.setenv("LLM_PROVIDER", "ollama")
    monkeypatch.setenv("LLM_MODEL", "qwen3:8b-q4_K_M")
    monkeypatch.setenv("LLM_BASE_URL", "http://127.0.0.1:11434")
    monkeypatch.setenv("LLM_NUM_CTX", "4096")
    monkeypatch.setenv("LLM_NUM_PREDICT", "768")
    monkeypatch.setenv("LLM_MAX_RETRIES", "2")
    from app.config.settings import get_settings

    get_settings.cache_clear()

    calls: list[dict[str, Any]] = []

    def _handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content.decode())
        calls.append(body)
        if len(calls) == 1:
            return httpx.Response(
                200,
                json={
                    "done": True,
                    "done_reason": "length",
                    "message": {"content": '{"summary": "incomplete'},
                },
            )
        return httpx.Response(
            200,
            json={
                "done": True,
                "done_reason": "stop",
                "prompt_eval_count": 900,
                "eval_count": 320,
                "message": {"content": json.dumps(_valid_payload())},
            },
        )

    orig_async_client = httpx.AsyncClient

    async def _run():
        with patch(
            "app.integrations.llm.provider.httpx.AsyncClient",
            side_effect=lambda *a, **kw: orig_async_client(transport=httpx.MockTransport(_handler)),
        ):
            return await LlmClient().analyze_context(_large_context())

    res = asyncio.run(_run())
    assert len(calls) == 2
    assert calls[0]["options"]["num_predict"] == 768
    assert calls[1]["options"]["num_predict"] >= 1280
    assert "COMPACT_OUTPUT_MODE" in calls[1]["messages"][1]["content"]
    assert isinstance(res.output, LlmInvestigationOutput)
    assert res.output_tokens == 320


def test_ollama_double_truncation_stops_after_one_retry(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("LLM_ENABLED", "true")
    monkeypatch.setenv("LLM_PROVIDER", "ollama")
    monkeypatch.setenv("LLM_MODEL", "qwen3:8b-q4_K_M")
    monkeypatch.setenv("LLM_BASE_URL", "http://127.0.0.1:11434")
    monkeypatch.setenv("LLM_MAX_RETRIES", "3")
    from app.config.settings import get_settings

    get_settings.cache_clear()

    calls = 0

    def _always_truncated(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        return httpx.Response(
            200,
            json={"done": True, "done_reason": "length", "message": {"content": '{"summary": "cut'}},
        )

    orig_async_client = httpx.AsyncClient

    async def _run():
        with patch(
            "app.integrations.llm.provider.httpx.AsyncClient",
            side_effect=lambda *a, **kw: orig_async_client(transport=httpx.MockTransport(_always_truncated)),
        ):
            await LlmClient().analyze_context(_large_context())

    with pytest.raises(LlmProviderError) as exc_info:
        asyncio.run(_run())
    assert exc_info.value.category == "output_truncated"
    assert calls == 2


def test_ollama_invalid_json_timeout_and_unavailable():
    provider = OllamaLlmProvider(model_name="qwen3:8b-q4_K_M", base_url="http://127.0.0.1:11434")

    def _timeout(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("timed out")

    def _connect_err(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("refused")

    orig_async_client = httpx.AsyncClient

    async def _run_err(handler):
        with patch(
            "app.integrations.llm.provider.httpx.AsyncClient",
            side_effect=lambda *a, **kw: orig_async_client(transport=httpx.MockTransport(handler)),
        ):
            await provider.generate_structured_investigation(
                system_prompt="sys", user_prompt="usr", timeout_seconds=5
            )

    with pytest.raises(LlmProviderError) as t_exc:
        asyncio.run(_run_err(_timeout))
    assert t_exc.value.category == "timeout"

    with pytest.raises(LlmProviderError) as c_exc:
        asyncio.run(_run_err(_connect_err))
    assert c_exc.value.category == "provider_unavailable"

    compact_prompt = build_user_prompt(_large_context(), compact=True)
    full_prompt = build_user_prompt(_large_context(), compact=False)
    assert len(compact_prompt) < len(full_prompt)
