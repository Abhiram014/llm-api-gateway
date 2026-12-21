from app.schemas import ChatCompletionRequest, ChatCompletionResponse, Choice, Message, Usage
from app.providers.base import Provider

def estimate_tokens(text: str) -> int:
    """Rough token count: about 4 characters per token."""
    return max(1, len(text) // 4)


class MockProvider(Provider):
    """A fake provider that answers instantly. Free, no API key. Used for tests and load tests."""
    name = "mock"
    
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