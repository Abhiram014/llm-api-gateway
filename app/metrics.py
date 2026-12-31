import time

from prometheus_client import CONTENT_TYPE_LATEST, Counter, Gauge, Histogram, generate_latest
from starlette.requests import Request
from starlette.responses import Response

REQUESTS = Counter(
    "gateway_http_requests_total", "HTTP requests, by path and status code", ["path", "status"]
)
LATENCY = Histogram(
    "gateway_http_request_duration_seconds",
    "Time to respond, by path",
    ["path"],
    buckets=(0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1, 2.5, 5, 10, 30, 60),
)
CACHE_HITS = Counter("gateway_cache_hits_total", "Requests answered from a cache", ["cache_type"])
FALLBACKS = Counter(
    "gateway_fallbacks_total",
    "Requests answered by a fallback model",
    ["requested_model", "served_model"],
)
TOKENS = Counter("gateway_tokens_total", "Tokens used, by model and kind", ["model", "kind"])
ROUTER_DECISIONS = Counter(
    "gateway_router_decisions_total", 'Models chosen for "model": "auto"', ["model", "difficulty"]
)
BREAKER_OPEN = Gauge(
    "gateway_circuit_breaker_open", "1 if the provider's circuit is open or half-open", ["provider"]
)


async def metrics_middleware(request: Request, call_next):
    """Count every request and time it, including ones refused by auth (401) or limits (429)."""
    start = time.perf_counter()
    response = await call_next(request)

    route = request.scope.get("route")
    path = route.path if route else "unmatched"
    REQUESTS.labels(path=path, status=str(response.status_code)).inc()
    LATENCY.labels(path=path).observe(time.perf_counter() - start)
    return response


def metrics_response() -> Response:
    """The /metrics page that Prometheus reads."""
    return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)
