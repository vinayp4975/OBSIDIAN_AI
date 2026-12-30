"""Development Access Mode & Production Auth Guard Regression Tests."""

import pytest
from fastapi.testclient import TestClient
from app.config.settings import Settings, get_settings
from app.main import create_app


def test_dev_access_active_only_in_development_with_flag(monkeypatch):
    monkeypatch.setenv("APP_ENV", "development")
    monkeypatch.setenv("DEV_ACCESS_ENABLED", "true")
    monkeypatch.setenv("FRONTEND_ORIGIN", "http://localhost:5173")
    get_settings.cache_clear()
    try:
        s = Settings()
        assert s.is_dev_access_active() is True

        app = create_app()
        with TestClient(app) as client:
            sys_res = client.get("/api/v1/system/status")
            assert sys_res.status_code == 200
            assert sys_res.json()["data"]["devAccessEnabled"] is True

            # Direct API access without cookie succeeds via localhost dev bypass
            me_res = client.get("/api/v1/auth/me")
            assert me_res.status_code == 200
            assert me_res.json()["data"]["user"]["role"] == "PROJECT_ADMIN"

            org_res = client.get("/api/v1/organizations")
            assert org_res.status_code == 200

            inc_res = client.get("/api/v1/incidents")
            assert inc_res.status_code == 200

            res_admin = client.post("/api/v1/auth/dev-session", json={"workspace": "admin"})
            assert res_admin.status_code == 200
            assert res_admin.json()["data"]["user"]["role"] == "PROJECT_ADMIN"

            res_client = client.post("/api/v1/auth/dev-session", json={"workspace": "client"})
            assert res_client.status_code == 200
            assert res_client.json()["data"]["user"]["role"] == "CLIENT_ADMIN"
    finally:
        get_settings.cache_clear()


def test_dev_access_disabled_when_flag_false(monkeypatch):
    monkeypatch.setenv("APP_ENV", "development")
    monkeypatch.setenv("DEV_ACCESS_ENABLED", "false")
    get_settings.cache_clear()
    try:
        s = Settings()
        assert s.is_dev_access_active() is False

        app = create_app()
        with TestClient(app) as client:
            sys_res = client.get("/api/v1/system/status")
            assert sys_res.status_code == 200
            assert sys_res.json()["data"]["devAccessEnabled"] is False

            assert client.get("/api/v1/auth/me").status_code == 401
            assert client.get("/api/v1/organizations").status_code == 401
            assert client.post("/api/v1/auth/dev-session", json={"workspace": "admin"}).status_code == 404
    finally:
        get_settings.cache_clear()


def test_production_rejects_dev_access_flag(monkeypatch):
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setenv("DEV_ACCESS_ENABLED", "true")
    get_settings.cache_clear()
    try:
        with pytest.raises(ValueError, match="DEV_ACCESS_ENABLED cannot be enabled"):
            Settings()
    finally:
        get_settings.cache_clear()


def test_production_enforces_auth(monkeypatch):
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setenv("DEV_ACCESS_ENABLED", "false")
    get_settings.cache_clear()
    try:
        s = Settings()
        assert s.is_dev_access_active() is False

        app = create_app()
        with TestClient(app) as client:
            assert client.get("/api/v1/auth/me").status_code == 401
            assert client.get("/api/v1/organizations").status_code == 401
            assert client.post("/api/v1/auth/dev-session", json={"workspace": "admin"}).status_code == 404
    finally:
        get_settings.cache_clear()
