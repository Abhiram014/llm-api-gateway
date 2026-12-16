import pytest
from fastapi.testclient import TestClient

from app.auth import generate_api_key, hash_api_key
from app.db import get_session
from app.main import app
from app.tables import ApiKey

CHAT_BODY = {"model": "mock", "messages": [{"role": "user", "content": "Hi"}]}

client = TestClient(app)


class FakeResult:
    def __init__(self, row):
        self.row = row

    def scalar_one_or_none(self):
        return self.row


class FakeSession:
    """Pretends to be the database: every lookup returns the same row (or None)."""

    def __init__(self, row):
        self.row = row

    async def execute(self, statement):
        return FakeResult(self.row)


def use_fake_database(row):
    async def fake_get_session():
        yield FakeSession(row)

    app.dependency_overrides[get_session] = fake_get_session


@pytest.fixture(autouse=True)
def clear_overrides():
    yield
    app.dependency_overrides.clear()

@pytest.fixture(autouse=True)
def no_rate_limits(monkeypatch):
    async def always_allow(key, capacity, per_minute, cost=1, force=False):
        return True, float(capacity)

    monkeypatch.setattr("app.rate_limit.take_from_bucket", always_allow)
    
def test_missing_key_returns_401():
    use_fake_database(None)

    response = client.post("/v1/chat/completions", json=CHAT_BODY)

    assert response.status_code == 401
    assert response.json()["detail"] == "Missing API key"


def test_unknown_key_returns_401():
    use_fake_database(None)

    response = client.post(
        "/v1/chat/completions",
        json=CHAT_BODY,
        headers={"Authorization": "Bearer gw_wrong"},
    )

    assert response.status_code == 401
    assert response.json()["detail"] == "Invalid or inactive API key"


def test_inactive_key_returns_401():
    use_fake_database(ApiKey(name="old", key_prefix="gw_old", key_hash="x" * 64, is_active=False))

    response = client.post(
        "/v1/chat/completions",
        json=CHAT_BODY,
        headers={"Authorization": "Bearer gw_old_key"},
    )

    assert response.status_code == 401


def test_valid_key_returns_200():
    use_fake_database(ApiKey(name="ok", key_prefix="gw_ok", key_hash="x" * 64, is_active=True))

    response = client.post(
        "/v1/chat/completions",
        json=CHAT_BODY,
        headers={"Authorization": "Bearer gw_good_key"},
    )

    assert response.status_code == 200


def test_hash_is_consistent_and_one_way():
    key = generate_api_key()

    assert key.startswith("gw_")
    assert hash_api_key(key) == hash_api_key(key)
    assert len(hash_api_key(key)) == 64
    assert key not in hash_api_key(key)
    assert generate_api_key() != generate_api_key()