from collections.abc import AsyncIterator

import httpx

from app.providers.base import Provider, post_json, stream_sse_chunks
from app.schemas import ChatCompletionChunk, ChatCompletionRequest, ChatCompletionResponse


class OpenAIProvider(Provider):
    """Talks to any server that speaks OpenAI's chat format (OpenAI itself, Ollama, ...)."""

    def __init__(
        self,
        base_url: str,
        api_key: str | None,
        name: str = "openai",
        timeout: float = 60.0,
        client: httpx.AsyncClient | None = None,
    ):
        self.name = name
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.client = client or httpx.AsyncClient(timeout=timeout)

    def _headers(self) -> dict:
        headers = {}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        return headers

    async def complete(self, request: ChatCompletionRequest) -> ChatCompletionResponse:
        body = request.model_dump(exclude_none=True)
        body["stream"] = False
        data = await post_json(
            self.client, self.name, f"{self.base_url}/chat/completions", self._headers(), body
        )
        return ChatCompletionResponse.model_validate(data)

    async def stream(self, request: ChatCompletionRequest) -> AsyncIterator[ChatCompletionChunk]:
        """Real streaming: ask the server for SSE and pass each chunk straight through."""
        body = request.model_dump(exclude_none=True)
        body["stream"] = True
        body["stream_options"] = {"include_usage": True}
        async for chunk in stream_sse_chunks(
            self.client, self.name, f"{self.base_url}/chat/completions", self._headers(), body
        ):
            yield chunk
