import asyncio
import uuid

import pytest
from fastapi.testclient import TestClient
from redis.exceptions import RedisError

from app import rate_limit
from app.auth import require_api_key
from app.main import app
from app.rate_limit import take_from_bucket
from app.redis_client import redis_client
from app.tables import ApiKey

CHAT_BODY = {"model": "mock", "messages": [{"role": "user", "content": "Hi"}]}


# ---------- Helpers ----------


def run_with_redis(scenario):
    """Run an async scenario against the real Redis, or skip if Redis isn't running."""

    async def wrapper():
        try:
            try:
                await redis_client.ping()
            except RedisError:
                pytest.skip("Redis is not running (start it with: docker compose up -d)")
            return await scenario()
        finally:
            await redis_client.aclose()

    return asyncio.run(wrapper())


def unique_key() -> str:
    return f"test:ratelimit:{uuid.uuid4().hex}"


def fake_api_key() -> ApiKey:
    return ApiKey(id=1, name="test", key_prefix="gw_test", key_hash="x" * 64, is_active=True)


@pytest.fixture
def client():
    app.dependency_overrides[require_api_key] = fake_api_key
    yield TestClient(app)
    app.dependency_overrides.clear()


# ---------- The bucket itself (real Redis) ----------


def test_bucket_allows_capacity_then_refuses():
    async def scenario():
        key = unique_key()
        results = []
        for _ in range(4):
            allowed, _ = await take_from_bucket(key, capacity=3, per_minute=0.06)
            results.append(allowed)
        await redis_client.delete(key)
        return results

    assert run_with_redis(scenario) == [True, True, True, False]


def test_force_goes_into_debt_and_check_refuses():
    async def scenario():
        key = unique_key()
        took, left = await take_from_bucket(key, capacity=10, per_minute=0.06, cost=25, force=True)
        check_allowed, _ = await take_from_bucket(key, capacity=10, per_minute=0.06, cost=0)
        await redis_client.delete(key)
        return took, left, check_allowed

    took, left, check_allowed = run_with_redis(scenario)

    assert took is True
    assert left < 0
    assert check_allowed is False


def test_bucket_refills_over_time():
    async def scenario():
        key = unique_key()
        first, _ = await take_from_bucket(key, capacity=1, per_minute=60)
        second, _ = await take_from_bucket(key, capacity=1, per_minute=60)
        await asyncio.sleep(1.1)
        third, _ = await take_from_bucket(key, capacity=1, per_minute=60)
        await redis_client.delete(key)
        return first, second, third

    assert run_with_redis(scenario) == (True, False, True)


# ---------- Fail open (no Redis needed) ----------


def test_fails_open_when_redis_errors(monkeypatch):
    async def broken_script(**kwargs):
        raise RedisError("Redis is down")

    monkeypatch.setattr(rate_limit, "_bucket_script", broken_script)

    allowed, tokens_left = asyncio.run(take_from_bucket("any-key", capacity=5, per_minute=5))

    assert allowed is True
    assert tokens_left == 5.0


# ---------- The endpoint (fake bucket, no Redis needed) ----------


def test_request_limit_returns_429_with_retry_after(client, monkeypatch):
    async def empty_bucket(key, capacity, per_minute, cost=1, force=False):
        return False, 0.0

    monkeypatch.setattr(rate_limit, "take_from_bucket", empty_bucket)

    response = client.post("/v1/chat/completions", json=CHAT_BODY)

    assert response.status_code == 429
    assert "requests" in response.json()["detail"]
    assert int(response.headers["retry-after"]) >= 1


def test_token_limit_returns_429_when_in_debt(client, monkeypatch):
    async def tokens_in_debt(key, capacity, per_minute, cost=1, force=False):
        if key.startswith("ratelimit:tokens:"):
            return False, -500.0
        return True, float(capacity)

    monkeypatch.setattr(rate_limit, "take_from_bucket", tokens_in_debt)

    response = client.post("/v1/chat/completions", json=CHAT_BODY)

    assert response.status_code == 429
    assert "tokens" in response.json()["detail"]
    assert int(response.headers["retry-after"]) >= 1


def test_actual_token_usage_is_recorded(client, monkeypatch):
    calls = []

    async def recording_bucket(key, capacity, per_minute, cost=1, force=False):
        calls.append({"key": key, "cost": cost, "force": force})
        return True, float(capacity)

    monkeypatch.setattr(rate_limit, "take_from_bucket", recording_bucket)

    response = client.post("/v1/chat/completions", json=CHAT_BODY)

    assert response.status_code == 200
    recorded = [call for call in calls if call["force"]]
    assert len(recorded) == 1
    assert recorded[0]["key"] == "ratelimit:tokens:1"
    assert recorded[0]["cost"] == response.json()["usage"]["total_tokens"]
