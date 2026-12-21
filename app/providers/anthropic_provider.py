import httpx

from app.providers.base import Provider, post_json
from app.schemas import ChatCompletionRequest, ChatCompletionResponse, Choice, Message, Usage

ANTHROPIC_VERSION = "2023-06-01"
DEFAULT_MAX_TOKENS = 1024

STOP_REASON_MAP = {
    "end_turn": "stop",
    "stop_sequence": "stop",
    "max_tokens": "length",
    "tool_use": "tool_calls",
}


def to_anthropic_request(request: ChatCompletionRequest) -> dict:
    """Translate our OpenAI-style request into Anthropic's format."""
    system_parts = [m.content for m in request.messages if m.role == "system"]
    chat_messages = [
        {"role": m.role, "content": m.content}
        for m in request.messages
        if m.role != "system"
    ]

    body = {
        "model": request.model,
        "max_tokens": request.max_tokens or DEFAULT_MAX_TOKENS,
        "messages": chat_messages,
    }
    if system_parts:
        body["system"] = "\n\n".join(system_parts)
    if request.temperature is not None:
        body["temperature"] = request.temperature

    return body


def from_anthropic_response(data: dict) -> ChatCompletionResponse:
    """Translate Anthropic's reply into our OpenAI-style response."""
    text = "".join(block["text"] for block in data["content"] if block["type"] == "text")
    input_tokens = data["usage"]["input_tokens"]
    output_tokens = data["usage"]["output_tokens"]

    return ChatCompletionResponse(
        id=data["id"],
        model=data["model"],
        choices=[
            Choice(
                index=0,
                message=Message(role="assistant", content=text),
                finish_reason=STOP_REASON_MAP.get(data["stop_reason"], "stop"),
            )
        ],
        usage=Usage(
            prompt_tokens=input_tokens,
            completion_tokens=output_tokens,
            total_tokens=input_tokens + output_tokens,
        ),
    )


class AnthropicProvider(Provider):
    """Talks to Anthropic's Messages API, translating to and from our format."""

    name = "anthropic"

    def __init__(
        self,
        api_key: str | None,
        base_url: str = "https://api.anthropic.com/v1",
        timeout: float = 60.0,
        client: httpx.AsyncClient | None = None,
    ):
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.client = client or httpx.AsyncClient(timeout=timeout)

    async def complete(self, request: ChatCompletionRequest) -> ChatCompletionResponse:
        headers = {"anthropic-version": ANTHROPIC_VERSION}
        if self.api_key:
            headers["x-api-key"] = self.api_key

        data = await post_json(
            self.client,
            self.name,
            f"{self.base_url}/messages",
            headers,
            to_anthropic_request(request),
        )
        return from_anthropic_response(data)