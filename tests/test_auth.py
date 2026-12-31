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
        self.closed = False

    async def execute(self, statement):
        return FakeResult(self.row)

    async def close(self):
        self.closed = True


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


def test_auth_releases_db_connection_before_the_request_continues():
    # Regression test: holding the auth connection for the whole request
    # exhausted the pool under a 30-request burst (Day 10 flood).
    key = generate_api_key()
    session = FakeSession(
        ApiKey(name="t", key_prefix="gw_t", key_hash=hash_api_key(key), is_active=True)
    )

    async def fake_get_session():
        yield session

    app.dependency_overrides[get_session] = fake_get_session

    client.post(
        "/v1/chat/completions",
        json=CHAT_BODY,
        headers={"Authorization": f"Bearer {key}"},
    )

    assert session.closed


class BrokenSession(FakeSession):
    """Pretends the database is down: every lookup fails like a refused connection."""

    async def execute(self, statement):
        raise ConnectionRefusedError("Postgres is not running")


def test_database_down_returns_503_and_still_releases_connection():
    session = BrokenSession(None)

    async def fake_get_session():
        yield session

    app.dependency_overrides[get_session] = fake_get_session

    response = client.post(
        "/v1/chat/completions",
        json=CHAT_BODY,
        headers={"Authorization": "Bearer gw_any_key"},
    )

    assert response.status_code == 503
    assert response.json()["detail"] == "Database unavailable, try again shortly"
    assert session.closed
