import asyncio
from collections.abc import AsyncIterator

from app.providers.base import Provider, build_chunk, new_chunk_id
from app.schemas import (
    ChatCompletionChunk,
    ChatCompletionRequest,
    ChatCompletionResponse,
    Choice,
    Message,
    Usage,
)

def estimate_tokens(text: str) -> int:
    """Rough token count: about 4 characters per token."""
    return max(1, len(text) // 4)


class MockProvider(Provider):
    """A fake provider that answers instantly. Free, no API key. Used for tests and load tests."""
    name = "mock"
    stream_delay: float = 0.05  # seconds between streamed words, so streaming is visible
    
    async def complete(self, request: ChatCompletionRequest) -> ChatCompletionResponse:
        last_message = request.messages[-1].content
        reply = f"Mock response to: {last_message}"

        prompt_tokens = sum(estimate_tokens(m.content) for m in request.messages)
        completion_tokens = estimate_tokens(reply)

        return ChatCompletionResponse(
            model=request.model,
            choices=[
                Choice(
                    index=0,
                    message=Message(role="assistant", content=reply),
                    finish_reason="stop",
                )
            ],
            usage=Usage(
                prompt_tokens=prompt_tokens,
                completion_tokens=completion_tokens,
                total_tokens=prompt_tokens + completion_tokens,
            ),
        )

    async def stream(self, request: ChatCompletionRequest) -> AsyncIterator[ChatCompletionChunk]:
        """Send the same reply as complete(), one word per chunk."""
        reply = f"Mock response to: {request.messages[-1].content}"
        chunk_id = new_chunk_id()

        yield build_chunk(chunk_id, request.model, role="assistant", content="")
        for i, word in enumerate(reply.split(" ")):
            await asyncio.sleep(self.stream_delay)
            yield build_chunk(chunk_id, request.model, content=word if i == 0 else " " + word)
        yield build_chunk(chunk_id, request.model, finish_reason="stop")

        prompt_tokens = sum(estimate_tokens(m.content) for m in request.messages)
        completion_tokens = estimate_tokens(reply)
        yield build_chunk(
            chunk_id,
            request.model,
            usage=Usage(
                prompt_tokens=prompt_tokens,
                completion_tokens=completion_tokens,
                total_tokens=prompt_tokens + completion_tokens,
            ),
        )
