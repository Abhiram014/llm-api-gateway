import asyncio

import pytest
from fastapi.testclient import TestClient
from redis.exceptions import RedisError

from app import cache
from app.cache import cache_key, get_cached, is_cacheable, save_to_cache
from app.config import settings
from app.costs import calculate_cost
from app.main import app
from app.providers.mock import MockProvider
from app.rate_limit import enforce_token_limit
from app.schemas import ChatCompletionRequest, Usage
from app.tables import ApiKey


def make_request(**overrides) -> ChatCompletionRequest:
    fields = {"model": "mock", "messages": [{"role": "user", "content": "Hi"}]}
    fields.update(overrides)
    return ChatCompletionRequest(**fields)


# ---------- Cache key ----------


def test_same_request_gives_same_key():
    assert cache_key(make_request()) == cache_key(make_request())


def test_any_difference_changes_the_key():
    base = cache_key(make_request())

    assert cache_key(make_request(model="llama3.2:1b")) != base
    assert cache_key(make_request(messages=[{"role": "user", "content": "Hi "}])) != base
    assert cache_key(make_request(temperature=0)) != base
    assert cache_key(make_request(max_tokens=50)) != base


def test_json_key_order_does_not_matter():
    first = ChatCompletionRequest.model_validate(
        {"model": "mock", "messages": [{"role": "user", "content": "Hi"}]}
    )
    second = ChatCompletionRequest.model_validate(
        {"messages": [{"content": "Hi", "role": "user"}], "model": "mock"}
    )
    assert cache_key(first) == cache_key(second)


def test_only_non_random_requests_are_cacheable():
    assert is_cacheable(make_request())
    assert is_cacheable(make_request(temperature=0))
    assert not is_cacheable(make_request(temperature=0.7))


# ---------- Fail open ----------


class BrokenRedis:
    async def get(self, *args, **kwargs):
        raise RedisError("Redis is down")

    async def set(self, *args, **kwargs):
        raise RedisError("Redis is down")


def test_cache_fails_open_when_redis_is_down(monkeypatch):
    monkeypatch.setattr(cache, "redis_client", BrokenRedis())
    request = make_request()
    response = asyncio.run(MockProvider().complete(request))

    assert asyncio.run(get_cached(request)) is None
    asyncio.run(save_to_cache(request, response))


# ---------- Cost ----------


def test_cost_uses_the_price_list(monkeypatch):
    monkeypatch.setattr(settings, "model_prices", {"paid-model": [1.0, 2.0]})
    usage = Usage(prompt_tokens=1_000_000, completion_tokens=500_000, total_tokens=1_500_000)

    assert calculate_cost("paid-model", usage) == pytest.approx(2.0)


def test_local_models_are_free():
    usage = Usage(prompt_tokens=100, completion_tokens=100, total_tokens=200)

    assert calculate_cost("llama3.2:1b", usage) == 0.0
    assert calculate_cost("mock", usage) == 0.0


def test_unknown_model_costs_zero():
    usage = Usage(prompt_tokens=100, completion_tokens=100, total_tokens=200)

    assert calculate_cost("model-with-no-price", usage) == 0.0


# ---------- Endpoint ----------


def test_cache_hit_skips_the_provider(monkeypatch):
    body = {"model": "mock", "messages": [{"role": "user", "content": "Hi"}]}
    saved = asyncio.run(MockProvider().complete(ChatCompletionRequest(**body)))

    async def fake_hit(request):
        return saved

    async def must_not_be_called(*args, **kwargs):
        raise AssertionError("the provider was called on a cache hit")

    monkeypatch.setattr("app.main.get_cached", fake_hit)
    monkeypatch.setattr("app.main.complete_with_fallback", must_not_be_called)
    app.dependency_overrides[enforce_token_limit] = lambda: ApiKey(
        id=1, name="test", key_prefix="gw_test", key_hash="x" * 64, is_active=True
    )

    try:
        response = TestClient(app).post("/v1/chat/completions", json=body)
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 200
    assert response.json()["id"] == saved.id
