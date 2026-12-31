from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # App
    app_name: str = "LLM Gateway"
    environment: str = "development"

    # Postgres
    postgres_user: str
    postgres_password: str
    postgres_db: str
    postgres_host: str = "localhost"
    postgres_port: int = 5432

    # Retries
    retry_max_attempts: int = 3
    retry_base_delay: float = 0.5

    # Fallbacks: model -> backup models to try, in order
    fallback_models: dict[str, list[str]] = {
        "llama3.2:1b": ["mock"],
        "gpt-4o-mini": ["llama3.2:1b", "mock"],
    }

    # Router: "model": "auto" sends easy prompts to the cheap model, hard ones to the strong one
    router_easy_model: str = "llama3.2:1b"
    router_hard_model: str = "gpt-4o-mini"

    # Circuit breaker
    breaker_failure_threshold: int = 5
    breaker_reset_seconds: float = 30.0

    # Redis
    redis_host: str = "localhost"
    redis_port: int = 6379

    # Providers
    openai_base_url: str = "https://api.openai.com/v1"
    openai_api_key: str | None = None

    ollama_base_url: str = "http://localhost:11434/v1"

    anthropic_base_url: str = "https://api.anthropic.com/v1"
    anthropic_api_key: str | None = None

    # Rate limits (per API key)
    rate_limit_requests_per_minute: int = 20
    rate_limit_tokens_per_minute: int = 10000

    # Prices in USD per 1 million tokens: model -> [input price, output price].
    # Example values only: check the providers' pricing pages and update.
    model_prices: dict[str, list[float]] = {
        "gpt-4o-mini": [0.15, 0.60],
        "claude-3-5-haiku-latest": [0.80, 4.00],
    }

    # Exact-match cache
    cache_enabled: bool = True
    cache_ttl_seconds: int = 3600

    # Semantic cache (embeddings come from Ollama)
    embedding_model: str = "nomic-embed-text"
    ollama_embed_url: str = "http://localhost:11434/api/embed"

    semantic_cache_enabled: bool = True
    semantic_cache_threshold: float = 0.82

    @property
    def database_url(self) -> str:
        return (
            f"postgresql+asyncpg://{self.postgres_user}:{self.postgres_password}"
            f"@{self.postgres_host}:{self.postgres_port}/{self.postgres_db}"
        )

    @property
    def redis_url(self) -> str:
        return f"redis://{self.redis_host}:{self.redis_port}/0"


settings = Settings()
