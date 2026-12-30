import asyncio

from sqlalchemy import text

from app.db import SessionLocal, engine
from app.providers.mock import MockProvider
from app.schemas import ChatCompletionRequest
from app.semantic_cache import find_similar, save_semantic

MODEL = "demo-model"


def ask(question: str) -> ChatCompletionRequest:
    return ChatCompletionRequest(model=MODEL, messages=[{"role": "user", "content": question}])


async def main():
    async with SessionLocal() as session:
        await session.execute(text("DELETE FROM semantic_cache WHERE model = :m"), {"m": MODEL})
        await session.commit()

    for question in ["What is Redis?", "Cancel my order"]:
        request = ask(question)
        await save_semantic(request, await MockProvider().complete(request))
        print(f"Saved: {question!r}")
    print()

    for question in [
        "Explain Redis to me",
        "What is PostgreSQL?",
        "Please cancel my order",
        "Don't cancel my order",
    ]:
        hit = await find_similar(ask(question))
        if hit:
            print(f"HIT  {hit.similarity:.3f}  {question!r}  ->  matched {hit.matched_question!r}")
        else:
            print(f"MISS        {question!r}")

    await engine.dispose()


asyncio.run(main())
