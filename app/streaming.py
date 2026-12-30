import asyncio
import json
import logging
import time

from fastapi import HTTPException
from fastapi.responses import StreamingResponse

from app.config import settings
from app.costs import calculate_cost
from app.metrics import TOKENS
from app.providers.base import ProviderError
from app.providers.mock import estimate_tokens
from app.rate_limit import record_token_usage
from app.resilience import open_stream
from app.schemas import ChatCompletionChunk, ChatCompletionRequest, Usage
from app.tables import ApiKey
from app.usage_log import save_request_log

logger = logging.getLogger(__name__)

# Keeps a reference to "finish logging" tasks started after a client disconnects,
# so Python doesn't garbage-collect them before they finish.
_pending_tasks: set[asyncio.Task] = set()


def sse(data: str) -> str:
    """Format one Server-Sent Event: a `data:` line followed by a blank line."""
    return f"data: {data}\n\n"


async def stream_chat(
    request: ChatCompletionRequest, api_key: ApiKey, started: float
) -> StreamingResponse:
    """Answer a `"stream": true` request with Server-Sent Events in OpenAI's chunk format."""
    try:
        first, rest = await open_stream(
            request,
            settings.fallback_models.get(request.model, []),
            max_attempts=settings.retry_max_attempts,
            base_delay=settings.retry_base_delay,
        )
    except ProviderError as error:
        # Nothing has been sent yet, so we can still return a normal 502.
        await save_request_log(
            api_key_id=api_key.id,
            requested_model=request.model,
            served_model=None,
            status_code=502,
            latency_ms=(time.perf_counter() - started) * 1000,
        )
        raise HTTPException(status_code=502, detail=str(error))

    first_chunk_ms = (time.perf_counter() - started) * 1000

    async def events():
        text_parts: list[str] = []
        usage: Usage | None = None
        status_code = 200

        def collect(chunk: ChatCompletionChunk) -> None:
            nonlocal usage
            if chunk.usage is not None:
                usage = chunk.usage
            for choice in chunk.choices:
                if choice.delta.content:
                    text_parts.append(choice.delta.content)

        def finish() -> dict:
            return dict(
                api_key=api_key,
                request=request,
                served_model=first.model,
                status_code=status_code,
                text="".join(text_parts),
                usage=usage,
                latency_ms=(time.perf_counter() - started) * 1000,
                first_chunk_ms=first_chunk_ms,
            )

        try:
            collect(first)
            yield sse(first.model_dump_json(exclude_none=True))
            async for chunk in rest:
                collect(chunk)
                yield sse(chunk.model_dump_json(exclude_none=True))
        except ProviderError as error:
            # The 200 status is already sent, so the only way to report this is in the stream.
            status_code = 502
            logger.warning("Stream broke mid-answer: %s", error)
            yield sse(json.dumps({"error": {"message": str(error), "type": "provider_error"}}))
        except (asyncio.CancelledError, GeneratorExit):
            # The app disconnected. Log what was sent so far, without blocking the shutdown.
            status_code = 499
            task = asyncio.create_task(_record_stream(**finish()))
            _pending_tasks.add(task)
            task.add_done_callback(_pending_tasks.discard)
            raise
        finally:
            await rest.aclose()

        yield sse("[DONE]")
        await _record_stream(**finish())

    return StreamingResponse(
        events(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


async def _record_stream(
    api_key: ApiKey,
    request: ChatCompletionRequest,
    served_model: str,
    status_code: int,
    text: str,
    usage: Usage | None,
    latency_ms: float,
    first_chunk_ms: float,
) -> None:
    """After a stream ends: charge tokens and log it. Uses real usage if the provider sent it."""
    if usage is None:
        prompt_tokens = sum(estimate_tokens(m.content) for m in request.messages)
        completion_tokens = estimate_tokens(text) if text else 0
        usage = Usage(
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            total_tokens=prompt_tokens + completion_tokens,
        )

    logger.info(
        "Stream finished: status %s, first chunk %.0f ms, total %.0f ms, %d tokens",
        status_code,
        first_chunk_ms,
        latency_ms,
        usage.total_tokens,
    )
    TOKENS.labels(model=served_model, kind="prompt").inc(usage.prompt_tokens)
    TOKENS.labels(model=served_model, kind="completion").inc(usage.completion_tokens)
    await record_token_usage(api_key, usage.total_tokens)
    await save_request_log(
        api_key_id=api_key.id,
        requested_model=request.model,
        served_model=served_model,
        status_code=status_code,
        cached=False,
        prompt_tokens=usage.prompt_tokens,
        completion_tokens=usage.completion_tokens,
        total_tokens=usage.total_tokens,
        cost_usd=calculate_cost(served_model, usage),
        latency_ms=latency_ms,
    )
