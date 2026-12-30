import hashlib
import json
import logging

from redis.exceptions import RedisError

from app.config import settings
from app.redis_client import redis_client
from app.schemas import ChatCompletionRequest, ChatCompletionResponse

logger = logging.getLogger(__name__)


def cache_key(request: ChatCompletionRequest) -> str:
    """Identical model + messages + settings always give the same key."""
    payload = request.model_dump(exclude_none=True)
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"))
    return "cache:exact:" + hashlib.sha256(canonical.encode()).hexdigest()


def is_cacheable(request: ChatCompletionRequest) -> bool:
    """Don't cache requests that explicitly ask for randomness."""
    return request.temperature is None or request.temperature == 0


async def get_cached(request: ChatCompletionRequest) -> ChatCompletionResponse | None:
    """Return the saved answer for this exact request, or None (a miss)."""
    try:
        data = await redis_client.get(cache_key(request))
    except RedisError as error:
        logger.warning("Cache unavailable (%s): treating as a miss", error)
        return None

    if data is None:
        return None
    return ChatCompletionResponse.model_validate_json(data)


async def save_to_cache(request: ChatCompletionRequest, response: ChatCompletionResponse) -> None:
    """Save an answer for this exact request, expiring after the TTL."""
    try:
        await redis_client.set(
            cache_key(request), response.model_dump_json(), ex=settings.cache_ttl_seconds
        )
    except RedisError as error:
        logger.warning("Cache unavailable (%s): answer not saved", error)
