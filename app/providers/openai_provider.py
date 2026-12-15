import httpx

from app.providers.base import Provider
from app.schemas import ChatCompletionRequest, ChatCompletionResponse


class OpenAIProvider(Provider):
    """Talks to any server that speaks OpenAI's chat format (OpenAI itself, Ollama, ...)."""

    def __init__(self,base_url: str,api_key: str | None,timeout: float = 60.0,
        client: httpx.AsyncClient | None = None,):
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.client = client or httpx.AsyncClient(timeout=timeout)

    async def complete(self, request: ChatCompletionRequest) -> ChatCompletionResponse:
        response = await self.client.post(
            f"{self.base_url}/chat/completions",
            headers={"Authorization": f"Bearer {self.api_key}"},
            json=request.model_dump(exclude_none=True),
        )
        response.raise_for_status()
        return ChatCompletionResponse.model_validate(response.json())