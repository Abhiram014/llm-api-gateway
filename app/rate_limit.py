import math

from fastapi import Depends, HTTPException

from app.auth import require_api_key
from app.config import settings
from app.redis_client import redis_client
from app.tables import ApiKey
import logging

from redis.exceptions import RedisError

logger = logging.getLogger(__name__)

TOKEN_BUCKET_SCRIPT = """
local key = KEYS[1]
local capacity = tonumber(ARGV[1])
local refill_per_second = tonumber(ARGV[2])
local cost = tonumber(ARGV[3])
local force = tonumber(ARGV[4])

local t = redis.call('TIME')
local now = tonumber(t[1]) + tonumber(t[2]) / 1000000

local bucket = redis.call('HMGET', key, 'tokens', 'updated')
local tokens = tonumber(bucket[1]) or capacity
local updated = tonumber(bucket[2]) or now

tokens = math.min(capacity, tokens + (now - updated) * refill_per_second)

local allowed = 0
if force == 1 or tokens >= cost then
    tokens = tokens - cost
    allowed = 1
end

redis.call('HSET', key, 'tokens', tokens, 'updated', now)
redis.call('EXPIRE', key, math.ceil(capacity / refill_per_second) * 2)

return {allowed, tostring(tokens)}
"""

_bucket_script = redis_client.register_script(TOKEN_BUCKET_SCRIPT)


async def take_from_bucket(
    key: str, capacity: float, per_minute: float, cost: float = 1, force: bool = False
) -> tuple[bool, float]:
    """Try to take `cost` from the bucket at `key`. With force=True, always take (may go below 0).

    If Redis is unavailable, fail open: allow the request and log a warning.
    """
    try:
        allowed, tokens_left = await _bucket_script(
            keys=[key], args=[capacity, per_minute / 60, cost, 1 if force else 0]
        )
    except RedisError as error:
        logger.warning("Rate limiter unavailable (%s): failing open, request allowed", error)
        return True, float(capacity)

    return allowed == 1, float(tokens_left)


async def enforce_request_limit(api_key: ApiKey = Depends(require_api_key)) -> ApiKey:
    """Allow N requests per minute per API key; refuse the rest with 429."""
    per_minute = settings.rate_limit_requests_per_minute

    allowed, tokens_left = await take_from_bucket(
        key=f"ratelimit:requests:{api_key.id}",
        capacity=per_minute,
        per_minute=per_minute,
    )

    if not allowed:
        refill_per_second = per_minute / 60
        retry_after = math.ceil((1 - tokens_left) / refill_per_second)
        raise HTTPException(
            status_code=429,
            detail="Rate limit exceeded: too many requests per minute",
            headers={"Retry-After": str(retry_after)},
        )

    return api_key


def _token_bucket_key(api_key: ApiKey) -> str:
    return f"ratelimit:tokens:{api_key.id}"


async def enforce_token_limit(api_key: ApiKey = Depends(enforce_request_limit)) -> ApiKey:
    """Refuse with 429 while this key's token bucket is in debt (below zero)."""
    per_minute = settings.rate_limit_tokens_per_minute

    allowed, tokens_left = await take_from_bucket(
        key=_token_bucket_key(api_key),
        capacity=per_minute,
        per_minute=per_minute,
        cost=0,
    )

    if not allowed:
        refill_per_second = per_minute / 60
        retry_after = max(1, math.ceil(-tokens_left / refill_per_second))
        raise HTTPException(
            status_code=429,
            detail="Rate limit exceeded: too many tokens per minute",
            headers={"Retry-After": str(retry_after)},
        )

    return api_key


async def record_token_usage(api_key: ApiKey, tokens_used: int) -> None:
    """After a response, take the tokens it actually used (may push the bucket below zero)."""
    per_minute = settings.rate_limit_tokens_per_minute

    await take_from_bucket(
        key=_token_bucket_key(api_key),
        capacity=per_minute,
        per_minute=per_minute,
        cost=tokens_used,
        force=True,
    )