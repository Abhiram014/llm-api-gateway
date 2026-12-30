import hashlib
import logging
import re
from typing import NamedTuple

from sqlalchemy import text

from app.config import settings
from app.db import SessionLocal
from app.embeddings import embed
from app.schemas import ChatCompletionRequest, ChatCompletionResponse

logger = logging.getLogger(__name__)

SCHEMA_STATEMENTS = [
    """
    CREATE TABLE IF NOT EXISTS semantic_cache (
        id BIGSERIAL PRIMARY KEY,
        model TEXT NOT NULL,
        system_prompt_hash TEXT NOT NULL,
        question TEXT NOT NULL,
        embedding vector(768) NOT NULL,
        response_json TEXT NOT NULL,
        created_at TIMESTAMPTZ NOT NULL DEFAULT now()
    )
    """,
    """
    CREATE INDEX IF NOT EXISTS semantic_cache_model_idx
    ON semantic_cache (model, system_prompt_hash)
    """,
    """
    CREATE INDEX IF NOT EXISTS semantic_cache_embedding_idx
    ON semantic_cache USING hnsw (embedding vector_cosine_ops)
    """,
]

NEGATION_WORDS = {
    "not",
    "no",
    "never",
    "none",
    "nor",
    "without",
    "cannot",
    "don't",
    "doesn't",
    "didn't",
    "isn't",
    "aren't",
    "wasn't",
    "weren't",
    "can't",
    "won't",
    "wouldn't",
    "shouldn't",
    "couldn't",
    "dont",
    "cant",
    "wont",
}


class SemanticHit(NamedTuple):
    response: ChatCompletionResponse
    similarity: float
    matched_question: str


# ---------- Rules ----------


def split_request(request: ChatCompletionRequest) -> tuple[str, str] | None:
    """Return (question, system_prompt) if this request is safe for the semantic cache, else None."""
    if request.temperature not in (None, 0):
        return None

    user_messages = [m for m in request.messages if m.role == "user"]
    assistant_messages = [m for m in request.messages if m.role == "assistant"]
    if len(user_messages) != 1 or assistant_messages:
        return None

    system_prompt = "\n\n".join(m.content for m in request.messages if m.role == "system")
    return user_messages[0].content, system_prompt


def has_negation(sentence: str) -> bool:
    words = re.findall(r"[a-z']+", sentence.lower().replace("\u2019", "'"))
    return any(word in NEGATION_WORDS or word.endswith("n't") for word in words)


def negation_mismatch(first: str, second: str) -> bool:
    """True if exactly one of the two sentences contains a negation."""
    return has_negation(first) != has_negation(second)


def _words(sentence: str) -> list[str]:
    return re.findall(r"[a-z0-9']+", sentence.lower().replace("\u2019", "'"))


def small_difference(first: str, second: str, max_changed: int = 2) -> bool:
    """True if the questions are nearly identical: a word or two swapped, or the same words reordered."""
    first_words, second_words = _words(first), _words(second)
    only_first = set(first_words) - set(second_words)
    only_second = set(second_words) - set(first_words)

    if not only_first and not only_second:
        return first_words != second_words

    return (
        bool(only_first)
        and bool(only_second)
        and len(only_first) <= max_changed
        and len(only_second) <= max_changed
    )


def guard_blocks(first: str, second: str) -> bool:
    """Should this match be refused even though the vectors are close?"""
    return negation_mismatch(first, second) or small_difference(first, second)


# ---------- Helpers ----------


def _hash(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


def _to_pgvector(vector: list[float]) -> str:
    return "[" + ",".join(str(number) for number in vector) + "]"


# ---------- Lookup and save ----------

FIND_SQL = text(
    """
    SELECT question, response_json,
           1 - (embedding <=> CAST(CAST(:embedding AS text) AS vector)) AS similarity
    FROM semantic_cache
    WHERE model = :model
      AND system_prompt_hash = :system_hash
      AND created_at > now() - make_interval(secs => :ttl)
    ORDER BY embedding <=> CAST(CAST(:embedding AS text) AS vector)
    LIMIT 1
    """
)

INSERT_SQL = text(
    """
    INSERT INTO semantic_cache (model, system_prompt_hash, question, embedding, response_json)
    VALUES (:model, :system_hash, :question, CAST(CAST(:embedding AS text) AS vector), :response_json)
    """
)


async def find_similar(request: ChatCompletionRequest) -> SemanticHit | None:
    """Return a saved answer to a similar enough question, or None (a miss)."""
    parts = split_request(request)
    if parts is None:
        return None
    question, system_prompt = parts

    try:
        vector = await embed(question)
        async with SessionLocal() as session:
            result = await session.execute(
                FIND_SQL,
                {
                    "embedding": _to_pgvector(vector),
                    "model": request.model,
                    "system_hash": _hash(system_prompt),
                    "ttl": settings.cache_ttl_seconds,
                },
            )
            row = result.first()
    except Exception as error:
        logger.warning("Semantic cache unavailable (%s): treating as a miss", error)
        return None

    if row is None or row.similarity < settings.semantic_cache_threshold:
        return None

    if guard_blocks(question, row.question):
        logger.warning(
            "Guard blocked a semantic hit (%.3f): %r vs %r",
            row.similarity,
            question,
            row.question,
        )
        return None

    return SemanticHit(
        response=ChatCompletionResponse.model_validate_json(row.response_json),
        similarity=row.similarity,
        matched_question=row.question,
    )


async def save_semantic(request: ChatCompletionRequest, response: ChatCompletionResponse) -> None:
    """Store the question, its vector and the answer, for future similar questions."""
    parts = split_request(request)
    if parts is None:
        return
    question, system_prompt = parts

    try:
        vector = await embed(question)
        async with SessionLocal() as session:
            await session.execute(
                INSERT_SQL,
                {
                    "model": request.model,
                    "system_hash": _hash(system_prompt),
                    "question": question,
                    "embedding": _to_pgvector(vector),
                    "response_json": response.model_dump_json(),
                },
            )
            await session.commit()
    except Exception as error:
        logger.warning("Semantic cache unavailable (%s): answer not saved", error)
