import asyncio

import httpx
from sqlalchemy import text

from app.config import settings
from app.db import engine
from app.redis_client import redis_client

CHECK_TIMEOUT_SECONDS = 2.0


async def check_postgres() -> None:
    async with engine.connect() as connection:
        await connection.execute(text("SELECT 1"))


async def check_redis() -> None:
    await redis_client.ping()


async def check_ollama() -> None:
    async with httpx.AsyncClient(timeout=CHECK_TIMEOUT_SECONDS) as client:
        response = await client.get(settings.ollama_base_url.removesuffix("/v1"))
        response.raise_for_status()


async def run_check(check) -> str:
    """Run one check with a time limit. Returns "ok" or "down (<error type>)"."""
    try:
        await asyncio.wait_for(check(), CHECK_TIMEOUT_SECONDS)
        return "ok"
    except Exception as error:
        return f"down ({type(error).__name__})"


async def readiness() -> tuple[dict, int]:
    """Postgres is required (auth fails closed); Redis and Ollama only degrade the service."""
    postgres, redis, ollama = await asyncio.gather(
        run_check(check_postgres), run_check(check_redis), run_check(check_ollama)
    )
    checks = {"postgres": postgres, "redis": redis, "ollama": ollama}

    if postgres != "ok":
        return {"status": "not_ready", "checks": checks}, 503

    status = "ready" if all(result == "ok" for result in checks.values()) else "degraded"
    return {"status": status, "checks": checks}, 200
