import asyncio

from app.rate_limit import take_from_bucket
from app.redis_client import redis_client


async def main():
    key = "ratelimit:demo"
    await redis_client.delete(key)

    for i in range(1, 8):
        allowed, left = await take_from_bucket(key, capacity=5, per_minute=30)
        status = "allowed" if allowed else "REFUSED"
        print(f"Request {i}: {status}  (tokens left: {left:.2f})")

    print("Waiting 4 seconds...")
    await asyncio.sleep(4)

    allowed, left = await take_from_bucket(key, capacity=5, per_minute=30)
    status = "allowed" if allowed else "REFUSED"
    print(f"After waiting: {status}  (tokens left: {left:.2f})")

    await redis_client.aclose()


asyncio.run(main())
