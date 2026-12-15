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

    # Redis
    redis_host: str = "localhost"
    redis_port: int = 6379

    # Providers
    openai_base_url: str = "https://api.openai.com/v1"
    openai_api_key: str | None = None

    ollama_base_url: str = "http://localhost:11434/v1"

    anthropic_base_url: str = "https://api.anthropic.com/v1"
    anthropic_api_key: str | None = None

    @property
    def database_url(self) -> str:
        return (
            f"postgresql+asyncpg://{self.postgres_user}:{self.postgres_password}"
            f"@{self.postgres_host}:{self.postgres_port}/{self.postgres_db}"
        )
settings = Settings()