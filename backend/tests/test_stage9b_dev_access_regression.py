"""Stage 9B -> Stage 12 Verification: Direct development access permanently disabled."""

from app.config.settings import Settings, get_settings
from fastapi.testclient import TestClient
from app.main import create_app


def test_stage12_dev_access_permanently_disabled(monkeypatch):
    monkeypatch.setenv("APP_ENV", "development")
    monkeypatch.setenv("DEV_ACCESS_ENABLED", "true")
    monkeypatch.setenv("FRONTEND_ORIGIN", "http://localhost:5173")
    get_settings.cache_clear()
    try:
        s = Settings()
        assert s.is_dev_access_active() is False

        app = create_app()
        with TestClient(app) as client:
            res_admin = client.post("/api/v1/auth/dev-session", json={"workspace": "admin"})
            assert res_admin.status_code in (404, 405)

            res_client = client.post("/api/v1/auth/dev-session", json={"workspace": "client"})
            assert res_client.status_code in (404, 405)

            sys_res = client.get("/api/v1/system/status")
            assert sys_res.status_code == 200
            assert sys_res.json()["data"]["devAccessEnabled"] is False
    finally:
        get_settings.cache_clear()
