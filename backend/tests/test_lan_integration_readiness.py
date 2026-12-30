"""Unit tests for LAN integration: Ollama health/tuning, NovaStoreHttpConnector, and system status."""

import asyncio
import json
import httpx
import pytest
from fastapi.testclient import TestClient
from app.config.settings import get_settings
from app.integrations.llm.base import LlmProviderError
from app.integrations.llm.provider import OllamaLlmProvider, check_ollama_health
from app.integrations.target_system.nova_connector import (
    NovaStoreHttpConnector,
    TargetConnectorError,
    check_target_system_health,
)
from app.main import create_app


def test_ollama_provider_passes_configurable_options(monkeypatch):
    captured_payload: dict = {}

    class _FakeResp:
        status_code = 200
        content = b"{}"

        def json(self):
            return {
                "message": {
                    "content": json.dumps(
                        {
                            "summary": "Database connection pool exhausted on api-gateway.",
                            "primary_hypothesis": {
                                "title": "PostgreSQL connection pool saturation",
                                "cause_type": "probable_root_cause",
                                "explanation": "Connection wait time spiked above threshold across worker threads.",
                                "supporting_evidence": ["obs:1"],
                            },
                        }
                    )
                },
                "prompt_eval_count": 120,
                "eval_count": 45,
            }

    class _FakeClient:
        def __init__(self, *args, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return False

        async def post(self, url, headers=None, json=None):
            captured_payload["url"] = url
            captured_payload["json"] = json
            return _FakeResp()

    monkeypatch.setattr(httpx, "AsyncClient", _FakeClient)
    provider = OllamaLlmProvider(
        model_name="qwen3:8b-q4_K_M",
        base_url="http://172.16.12.50:11434",
        num_ctx=8192,
        num_predict=1024,
        think=False,
    )
    text, usage = asyncio.run(
        provider.generate_structured_investigation(
            system_prompt="sys",
            user_prompt="usr",
            timeout_seconds=45,
        )
    )
    assert "PostgreSQL connection pool saturation" in text
    assert usage == {"input_tokens": 120, "output_tokens": 45}
    assert captured_payload["url"] == "http://172.16.12.50:11434/api/chat"
    assert captured_payload["json"]["options"]["num_ctx"] == 8192
    assert captured_payload["json"]["options"]["num_predict"] == 1024
    assert captured_payload["json"]["think"] is False


def test_ollama_provider_rejects_done_reason_length(monkeypatch):
    class _TruncatedResp:
        status_code = 200
        content = b"{}"

        def json(self):
            return {
                "message": {"content": '{"summary": "truncated"'},
                "done": True,
                "done_reason": "length",
            }

    class _FakeClient:
        def __init__(self, *args, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return False

        async def post(self, url, headers=None, json=None):
            return _TruncatedResp()

    monkeypatch.setattr(httpx, "AsyncClient", _FakeClient)
    provider = OllamaLlmProvider(model_name="qwen3:8b-q4_K_M", base_url="http://192.168.172.124:11434")
    with pytest.raises(LlmProviderError, match="truncated") as exc_info:
        asyncio.run(
            provider.generate_structured_investigation(
                system_prompt="sys",
                user_prompt="usr",
                timeout_seconds=30,
            )
        )
    assert exc_info.value.category == "output_truncated"


def test_check_ollama_health_unreachable():
    res = check_ollama_health("http://127.0.0.1:59999", "qwen3:8b-q4_K_M", timeout_seconds=0.2)
    assert res["reachable"] is False
    assert res["model_available"] is False


def test_check_target_system_health_blocks_unlisted_host(monkeypatch):
    monkeypatch.setenv("MONITORING_ALLOWED_HOSTS", "localhost,127.0.0.1")
    get_settings.cache_clear()
    try:
        res = check_target_system_health("http://172.16.99.99:8001", timeout_seconds=0.2)
        assert res["reachable"] is False
        assert res["evidence_collection"] == "failed"
        assert "allowlist" in (res["error"] or "").lower()
    finally:
        get_settings.cache_clear()


def test_nova_connector_blocks_unapproved_host(monkeypatch):
    monkeypatch.setenv("MONITORING_ALLOWED_HOSTS", "localhost,127.0.0.1")
    get_settings.cache_clear()
    try:
        connector = NovaStoreHttpConnector("http://10.0.0.55:8001")
        with pytest.raises(TargetConnectorError, match="allowlist"):
            asyncio.run(connector.discover_services())
    finally:
        get_settings.cache_clear()


def test_system_status_reports_unconfigured_safely(monkeypatch):
    monkeypatch.setenv("APP_ENV", "test")
    monkeypatch.setenv("LLM_ENABLED", "false")
    monkeypatch.setenv("LLM_PROVIDER", "")
    monkeypatch.setenv("LLM_MODEL", "")
    monkeypatch.delenv("TARGET_SYSTEM_URL", raising=False)
    get_settings.cache_clear()
    try:
        with TestClient(create_app()) as client:
            resp = client.get("/api/v1/system/status")
            assert resp.status_code == 200
            data = resp.json()["data"]
            assert data["aiProvider"]["status"] == "unconfigured"
            assert data["targetEnvironment"]["configured"] is False
            assert data["targetEnvironment"]["evidenceCollection"] == "unconfigured"
    finally:
        get_settings.cache_clear()
