import hashlib
import secrets

from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import get_session
from app.tables import ApiKey

KEY_PREFIX = "gw_"


def generate_api_key() -> str:
    """Create a new random API key, e.g. gw_k3J9xQ2m..."""
    return KEY_PREFIX + secrets.token_urlsafe(32)


def hash_api_key(key: str) -> str:
    """SHA-256 hash of a key, as 64 hex characters."""
    return hashlib.sha256(key.encode()).hexdigest()


bearer_scheme = HTTPBearer(auto_error=False)


async def require_api_key(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    session: AsyncSession = Depends(get_session),
) -> ApiKey:
    """Check the Bearer key on the request; return its row or stop with 401."""
    if credentials is None:
        raise HTTPException(status_code=401, detail="Missing API key")

    key_hash = hash_api_key(credentials.credentials)
    try:
        result = await session.execute(select(ApiKey).where(ApiKey.key_hash == key_hash))
        api_key = result.scalar_one_or_none()
    except (SQLAlchemyError, OSError) as error:
        # Postgres is down or unreachable: say so with 503 instead of crashing with 500.
        raise HTTPException(
            status_code=503, detail="Database unavailable, try again shortly"
        ) from error
    finally:
        # Give the connection back to the pool now, not at the end of the request.
        # Otherwise each request holds one connection while it waits for a second one
        # (semantic cache, request log), and under load the pool runs dry and deadlocks.
        await session.close()

    if api_key is None or not api_key.is_active:
        raise HTTPException(status_code=401, detail="Invalid or inactive API key")

    return api_key
