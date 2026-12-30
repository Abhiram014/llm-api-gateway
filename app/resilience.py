import asyncio
import logging
import random
from collections.abc import AsyncIterator

from app.circuit_breaker import CircuitBreaker
from app.config import settings
from app.metrics import BREAKER_OPEN
from app.providers.base import Provider, ProviderError
from app.providers.registry import get_provider
from app.schemas import ChatCompletionChunk, ChatCompletionRequest, ChatCompletionResponse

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


def publish_breaker_state(provider_name: str, breaker: CircuitBreaker) -> None:
    """Expose the breaker state to Prometheus: 1 if open or half-open, 0 if closed."""
    BREAKER_OPEN.labels(provider=provider_name).set(0 if breaker.state == "closed" else 1)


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


async def complete_with_fallback(
    request: ChatCompletionRequest,
    fallback_models: list[str],
    max_attempts: int = 3,
    base_delay: float = 0.5,
) -> ChatCompletionResponse:
    """Try the requested model, then each fallback, skipping providers whose circuit is open."""
    models = [request.model, *fallback_models]
    last_error = None

    for model in models:
        provider = get_provider(model)
        breaker = get_breaker(provider.name)

        if not breaker.allow_request():
            logger.warning("Circuit open for %s: skipping %s", provider.name, model)
            last_error = ProviderError(
                provider.name, "circuit open (recently failing)", retryable=True
            )
            continue

        attempt_request = request.model_copy(update={"model": model})
        try:
            response = await complete_with_retries(
                provider, attempt_request, max_attempts, base_delay
            )
        except ProviderError as error:
            breaker.record_failure()
            publish_breaker_state(provider.name, breaker)
            last_error = error
            logger.warning(
                "Model %s failed (%s); breaker for %s is %s",
                model,
                error,
                provider.name,
                breaker.state,
            )
            continue

        breaker.record_success()
        publish_breaker_state(provider.name, breaker)
        return response

    raise last_error


async def open_stream(
    request: ChatCompletionRequest,
    fallback_models: list[str],
    max_attempts: int = 3,
    base_delay: float = 0.5,
) -> tuple[ChatCompletionChunk, AsyncIterator[ChatCompletionChunk]]:
    """Start a stream from the first model that produces a first chunk.

    Retries, fallback and the circuit breaker only work BEFORE the first chunk: once a chunk
    has been sent to the app, the 200 status is already out and we can't switch providers.
    Returns (first_chunk, rest_of_stream).
    """
    models = [request.model, *fallback_models]
    last_error = None

    for model in models:
        provider = get_provider(model)
        breaker = get_breaker(provider.name)

        if not breaker.allow_request():
            logger.warning("Circuit open for %s: skipping %s", provider.name, model)
            last_error = ProviderError(
                provider.name, "circuit open (recently failing)", retryable=True
            )
            continue

        attempt_request = request.model_copy(update={"model": model})
        for attempt in range(1, max_attempts + 1):
            chunks = provider.stream(attempt_request)
            try:
                first = await anext(chunks)
            except StopAsyncIteration:
                last_error = ProviderError(
                    provider.name, "returned an empty stream", retryable=True
                )
                break
            except ProviderError as error:
                last_error = error
                if not error.retryable or attempt == max_attempts:
                    break
                delay = random.uniform(0, base_delay * 2 ** (attempt - 1))
                logger.warning(
                    "%s (stream attempt %d/%d), retrying in %.2fs",
                    error,
                    attempt,
                    max_attempts,
                    delay,
                )
                await asyncio.sleep(delay)
                continue

            breaker.record_success()
            publish_breaker_state(provider.name, breaker)
            return first, chunks

        breaker.record_failure()
        publish_breaker_state(provider.name, breaker)
        logger.warning(
            "Model %s failed to start streaming (%s); breaker for %s is %s",
            model,
            last_error,
            provider.name,
            breaker.state,
        )

    raise last_error
