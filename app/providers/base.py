import uuid
from abc import ABC, abstractmethod
from collections.abc import AsyncIterator

import httpx

from app.schemas import (
    ChatCompletionChunk,
    ChatCompletionRequest,
    ChatCompletionResponse,
    ChunkChoice,
    Delta,
    Usage,
)

RETRYABLE_STATUS_CODES = {429, 500, 502, 503, 504}


class ProviderError(Exception):
    """A provider failed. `retryable` says whether trying again might work."""

    def __init__(
        self, provider: str, message: str, retryable: bool, status_code: int | None = None
    ):
        super().__init__(f"{provider}: {message}")
        self.provider = provider
        self.retryable = retryable
        self.status_code = status_code


class Provider(ABC):
    """The rule every provider must follow."""

    name: str = "provider"

    @abstractmethod
    async def complete(self, request: ChatCompletionRequest) -> ChatCompletionResponse:
        """Send the request to this provider and return an OpenAI-shaped response."""

    async def stream(self, request: ChatCompletionRequest) -> AsyncIterator[ChatCompletionChunk]:
        """Stream the answer as chunks.

        Default for providers without real streaming (e.g. Anthropic for now): get the whole
        answer with complete(), then send it as one content chunk. Providers that can stream
        for real (Mock, OpenAI, Ollama) override this.
        """
        response = await self.complete(request)
        chunk_id = response.id
        yield build_chunk(chunk_id, response.model, role="assistant", content="")
        yield build_chunk(chunk_id, response.model, content=response.choices[0].message.content)
        yield build_chunk(chunk_id, response.model, finish_reason=response.choices[0].finish_reason)
        yield build_chunk(chunk_id, response.model, usage=response.usage)


def new_chunk_id() -> str:
    return f"chatcmpl-{uuid.uuid4().hex}"


def build_chunk(
    chunk_id: str,
    model: str,
    *,
    role: str | None = None,
    content: str | None = None,
    finish_reason: str | None = None,
    usage: Usage | None = None,
) -> ChatCompletionChunk:
    """Build one OpenAI-style chunk. A usage-only chunk has no choices (like OpenAI's last chunk)."""
    if usage is not None:
        return ChatCompletionChunk(id=chunk_id, model=model, choices=[], usage=usage)
    return ChatCompletionChunk(
        id=chunk_id,
        model=model,
        choices=[ChunkChoice(delta=Delta(role=role, content=content), finish_reason=finish_reason)],
    )


async def post_json(
    client: httpx.AsyncClient, provider: str, url: str, headers: dict, body: dict
) -> dict:
    """POST JSON to a provider. Any failure becomes a ProviderError."""
    try:
        response = await client.post(url, headers=headers, json=body)
    except httpx.TimeoutException as error:
        raise ProviderError(provider, "timed out", retryable=True) from error
    except httpx.TransportError as error:
        raise ProviderError(provider, f"connection failed ({error})", retryable=True) from error

    if response.status_code >= 400:
        raise ProviderError(
            provider,
            f"returned HTTP {response.status_code}",
            retryable=response.status_code in RETRYABLE_STATUS_CODES,
            status_code=response.status_code,
        )

    return response.json()


async def stream_sse_chunks(
    client: httpx.AsyncClient, provider: str, url: str, headers: dict, body: dict
) -> AsyncIterator[ChatCompletionChunk]:
    """POST a streaming request and yield each `data:` line as a chunk, until [DONE].

    Failures before the first chunk become ProviderError (so retries and fallback still work).
    Failures in the middle of the stream also raise ProviderError, which the endpoint turns
    into an error event, because the 200 status has already been sent.
    """
    try:
        async with client.stream("POST", url, headers=headers, json=body) as response:
            if response.status_code >= 400:
                await response.aread()
                raise ProviderError(
                    provider,
                    f"returned HTTP {response.status_code}",
                    retryable=response.status_code in RETRYABLE_STATUS_CODES,
                    status_code=response.status_code,
                )
            async for line in response.aiter_lines():
                if not line.startswith("data:"):
                    continue
                data = line[len("data:") :].strip()
                if data == "[DONE]":
                    return
                yield ChatCompletionChunk.model_validate_json(data)
    except httpx.TimeoutException as error:
        raise ProviderError(provider, "timed out", retryable=True) from error
    except httpx.TransportError as error:
        raise ProviderError(provider, f"connection failed ({error})", retryable=True) from error
