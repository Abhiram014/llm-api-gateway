import time
from contextlib import asynccontextmanager

from fastapi import BackgroundTasks, Depends, FastAPI, HTTPException, Response
from fastapi.responses import JSONResponse
from sqlalchemy import text

from app.cache import get_cached, is_cacheable, save_to_cache
from app.config import settings
from app.costs import calculate_cost
from app.db import engine
from app.health import readiness
from app.metrics import (
    CACHE_HITS,
    FALLBACKS,
    ROUTER_DECISIONS,
    TOKENS,
    metrics_middleware,
    metrics_response,
)
from app.providers.base import ProviderError
from app.providers.registry import get_provider
from app.rate_limit import enforce_token_limit, record_token_usage
from app.resilience import complete_with_fallback
from app.router import route
from app.schemas import ChatCompletionRequest, ChatCompletionResponse
from app.semantic_cache import SCHEMA_STATEMENTS, find_similar, save_semantic
from app.streaming import stream_chat
from app.tables import ApiKey, Base
from app.usage_log import save_request_log


@asynccontextmanager
async def lifespan(app: FastAPI):
    async with engine.begin() as connection:
        await connection.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
        await connection.run_sync(Base.metadata.create_all)
        for statement in SCHEMA_STATEMENTS:
            await connection.execute(text(statement))
    yield
    await engine.dispose()


app = FastAPI(title=settings.app_name, lifespan=lifespan)
app.middleware("http")(metrics_middleware)


@app.get("/metrics")
async def get_metrics():
    """Live counters for Prometheus to collect."""
    return metrics_response()


@app.get("/health")
async def get_health():
    return {"status": "ok", "environment": settings.environment}


@app.get("/ready")
async def get_ready():
    """Readiness: can the gateway serve requests right now? (503 if Postgres is down.)"""
    body, status_code = await readiness()
    return JSONResponse(body, status_code=status_code)


@app.post("/v1/chat/completions")
async def chat_completions(
    request: ChatCompletionRequest,
    background_tasks: BackgroundTasks,
    http_response: Response,
    api_key: ApiKey = Depends(enforce_token_limit),
) -> ChatCompletionResponse:
    started = time.perf_counter()

    # "auto": the router picks the real model first, so caching, fallback and logging all
    # work with that model. The headers tell the client what was chosen and why.
    router_headers = {}
    if request.model == "auto":
        decision = route(request)
        request = request.model_copy(update={"model": decision.model})
        ROUTER_DECISIONS.labels(model=decision.model, difficulty=decision.difficulty).inc()
        router_headers = {
            "X-Router-Model": decision.model,
            "X-Router-Difficulty": decision.difficulty,
            "X-Router-Reasons": ", ".join(decision.reasons) or "none",
        }
        http_response.headers.update(router_headers)

    try:
        get_provider(request.model)
    except ValueError as error:
        raise HTTPException(status_code=404, detail=str(error))

    if request.stream:
        # Streams skip both caches: they are answered live, word by word.
        streaming_response = await stream_chat(request, api_key, started)
        streaming_response.headers.update(router_headers)
        return streaming_response

    use_cache = settings.cache_enabled and is_cacheable(request)

    def log_cache_hit(cached_response, cache_type, similarity=None):
        CACHE_HITS.labels(cache_type=cache_type).inc()
        background_tasks.add_task(
            save_request_log,
            api_key_id=api_key.id,
            requested_model=request.model,
            served_model=cached_response.model,
            status_code=200,
            cached=True,
            cache_type=cache_type,
            cache_similarity=similarity,
            prompt_tokens=cached_response.usage.prompt_tokens,
            completion_tokens=cached_response.usage.completion_tokens,
            total_tokens=cached_response.usage.total_tokens,
            cost_usd=0.0,
            latency_ms=(time.perf_counter() - started) * 1000,
        )

    if use_cache:
        cached = await get_cached(request)
        if cached is not None:
            log_cache_hit(cached, "exact")
            return cached

        if settings.semantic_cache_enabled:
            hit = await find_similar(request)
            if hit is not None:
                log_cache_hit(hit.response, "semantic", hit.similarity)
                return hit.response

    try:
        response = await complete_with_fallback(
            request,
            settings.fallback_models.get(request.model, []),
            max_attempts=settings.retry_max_attempts,
            base_delay=settings.retry_base_delay,
        )
    except ProviderError as error:
        await save_request_log(
            api_key_id=api_key.id,
            requested_model=request.model,
            served_model=None,
            status_code=502,
            latency_ms=(time.perf_counter() - started) * 1000,
        )
        raise HTTPException(status_code=502, detail=str(error))

    latency_ms = (time.perf_counter() - started) * 1000
    await record_token_usage(api_key, response.usage.total_tokens)

    if use_cache and response.model == request.model:
        background_tasks.add_task(save_to_cache, request, response)
        if settings.semantic_cache_enabled:
            background_tasks.add_task(save_semantic, request, response)

    if response.model != request.model:
        FALLBACKS.labels(requested_model=request.model, served_model=response.model).inc()
    TOKENS.labels(model=response.model, kind="prompt").inc(response.usage.prompt_tokens)
    TOKENS.labels(model=response.model, kind="completion").inc(response.usage.completion_tokens)

    background_tasks.add_task(
        save_request_log,
        api_key_id=api_key.id,
        requested_model=request.model,
        served_model=response.model,
        status_code=200,
        cached=False,
        prompt_tokens=response.usage.prompt_tokens,
        completion_tokens=response.usage.completion_tokens,
        total_tokens=response.usage.total_tokens,
        cost_usd=calculate_cost(response.model, response.usage),
        latency_ms=latency_ms,
    )
    return response
