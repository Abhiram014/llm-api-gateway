import asyncio
import math

from app.embeddings import embed


def cosine_similarity(a: list[float], b: list[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b))
    norm_a = math.sqrt(sum(x * x for x in a))
    norm_b = math.sqrt(sum(y * y for y in b))
    return dot / (norm_a * norm_b)


PAIRS = [
    ("What is Redis?", "Explain Redis to me"),
    ("What is Redis?", "What is PostgreSQL?"),
    ("What is Redis?", "How do I bake bread?"),
    ("Cancel my order", "Don't cancel my order"),
]


async def main():
    vector = await embed("What is Redis?")
    print(f"One embedding has {len(vector)} numbers. First five: {vector[:5]}")
    print()

    for first, second in PAIRS:
        similarity = cosine_similarity(await embed(first), await embed(second))
        print(f"{similarity:.3f}   {first!r}  vs  {second!r}")


asyncio.run(main())
