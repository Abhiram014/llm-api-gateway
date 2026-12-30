import asyncio
import json

import httpx
import pytest

from app.providers.base import ProviderError
from app.providers.openai_provider import OpenAIProvider
from app.schemas import ChatCompletionRequest

FAKE_OPENAI_REPLY = {
    "id": "chatcmpl-fake123",
    "object": "chat.completion",
    "created": 1765756800,
    "model": "gpt-4o-mini",
    "choices": [
        {
            "index": 0,
            "message": {"role": "assistant", "content": "Hello from fake OpenAI!"},
            "finish_reason": "stop",
        }
    ],
    "usage": {"prompt_tokens": 5, "completion_tokens": 4, "total_tokens": 9},
}


def test_openai_provider_sends_request_and_reads_reply():
    seen = {}

    def fake_openai(request: httpx.Request) -> httpx.Response:
        seen["url"] = str(request.url)
        seen["auth"] = request.headers["Authorization"]
        seen["body"] = json.loads(request.content)
        return httpx.Response(200, json=FAKE_OPENAI_REPLY)

    client = httpx.AsyncClient(transport=httpx.MockTransport(fake_openai))
    provider = OpenAIProvider(
        base_url="https://api.openai.com/v1",
        api_key="sk-test",
        client=client,
    )

    request = ChatCompletionRequest(
        model="gpt-4o-mini",
        messages=[{"role": "user", "content": "Hi"}],
    )
    response = asyncio.run(provider.complete(request))

    # What the provider SENT
    assert seen["url"] == "https://api.openai.com/v1/chat/completions"
    assert seen["auth"] == "Bearer sk-test"
    assert seen["body"]["model"] == "gpt-4o-mini"
    assert seen["body"]["messages"] == [{"role": "user", "content": "Hi"}]
    assert "temperature" not in seen["body"]

    # What the provider RETURNED
    assert response.id == "chatcmpl-fake123"
    assert response.choices[0].message.content == "Hello from fake OpenAI!"
    assert response.usage.total_tokens == 9


def test_openai_provider_raises_on_error_reply():
    def fake_openai(request: httpx.Request) -> httpx.Response:
        return httpx.Response(401, json={"error": {"message": "Invalid API key"}})

    client = httpx.AsyncClient(transport=httpx.MockTransport(fake_openai))
    provider = OpenAIProvider(base_url="https://api.openai.com/v1", api_key="bad", client=client)
    request = ChatCompletionRequest(
        model="gpt-4o-mini", messages=[{"role": "user", "content": "Hi"}]
    )

    with pytest.raises(ProviderError):
        asyncio.run(provider.complete(request))
