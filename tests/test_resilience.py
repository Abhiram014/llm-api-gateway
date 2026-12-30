import asyncio

import pytest

from app import resilience
from app.config import settings
from app.providers.base import Provider, ProviderError
from app.providers.mock import MockProvider
from app.resilience import complete_with_retries
from app.schemas import ChatCompletionRequest

REQUEST = ChatCompletionRequest(model="mock", messages=[{"role": "user", "content": "Hi"}])


@pytest.fixture(autouse=True)
def fresh_breakers():
    resilience._breakers.clear()
    yield
    resilience._breakers.clear()


class FlakyProvider(Provider):
    """Fails the first `failures` calls, then answers like the Mock."""

    name = "flaky"

    def __init__(self, failures: int, retryable: bool = True):
        self.failures = failures
        self.retryable = retryable
        self.calls = 0

    async def complete(self, request):
        self.calls += 1
        if self.calls <= self.failures:
            raise ProviderError(self.name, "simulated failure", retryable=self.retryable)
        return await MockProvider().complete(request)


def test_retries_until_success():
    provider = FlakyProvider(failures=2)

    response = asyncio.run(complete_with_retries(provider, REQUEST, max_attempts=3, base_delay=0))

    assert provider.calls == 3
    assert response.choices[0].message.content == "Mock response to: Hi"


def test_gives_up_after_max_attempts():
    provider = FlakyProvider(failures=10)

    with pytest.raises(ProviderError):
        asyncio.run(complete_with_retries(provider, REQUEST, max_attempts=3, base_delay=0))

    assert provider.calls == 3


def test_does_not_retry_permanent_errors():
    provider = FlakyProvider(failures=10, retryable=False)

    with pytest.raises(ProviderError):
        asyncio.run(complete_with_retries(provider, REQUEST, max_attempts=3, base_delay=0))

    assert provider.calls == 1


def test_falls_back_when_primary_fails(monkeypatch):
    broken = FlakyProvider(failures=100)
    providers = {"primary": broken, "backup": MockProvider()}
    monkeypatch.setattr(resilience, "get_provider", lambda model: providers[model])

    request = ChatCompletionRequest(model="primary", messages=[{"role": "user", "content": "Hi"}])
    response = asyncio.run(
        resilience.complete_with_fallback(request, ["backup"], max_attempts=2, base_delay=0)
    )

    assert broken.calls == 2
    assert response.model == "backup"


def test_raises_when_every_model_fails(monkeypatch):
    providers = {"primary": FlakyProvider(failures=100), "backup": FlakyProvider(failures=100)}
    monkeypatch.setattr(resilience, "get_provider", lambda model: providers[model])

    request = ChatCompletionRequest(model="primary", messages=[{"role": "user", "content": "Hi"}])

    with pytest.raises(ProviderError):
        asyncio.run(
            resilience.complete_with_fallback(request, ["backup"], max_attempts=2, base_delay=0)
        )


def test_skips_provider_with_open_circuit(monkeypatch):
    primary = FlakyProvider(failures=0)
    primary.name = "primary-provider"
    providers = {"primary": primary, "backup": MockProvider()}
    monkeypatch.setattr(resilience, "get_provider", lambda model: providers[model])

    breaker = resilience.get_breaker("primary-provider")
    for _ in range(settings.breaker_failure_threshold):
        breaker.record_failure()

    request = ChatCompletionRequest(model="primary", messages=[{"role": "user", "content": "Hi"}])
    response = asyncio.run(
        resilience.complete_with_fallback(request, ["backup"], max_attempts=1, base_delay=0)
    )

    assert primary.calls == 0
    assert response.model == "backup"
