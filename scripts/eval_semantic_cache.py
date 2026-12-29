import asyncio
import math
import sys

from app.config import settings
from app.embeddings import embed
from app.semantic_cache import guard_blocks, negation_mismatch
from scripts.semantic_pairs import HOLDOUT_MATCH, HOLDOUT_NOT_MATCH, SHOULD_MATCH, SHOULD_NOT_MATCH

THRESHOLDS = [round(0.80 + 0.02 * i, 2) for i in range(10)]


def cosine_similarity(a: list[float], b: list[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b))
    return dot / (math.sqrt(sum(x * x for x in a)) * math.sqrt(sum(y * y for y in b)))


def rate(rows, threshold: float, use_guard: bool) -> float:
    """Share of pairs that would be served from the cache at this threshold."""
    served = [
        similarity >= threshold and not (use_guard and blocked)
        for _, _, similarity, blocked in rows
    ]
    return sum(served) / len(rows)


async def main():
    if len(sys.argv) > 1:
        settings.embedding_model = sys.argv[1]
    print(f"Embedding model: {settings.embedding_model}\n")

    all_pairs = SHOULD_MATCH + SHOULD_NOT_MATCH + HOLDOUT_MATCH + HOLDOUT_NOT_MATCH
    texts = {text for pair in all_pairs for text in pair}
    vectors = {text: await embed(text) for text in texts}

    def score(pairs, guard):
        return [
            (a, b, cosine_similarity(vectors[a], vectors[b]), guard(a, b))
            for a, b in pairs
        ]

    def table(title, positives_pairs, negatives_pairs):
        print(title)
        print("           -- negation guard only --    ---- both guards ----")
        print("threshold  hit rate   false hits      hit rate   false hits")
        neg_pos = score(positives_pairs, negation_mismatch)
        neg_neg = score(negatives_pairs, negation_mismatch)
        both_pos = score(positives_pairs, guard_blocks)
        both_neg = score(negatives_pairs, guard_blocks)
        for t in THRESHOLDS:
            print(
                f"  {t:.2f}     {rate(neg_pos, t, True):5.0%}      {rate(neg_neg, t, True):5.0%}"
                f"           {rate(both_pos, t, True):5.0%}      {rate(both_neg, t, True):5.0%}"
            )
        print()
        return both_pos, both_neg

    positives, negatives = table(
        f"MAIN SET ({len(SHOULD_MATCH)} match / {len(SHOULD_NOT_MATCH)} not)", SHOULD_MATCH, SHOULD_NOT_MATCH
    )
    table(
        f"HELD-OUT SET ({len(HOLDOUT_MATCH)} match / {len(HOLDOUT_NOT_MATCH)} not)", HOLDOUT_MATCH, HOLDOUT_NOT_MATCH
    )

    print("Real paraphrases the guards wrongly block (main set):")
    for a, b, similarity, blocked in positives:
        if blocked:
            print(f"  {similarity:.3f}  {a!r} / {b!r}")

    print("\nLook-alikes that still get through both guards (main set), most similar first:")
    for a, b, similarity, blocked in sorted(negatives, key=lambda row: -row[2]):
        if not blocked:
            print(f"  {similarity:.3f}  {a!r} / {b!r}")     

asyncio.run(main())