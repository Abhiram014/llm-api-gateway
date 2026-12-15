import asyncio
import sys

from app.auth import generate_api_key, hash_api_key
from app.db import SessionLocal, engine
from app.tables import ApiKey


async def main(name: str):
    key = generate_api_key()

    async with SessionLocal() as session:
        session.add(
            ApiKey(name=name, key_prefix=key[:10], key_hash=hash_api_key(key))
        )
        await session.commit()

    await engine.dispose()

    print(f"Created API key '{name}':")
    print()
    print(f"    {key}")
    print()
    print("Copy it now. It is stored only as a hash and cannot be shown again.")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        print("Usage: python -m scripts.create_api_key <name>")
        sys.exit(1)
    asyncio.run(main(sys.argv[1]))