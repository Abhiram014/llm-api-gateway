import asyncio

from fastapi.testclient import TestClient

from app import semantic_cache
from app.embeddings import EmbeddingError
from app.main import app
from app.providers.mock import MockProvider
from app.rate_limit import enforce_token_limit
from app.schemas import ChatCompletionRequest
from app.semantic_cache import (
    SemanticHit,
    find_similar,
    guard_blocks,
    negation_mismatch,
    small_difference,
    split_request,
)
from app.tables import ApiKey


def ask(content: str, **extra) -> ChatCompletionRequest:
    return ChatCompletionRequest(
        model="mock", messages=[{"role": "user", "content": content}], **extra
    )


# ---------- Guards ----------


def test_negation_mismatch():
    assert negation_mismatch("Cancel my order", "Don't cancel my order")
    assert negation_mismatch("Cancel my order", "Don\u2019t cancel my order")
    assert not negation_mismatch("Don't cancel my order", "Do not cancel my order")
    assert not negation_mismatch("What is Redis?", "Explain Redis to me")


def test_small_difference_blocks_swaps_and_reorders():
    assert small_difference("Turn on dark mode", "Turn off dark mode")
    assert small_difference("Order 2 large pizzas", "Order 3 large pizzas")
    assert small_difference("Convert Celsius to Fahrenheit", "Convert Fahrenheit to Celsius")


def test_small_difference_allows_added_words_and_rewording():
    assert not small_difference("Cancel my order", "Please cancel my order")
    assert not small_difference("What is Redis?", "Explain Redis to me")
    assert not small_difference("Cancel my order", "Cancel my order")


def test_guard_blocks_combines_both_guards():
    assert guard_blocks("Cancel my order", "Don't cancel my order")
    assert guard_blocks("Lock the front door", "Unlock the front door")
    assert not guard_blocks("Cancel my order", "Please cancel my order")


# ---------- Which requests are eligible ----------


def test_split_request_rules():
    assert split_request(ask("Hi")) == ("Hi", "")
    assert split_request(ask("Hi", temperature=0.7)) is None

    conversation = ChatCompletionRequest(
        model="mock",
        messages=[
            {"role": "user", "content": "Hi"},
            {"role": "assistant", "content": "Hello!"},
            {"role": "user", "content": "Tell me more"},
        ],
    )
    assert split_request(conversation) is None

    with_system = ChatCompletionRequest(
        model="mock",
        messages=[
            {"role": "system", "content": "Answer in French"},
            {"role": "user", "content": "Hi"},
        ],
    )
    assert split_request(with_system) == ("Hi", "Answer in French")


# ---------- Fail open ----------


def test_find_similar_fails_open_when_embedding_fails(monkeypatch):
    async def broken_embed(text):
        raise EmbeddingError("Ollama is down")

    monkeypatch.setattr(semantic_cache, "embed", broken_embed)

    assert asyncio.run(find_similar(ask("What is Redis?"))) is None


# ---------- Endpoint ----------


def test_semantic_hit_skips_the_provider(monkeypatch):
    body = {"model": "mock", "messages": [{"role": "user", "content": "Explain Redis to me"}]}
    saved = asyncio.run(MockProvider().complete(ChatCompletionRequest(**body)))

    async def fake_hit(request):
        return SemanticHit(response=saved, similarity=0.93, matched_question="What is Redis?")

    async def must_not_be_called(*args, **kwargs):
        raise AssertionError("the provider was called on a semantic cache hit")

    monkeypatch.setattr("app.main.find_similar", fake_hit)
    monkeypatch.setattr("app.main.complete_with_fallback", must_not_be_called)
    app.dependency_overrides[enforce_token_limit] = lambda: ApiKey(
        id=1, name="test", key_prefix="gw_test", key_hash="x" * 64, is_active=True
    )

    try:
        response = TestClient(app).post("/v1/chat/completions", json=body)
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 200
    assert response.json()["id"] == saved.id
