import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError
from app.config.settings import Settings
from app.main import create_app


@pytest.fixture()
def client():
    app = create_app()
    with TestClient(app) as test_client:
        yield test_client


def test_health_endpoint(client: TestClient):
    response = client.get("/api/health")

    assert response.status_code == 200
    body = response.json()
    assert body["success"] is True
    assert body["data"]["service"] == "obsidian-backend"
    assert body["data"]["status"] == "healthy"
    assert body["data"]["version"] == "0.1.0"
    assert isinstance(body["data"]["timestamp"], str)


def test_ready_endpoint_unconfigured_or_unavailable(client: TestClient, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(
        "app.api.routes.health.check_database_health",
        lambda: {"status": "unconfigured", "message": "DATABASE_URL is not configured"},
    )

    response = client.get("/api/ready")

    assert response.status_code == 503
    body = response.json()
    assert body["success"] is False
    assert body["error"]["code"] == "SERVICE_UNAVAILABLE"
    assert body["error"]["details"]["checks"]["database"]["status"] == "unconfigured"


def test_ready_endpoint_healthy(client: TestClient, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(
        "app.api.routes.health.check_database_health",
        lambda: {"status": "healthy", "latencyMs": 2, "message": "PostgreSQL connection verified"},
    )

    response = client.get("/api/ready")

    assert response.status_code == 200
    body = response.json()
    assert body["success"] is True
    assert body["data"]["status"] == "ready"
    assert body["data"]["checks"]["database"]["status"] == "healthy"


def test_system_status_does_not_expose_secrets(client: TestClient, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(
        "app.api.routes.system.check_database_health",
        lambda: {"status": "unhealthy", "message": "Connection refused"},
    )

    response = client.get("/api/v1/system/status")

    assert response.status_code == 200
    body = response.json()
    assert body["success"] is True
    assert body["data"]["application"] == "OBSIDIAN AI"
    assert body["data"]["version"] == "0.1.0"
    assert body["data"]["backend"]["status"] == "healthy"
    assert body["data"]["database"]["status"] == "unhealthy"
    assert body["data"]["database"]["provider"] == "postgresql"

    serialized = response.text
    assert "GEMINI_API_KEY" not in serialized
    assert "OPENAI_API_KEY" not in serialized
    assert "DATABASE_URL" not in serialized


def test_not_found_returns_standard_error(client: TestClient):
    response = client.get("/api/v1/non-existent")

    assert response.status_code == 404
    assert response.json() == {
        "success": False,
        "error": {
            "code": "NOT_FOUND",
            "message": "Route not found: GET /api/v1/non-existent",
        },
    }


def test_method_not_allowed_returns_standard_error(client: TestClient):
    response = client.post("/api/health")

    assert response.status_code == 405
    body = response.json()
    assert body["success"] is False
    assert body["error"]["code"] == "HTTP_ERROR"


def test_invalid_json_returns_400():
    from pydantic import BaseModel

    app = create_app()

    class EchoPayload(BaseModel):
        ping: str

    @app.post("/api/_test/echo")
    def echo(payload: EchoPayload):
        return {"ping": payload.ping}

    with TestClient(app) as test_client:
        response = test_client.post(
            "/api/_test/echo",
            content="{bad-json",
            headers={"Content-Type": "application/json"},
        )

    assert response.status_code == 400
    body = response.json()
    assert body["success"] is False
    assert body["error"]["code"] == "INVALID_JSON"


def test_settings_validates_database_url():
    with pytest.raises(ValidationError, match="DATABASE_URL must be a valid PostgreSQL connection string"):
        Settings(
            _env_file=None,
            APP_ENV="test",
            PORT=5000,
            FRONTEND_ORIGIN="http://localhost:5173",
            DATABASE_URL="mysql://localhost:3306/invalid",
        )
