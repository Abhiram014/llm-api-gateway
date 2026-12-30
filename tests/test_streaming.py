import asyncio
import json

import httpx
import pytest
from fastapi.testclient import TestClient

from app import resilience
from app.main import app
from app.providers import registry
from app.providers.base import Provider, ProviderError, build_chunk, new_chunk_id
from app.providers.mock import MockProvider
from app.providers.openai_provider import OpenAIProvider
from app.rate_limit import enforce_token_limit
from app.schemas import ChatCompletionRequest
from app.tables import ApiKey

REQUEST = ChatCompletionRequest(model="mock", messages=[{"role": "user", "content": "Hi there"}])
BODY = {"model": "mock", "stream": True, "messages": [{"role": "user", "content": "Hi there"}]}


async def collect(chunks):
    return [chunk async for chunk in chunks]


def joined_text(chunks) -> str:
    return "".join(c.delta.content or "" for chunk in chunks for c in chunk.choices)


@pytest.fixture(autouse=True)
def fast_and_fresh(monkeypatch):
    monkeypatch.setattr(MockProvider, "stream_delay", 0)
    resilience._breakers.clear()
    yield
    resilience._breakers.clear()


@pytest.fixture
def client():
    app.dependency_overrides[enforce_token_limit] = lambda: ApiKey(
        id=1, name="test", key_prefix="gw_test", key_hash="x" * 64, is_active=True
    )
    yield TestClient(app)
    app.dependency_overrides.clear()


def parse_sse(text: str) -> list[str]:
    return [line[len("data: ") :] for line in text.splitlines() if line.startswith("data: ")]


# ---------- Providers ----------


def test_mock_streams_the_same_reply_word_by_word():
    chunks = asyncio.run(collect(MockProvider().stream(REQUEST)))

    assert chunks[0].choices[0].delta.role == "assistant"
    assert joined_text(chunks) == "Mock response to: Hi there"
    assert len(chunks) > 4
    assert chunks[-2].choices[0].finish_reason == "stop"
    assert chunks[-1].usage is not None and chunks[-1].choices == []


def test_openai_provider_parses_server_sent_events():
    seen = {}
    lines = [
        'data: {"id":"c1","object":"chat.completion.chunk","created":1,"model":"gpt-4o-mini",'
        '"choices":[{"index":0,"delta":{"role":"assistant","content":""},"finish_reason":null}]}',
        'data: {"id":"c1","object":"chat.completion.chunk","created":1,"model":"gpt-4o-mini",'
        '"choices":[{"index":0,"delta":{"content":"Hello"},"finish_reason":null}]}',
        'data: {"id":"c1","object":"chat.completion.chunk","created":1,"model":"gpt-4o-mini",'
        '"choices":[{"index":0,"delta":{"content":" world"},"finish_reason":"stop"}]}',
        "data: [DONE]",
    ]

    def fake_openai(request: httpx.Request) -> httpx.Response:
        seen["body"] = json.loads(request.content)
        return httpx.Response(200, text="\n\n".join(lines) + "\n\n")

    provider = OpenAIProvider(
        base_url="https://api.openai.com/v1",
        api_key="sk-test",
        client=httpx.AsyncClient(transport=httpx.MockTransport(fake_openai)),
    )
    chunks = asyncio.run(
        collect(provider.stream(REQUEST.model_copy(update={"model": "gpt-4o-mini"})))
    )

    assert seen["body"]["stream"] is True
    assert joined_text(chunks) == "Hello world"
    assert chunks[-1].choices[0].finish_reason == "stop"


def test_openai_provider_stream_error_becomes_provider_error():
    provider = OpenAIProvider(
        base_url="https://api.openai.com/v1",
        api_key="bad",
        client=httpx.AsyncClient(transport=httpx.MockTransport(lambda r: httpx.Response(401))),
    )

    with pytest.raises(ProviderError) as info:
        asyncio.run(collect(provider.stream(REQUEST)))
    assert info.value.retryable is False


def test_default_stream_sends_the_whole_answer_as_chunks():
    class CompleteOnly(Provider):
        name = "complete-only"

        async def complete(self, request):
            return await MockProvider().complete(request)

    chunks = asyncio.run(collect(CompleteOnly().stream(REQUEST)))

    assert joined_text(chunks) == "Mock response to: Hi there"
    assert chunks[-1].usage is not None


# ---------- Retries and fallback before the first chunk ----------


class FailingStream(Provider):
    name = "failing-stream"

    def __init__(self):
        self.calls = 0

    async def complete(self, request):
        raise NotImplementedError

    async def stream(self, request):
        self.calls += 1
        raise ProviderError(self.name, "down", retryable=True)
        yield  # makes this an async generator


def test_open_stream_falls_back_before_the_first_chunk(monkeypatch):
    broken = FailingStream()
    providers = {"primary": broken, "backup": MockProvider()}
    monkeypatch.setattr(resilience, "get_provider", lambda model: providers[model])
    request = REQUEST.model_copy(update={"model": "primary"})

    async def scenario():
        first, rest = await resilience.open_stream(
            request, ["backup"], max_attempts=2, base_delay=0
        )
        return [first] + await collect(rest)

    chunks = asyncio.run(scenario())

    assert broken.calls == 2
    assert chunks[0].model == "backup"
    assert joined_text(chunks) == "Mock response to: Hi there"


# ---------- The endpoint ----------


def test_streaming_endpoint_sends_sse_chunks_and_done(client):
    response = client.post("/v1/chat/completions", json=BODY)

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/event-stream")

    events = parse_sse(response.text)
    assert events[-1] == "[DONE]"
    chunks = [json.loads(e) for e in events[:-1]]
    assert all(c["object"] == "chat.completion.chunk" for c in chunks)
    text = "".join(ch["delta"].get("content", "") for c in chunks for ch in c["choices"])
    assert text == "Mock response to: Hi there"


def test_non_streaming_requests_are_unchanged(client, monkeypatch):
    async def no_op(*args, **kwargs):
        return None

    monkeypatch.setattr("app.main.record_token_usage", no_op)
    response = client.post("/v1/chat/completions", json={**BODY, "stream": False})

    assert response.status_code == 200
    assert response.json()["object"] == "chat.completion"


def test_provider_dying_mid_stream_sends_an_error_event(client, monkeypatch):
    async def breaks_after_one_chunk(request):
        chunk_id = new_chunk_id()
        yield build_chunk(chunk_id, request.model, role="assistant", content="")
        yield build_chunk(chunk_id, request.model, content="Partial")
        raise ProviderError("mock", "connection lost", retryable=True)

    monkeypatch.setattr(registry.mock_provider, "stream", breaks_after_one_chunk)

    response = client.post("/v1/chat/completions", json=BODY)

    assert response.status_code == 200  # already sent before the failure
    events = parse_sse(response.text)
    assert events[-1] == "[DONE]"
    error = json.loads(events[-2])
    assert "connection lost" in error["error"]["message"]


def test_stream_that_cannot_start_returns_502(client, monkeypatch):
    async def never_starts(request):
        raise ProviderError("mock", "down", retryable=False)
        yield

    monkeypatch.setattr(registry.mock_provider, "stream", never_starts)

    response = client.post("/v1/chat/completions", json=BODY)

    assert response.status_code == 502
