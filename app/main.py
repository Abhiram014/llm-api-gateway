from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, HTTPException
from sqlalchemy import text

from app.auth import require_api_key
from app.config import settings
from app.db import engine
from app.providers.registry import get_provider
from app.schemas import ChatCompletionRequest, ChatCompletionResponse
from app.tables import ApiKey, Base


@asynccontextmanager
async def lifespan(app: FastAPI):
    async with engine.begin() as connection:
        await connection.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
        await connection.run_sync(Base.metadata.create_all)
    yield
    await engine.dispose()


app = FastAPI(title=settings.app_name, lifespan=lifespan)


@app.get("/health")
async def get_health():
    return {"status": "ok", "environment": settings.environment}


@app.post("/v1/chat/completions")
async def chat_completions(
    request: ChatCompletionRequest,
    api_key: ApiKey = Depends(require_api_key),
) -> ChatCompletionResponse:
    try:
        provider = get_provider(request.model)
    except ValueError as error:
        raise HTTPException(status_code=404, detail=str(error))

    return await provider.complete(request)