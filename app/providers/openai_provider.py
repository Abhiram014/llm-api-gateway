import httpx

from app.providers.base import Provider, post_json
from app.schemas import ChatCompletionRequest, ChatCompletionResponse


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

    async def complete(self, request: ChatCompletionRequest) -> ChatCompletionResponse:
        headers = {}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"

        data = await post_json(
            self.client,
            self.name,
            f"{self.base_url}/chat/completions",
            headers,
            request.model_dump(exclude_none=True),
        )
        return ChatCompletionResponse.model_validate(data)