import asyncio
import logging
import random

from app.providers.base import Provider, ProviderError
from app.schemas import ChatCompletionRequest, ChatCompletionResponse
from app.providers.registry import get_provider

from app.circuit_breaker import CircuitBreaker
from app.config import settings

logger = logging.getLogger(__name__)

_breakers: dict[str, CircuitBreaker] = {}


def get_breaker(provider_name: str) -> CircuitBreaker:
    """One breaker per provider, created the first time it's needed."""
    if provider_name not in _breakers:
        _breakers[provider_name] = CircuitBreaker(
            failure_threshold=settings.breaker_failure_threshold,
            reset_seconds=settings.breaker_reset_seconds,
        )
    return _breakers[provider_name]


async def complete_with_retries(
    provider: Provider,
    request: ChatCompletionRequest,
    max_attempts: int = 3,
    base_delay: float = 0.5,
) -> ChatCompletionResponse:
    """Call the provider, retrying retryable failures with exponential backoff and jitter."""
    for attempt in range(1, max_attempts + 1):
        try:
            return await provider.complete(request)
        except ProviderError as error:
            if not error.retryable or attempt == max_attempts:
                raise

            delay = random.uniform(0, base_delay * 2 ** (attempt - 1))
            logger.warning(
                "%s (attempt %d/%d), retrying in %.2fs", error, attempt, max_attempts, delay
            )
            await asyncio.sleep(delay)

async def complete_with_fallback(request: ChatCompletionRequest,fallback_models: list[str],
    max_attempts: int = 3,base_delay: float = 0.5,) -> ChatCompletionResponse:
    """Try the requested model, then each fallback, skipping providers whose circuit is open."""
    models = [request.model, *fallback_models]
    last_error = None

    for model in models:
        provider = get_provider(model)
        breaker = get_breaker(provider.name)

        if not breaker.allow_request():
            logger.warning("Circuit open for %s: skipping %s", provider.name, model)
            last_error = ProviderError(provider.name, "circuit open (recently failing)", retryable=True)
            continue

        attempt_request = request.model_copy(update={"model": model})
        try:
            response = await complete_with_retries(provider, attempt_request, max_attempts, base_delay)
        except ProviderError as error:
            breaker.record_failure()
            last_error = error
            logger.warning(
                "Model %s failed (%s); breaker for %s is %s",
                model, error, provider.name, breaker.state,
            )
            continue

        breaker.record_success()
        return response

    raise last_error