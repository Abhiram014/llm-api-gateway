from fastapi import FastAPI

from app.config import settings
from app.providers.mock import MockProvider
from app.schemas import ChatCompletionRequest, ChatCompletionResponse

app = FastAPI(title=settings.app_name)

mock_provider = MockProvider()

@app.get("/health")
async def get_health():
    return {"status": "ok", "environment": settings.environment}


@app.post("/v1/chat/completions")
async def chat_completions(request: ChatCompletionRequest) -> ChatCompletionResponse:
    return await mock_provider.complete(request)