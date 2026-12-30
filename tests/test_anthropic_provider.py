import asyncio
import json

import httpx

from app.providers.anthropic_provider import AnthropicProvider, from_anthropic_response
from app.schemas import ChatCompletionRequest

FAKE_ANTHROPIC_REPLY = {
    "id": "msg_fake123",
    "type": "message",
    "role": "assistant",
    "model": "claude-sonnet",
    "content": [{"type": "text", "text": "Hello from fake Anthropic!"}],
    "stop_reason": "end_turn",
    "usage": {"input_tokens": 12, "output_tokens": 6},
}


def test_anthropic_provider_translates_both_ways():
    seen = {}

    def fake_anthropic(request: httpx.Request) -> httpx.Response:
        seen["url"] = str(request.url)
        seen["headers"] = request.headers
        seen["body"] = json.loads(request.content)
        return httpx.Response(200, json=FAKE_ANTHROPIC_REPLY)

    client = httpx.AsyncClient(transport=httpx.MockTransport(fake_anthropic))
    provider = AnthropicProvider(api_key="sk-ant-test", client=client)

    request = ChatCompletionRequest(
        model="claude-sonnet",
        messages=[
            {"role": "system", "content": "Be brief."},
            {"role": "user", "content": "Hi"},
        ],
    )
    response = asyncio.run(provider.complete(request))

    # What it SENT (our format -> Anthropic's)
    assert seen["url"] == "https://api.anthropic.com/v1/messages"
    assert seen["headers"]["x-api-key"] == "sk-ant-test"
    assert seen["headers"]["anthropic-version"] == "2023-06-01"
    assert seen["body"]["system"] == "Be brief."
    assert seen["body"]["messages"] == [{"role": "user", "content": "Hi"}]
    assert seen["body"]["max_tokens"] == 1024

    # What it RETURNED (Anthropic's -> our format)
    assert response.id == "msg_fake123"
    assert response.choices[0].message.content == "Hello from fake Anthropic!"
    assert response.choices[0].finish_reason == "stop"
    assert response.usage.prompt_tokens == 12
    assert response.usage.completion_tokens == 6
    assert response.usage.total_tokens == 18


def test_max_tokens_stop_reason_becomes_length():
    reply = {**FAKE_ANTHROPIC_REPLY, "stop_reason": "max_tokens"}

    response = from_anthropic_response(reply)

    assert response.choices[0].finish_reason == "length"
