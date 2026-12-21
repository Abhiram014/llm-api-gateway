from app.config import settings
from app.providers.base import Provider
from app.providers.mock import MockProvider
from app.providers.openai_provider import OpenAIProvider
from app.providers.anthropic_provider import AnthropicProvider

mock_provider = MockProvider()
openai_provider = OpenAIProvider(
    base_url=settings.openai_base_url,
    api_key=settings.openai_api_key,
)

ollama_provider = OpenAIProvider(
    base_url=settings.ollama_base_url,
    api_key="ollama",
    name="ollama"
)

anthropic_provider = AnthropicProvider(
    api_key=settings.anthropic_api_key,
    base_url=settings.anthropic_base_url,
)


def get_provider(model: str) -> Provider:
    """Pick the provider that handles this model name."""
    if model == "mock":
        return mock_provider
    if model.startswith("gpt-"):
        return openai_provider
    if model.startswith("llama"):
        return ollama_provider
    if model.startswith("claude-"):
        return anthropic_provider
    raise ValueError(f"Unknown model: {model}")