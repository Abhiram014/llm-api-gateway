import asyncio

from app.redis_client import redis_client


async def main():
    print("PING ->", await redis_client.ping())

    await redis_client.set("hello", "world", ex=30)
    print("GET hello ->", await redis_client.get("hello"))
    print("TTL hello ->", await redis_client.ttl("hello"), "seconds left")

    await redis_client.aclose()


asyncio.run(main())
