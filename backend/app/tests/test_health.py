from fastapi.testclient import TestClient

from app.main import app


def test_health_endpoint_returns_ok(monkeypatch) -> None:
    monkeypatch.setattr("app.api.routes.health.check_database", lambda: True)
    client = TestClient(app)

    response = client.get("/api/v1/health")

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["service"] == "poorna-backend"
    assert body["database"] == "connected"
    assert body["ai_mode"] in {"live", "cache", "mock"}
