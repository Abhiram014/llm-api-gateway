import asyncio

from sqlalchemy import text

from app.db import engine


async def main():
    async with engine.connect() as connection:
        result = await connection.execute(text("SELECT version()"))
        print(result.scalar())
    await engine.dispose()


asyncio.run(main())
