from abc import ABC, abstractmethod

from app.schemas import ChatCompletionRequest, ChatCompletionResponse


class Provider(ABC):
    """The rule every provider must follow."""

    @abstractmethod
    async def complete(self, request: ChatCompletionRequest) -> ChatCompletionResponse:
        """Send the request to this provider and return an OpenAI-shaped response."""