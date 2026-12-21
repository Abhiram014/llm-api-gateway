from abc import ABC, abstractmethod

import httpx

from app.schemas import ChatCompletionRequest, ChatCompletionResponse

RETRYABLE_STATUS_CODES = {429, 500, 502, 503, 504}


class ProviderError(Exception):
    """A provider failed. `retryable` says whether trying again might work."""

    def __init__(self, provider: str, message: str, retryable: bool, status_code: int | None = None):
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