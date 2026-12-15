from fastapi import FastAPI, HTTPException

from app.config import settings
from app.providers.registry import get_provider
from app.schemas import ChatCompletionRequest, ChatCompletionResponse

app = FastAPI(title=settings.app_name)


@app.get("/health")
async def get_health():
    return {"status": "ok", "environment": settings.environment}


@app.post("/v1/chat/completions")
async def chat_completions(request: ChatCompletionRequest) -> ChatCompletionResponse:
    try:
        provider = get_provider(request.model)
    except ValueError as error:
        raise HTTPException(status_code=404, detail=str(error))

    return await provider.complete(request)