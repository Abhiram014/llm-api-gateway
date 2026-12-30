import httpx

from app.config import settings

_client = httpx.AsyncClient(timeout=30)


class EmbeddingError(Exception):
    """The embedding model couldn't be reached or failed."""


async def embed(text: str) -> list[float]:
    """Turn text into a vector (a list of numbers) using Ollama."""
    try:
        response = await _client.post(
            settings.ollama_embed_url,
            json={"model": settings.embedding_model, "input": text},
        )
        response.raise_for_status()
    except httpx.HTTPError as error:
        raise EmbeddingError(f"embedding failed ({error})") from error

    return response.json()["embeddings"][0]
