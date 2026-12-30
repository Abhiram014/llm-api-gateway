from fastapi.testclient import TestClient

from app import health
from app.main import app

client = TestClient(app)


async def ok():
    return None


async def broken():
    raise ConnectionError("down")


def use_checks(monkeypatch, postgres, redis, ollama):
    monkeypatch.setattr(health, "check_postgres", postgres)
    monkeypatch.setattr(health, "check_redis", redis)
    monkeypatch.setattr(health, "check_ollama", ollama)


def test_everything_up_is_ready(monkeypatch):
    use_checks(monkeypatch, ok, ok, ok)

    response = client.get("/ready")

    assert response.status_code == 200
    assert response.json()["status"] == "ready"


def test_redis_down_is_degraded_but_still_serving(monkeypatch):
    use_checks(monkeypatch, ok, broken, ok)

    response = client.get("/ready")

    assert response.status_code == 200
    assert response.json()["status"] == "degraded"
    assert response.json()["checks"]["redis"].startswith("down")


def test_postgres_down_is_not_ready(monkeypatch):
    use_checks(monkeypatch, broken, ok, ok)

    response = client.get("/ready")

    assert response.status_code == 503
    assert response.json()["status"] == "not_ready"
