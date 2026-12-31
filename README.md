# LLM API Gateway

[![CI](https://github.com/Abhiram014/llm-api-gateway/actions/workflows/ci.yml/badge.svg)](https://github.com/Abhiram014/llm-api-gateway/actions/workflows/ci.yml)

An OpenAI-compatible gateway that sits between applications and LLM providers (OpenAI, Anthropic, local Ollama models). It adds API-key auth, rate limiting, caching, automatic failover, smart model routing, streaming, and observability, so applications get one reliable endpoint instead of talking to each provider directly.

Any OpenAI SDK works by changing only `base_url`.

```python
from openai import OpenAI

client = OpenAI(base_url="http://localhost:8000/v1", api_key="gw_...")
reply = client.chat.completions.create(
    model="auto",  # or "llama3.2:1b", "gpt-4o-mini", "claude-3-5-haiku-latest", "mock"
    messages=[{"role": "user", "content": "What is a token bucket?"}],
)
```

## Measured results

All numbers come from my own runs on one laptop (a single uvicorn process, with the load generator on the same machine). Raw results: [`results/load_tests.jsonl`](results/load_tests.jsonl).

| What | Result |
|---|---|
| Gateway throughput (Mock model, 20 concurrent users) | **291 requests/s, p50 65 ms, p95 92 ms**, 100% success |
| Gateway work per request | **~3.4 ms**, under 1% of a real model call (~5.8 s for local Llama) |
| Exact cache on a local Llama model | throughput **0.3 → 98 requests/s**, p50 **5.8 s → 183 ms** |
| Provider killed in the middle of a load test | **100% of 1,606 requests succeeded** via fallback; without fallback, every request after the kill failed |
| Circuit breaker | once open, requests skip the dead provider: latency **~7.5 s → under 10 ms** |
| Semantic cache on 25 labelled look-alike pairs | **84% paraphrase hits, 0% false hits** (the similarity threshold alone gave 48% false hits) |
| Model router on 20 held-out prompts | **85% accuracy**, no easy prompt sent to the expensive model; **~50% lower API cost** than always using the strong model |

## Features

- **OpenAI-compatible API**: `POST /v1/chat/completions`, including `stream: true` (Server-Sent Events in OpenAI's chunk format).
- **Multiple providers** behind one interface: OpenAI, Anthropic (requests and responses translated both ways), Ollama (local models), and a Mock provider for tests.
- **API keys**: generated with `secrets`, shown once, stored only as SHA-256 hashes.
- **Rate limiting** per key, by requests and by LLM tokens per minute: two token buckets in Redis, updated atomically by a Lua script. Returns 429 with `Retry-After`.
- **Resilience**: retries with exponential backoff and jitter, fallback models, and a per-provider circuit breaker (opens after 5 failures, half-open probe after 30 s).
- **Caching**: an exact-match cache in Redis, and a semantic cache in Postgres + pgvector (cosine similarity on `nomic-embed-text` embeddings, HNSW index) with guards against negations and one-word flips.
- **Smart routing**: `"model": "auto"` scores each prompt with explainable rules and sends easy prompts to a cheap local model and hard ones to a stronger model. The choice and its reasons come back in `X-Router-*` headers.
- **Usage and cost logging**: every request is logged to Postgres with tokens, estimated cost and latency.
- **Observability**: Prometheus metrics at `/metrics`, a provisioned Grafana dashboard (traffic, p50/p95/p99 latency, errors, 429s, cache hit rate, fallbacks, circuit breaker state, tokens), `/health` (liveness) and `/ready` (readiness).
- **Engineering**: 75 tests, GitHub Actions CI (lint, format check, tests with Redis), ruff, and Docker Compose for everything.

## Architecture

```mermaid
flowchart LR
    Client["Client<br/>(any OpenAI SDK)"] --> Auth

    subgraph Gateway["Gateway (FastAPI)"]
        Auth["Auth<br/>hashed API keys"] --> Limit["Rate limiter<br/>requests + tokens"]
        Limit --> Router["Router<br/>model: auto"]
        Router --> Exact["Exact cache"]
        Exact -->|miss| Semantic["Semantic cache"]
        Semantic -->|miss| Resilience["Retries · fallback<br/>circuit breaker"]
    end

    Resilience --> Providers["OpenAI · Anthropic<br/>Ollama · Mock"]
    Auth -.-> PG[("Postgres<br/>keys · logs · pgvector")]
    Semantic -.-> PG
    Limit -.-> Redis[("Redis<br/>buckets · cache")]
    Exact -.-> Redis
    Prom["Prometheus"] -.->|scrapes /metrics| Gateway
    Prom --> Grafana["Grafana"]
```

A request passes through each stage in order. Cheap checks run first: an exact-cache hit never pays for an embedding or a model call. Redis failures fail open (requests continue without limits or caching), while a Postgres failure returns 503, because keys can't be checked.

## Dashboard

Flooding the gateway: 429s from the rate limiter appear alongside successful requests.

![Grafana dashboard during a flood](docs/images/dashboard-flood.png)

Killing the local model provider: fallbacks rise and the circuit breaker opens.

![Grafana dashboard during a provider outage](docs/images/dashboard-outage.png)

## Run it

Requirements: Docker, and [Ollama](https://ollama.com) for local models.

```bash
# 1. Local models
ollama pull llama3.2:1b
ollama pull nomic-embed-text

# 2. Settings
cp .env.example .env            # then set your own Postgres password

# 3. Start everything: gateway, Postgres, Redis, Prometheus, Grafana
docker compose --profile app up -d --build

# 4. Create an API key (shown once), then put it in .env as GATEWAY_API_KEY
docker compose exec gateway python -m scripts.create_api_key demo
```

Then:

- API docs: http://localhost:8000/docs
- Readiness: http://localhost:8000/ready
- Grafana: http://localhost:3000 (admin / admin), dashboard "LLM Gateway"
- Prometheus targets: http://localhost:9090/targets

### Try it

No Ollama? The `mock` model answers instantly, so you can try the gateway with only Docker:

```bash
curl http://localhost:8000/v1/chat/completions \
  -H "Authorization: Bearer $GATEWAY_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{"model": "mock", "messages": [{"role": "user", "content": "Hello!"}]}'
```

With `"model": "auto"`, the response headers show what the router chose and why:

```bash
curl -i http://localhost:8000/v1/chat/completions \
  -H "Authorization: Bearer $GATEWAY_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{"model": "auto", "messages": [{"role": "user", "content": "Write a Python function that checks if a number is prime."}]}'
```

```
HTTP/1.1 200 OK
x-router-model: gpt-4o-mini
x-router-difficulty: hard
x-router-reasons: code
...
```

On Windows PowerShell, use `python -m scripts.try_router` instead.

OpenAI and Anthropic are optional: set `OPENAI_API_KEY` or `ANTHROPIC_API_KEY` in `.env`. Without them, requests for those models fall back to the local model.

### Development

```bash
python -m venv .venv && .venv\Scripts\activate   # Windows; source .venv/bin/activate elsewhere
pip install -r requirements.txt
docker compose up -d                              # infrastructure only
python -m uvicorn app.main:app --reload --host 0.0.0.0
python -m pytest
```

### Scripts

| Script | What it shows |
|---|---|
| `python -m scripts.load_test --users 20 --seconds 30 --model mock --unique` | Throughput and exact p50/p95/p99 |
| `python -m scripts.outage_demo 8` | Fallback and circuit breaker (quit Ollama while it runs) |
| `python -m scripts.flood` | Rate limiting under a burst |
| `python -m scripts.try_router` | What `"model": "auto"` chose and why |
| `python -m scripts.eval_router` | Router accuracy and cost on labelled prompts |
| `python -m scripts.eval_semantic_cache` | Semantic cache hits and false hits on labelled pairs |
| `python -m scripts.try_streaming` | Streaming with the official OpenAI SDK |

## Design decisions

- **Rate limiting fails open, auth fails closed.** If Redis is down, requests continue without limits; if Postgres is down, the gateway returns 503 rather than accept keys it can't check.
- **Retries and fallback only before the first streamed chunk.** After that the 200 status is already sent, so a mid-stream failure becomes an error event in the stream.
- **The semantic cache is guarded, not just thresholded.** Embeddings scored "Cancel my order" vs "Don't cancel my order" higher than a real paraphrase, so a negation guard and a minimal-edit guard block look-alikes. Measured on labelled pairs, with a held-out set to avoid overfitting.
- **Explainable routing rules before a trained model.** Every decision lists its reasons, runs in microseconds, and needs no training data. Evaluated on held-out prompts the rules were never tuned on.
- **Fallback answers are never cached**, so a degraded answer isn't served after the provider recovers.
- **Metrics label paths by route template**, so unknown URLs can't create unlimited time series.

## What load testing found

- **Connection-pool exhaustion.** 30 concurrent requests deadlocked: auth held a database connection for the whole request while the semantic cache needed a second one. Fixed by releasing the auth connection right after the key lookup (not by enlarging the pool), with a regression test.
- **The semantic cache caps throughput on misses** at ~17 requests/s, because each miss makes two embedding calls that Ollama handles one at a time. Worth it in front of a multi-second model; a bottleneck in front of a fast one.

## Limitations and future work

- Semantic cache: embed once per miss (reuse the lookup embedding when saving), a time limit that skips the check when the embedding service is busy, and a separate embedding service.
- Router: keyword rules miss hard prompts that use unfamiliar words (3 of 10 held-out hard prompts); next step is a small trained classifier.
- Single process: metrics would need Prometheus multiprocess mode for several workers.
- Schema changes are applied at startup and by hand; production would use Alembic migrations.
- Not deployed to a cloud server yet; everything runs locally with Docker Compose.

## Project structure

```
app/
  main.py              # the chat endpoint: router → caches → providers, plus /health, /ready, /metrics
  auth.py              # API keys: generation, SHA-256 hashing, the Bearer-key check
  rate_limit.py        # per-key token buckets (requests and tokens per minute)
  router.py            # "model": "auto": explainable easy/hard scoring
  cache.py             # exact-match cache (Redis)
  semantic_cache.py    # semantic cache (pgvector) with negation and minimal-edit guards
  resilience.py        # retries with backoff and jitter, fallback models, circuit breakers
  circuit_breaker.py   # closed → open → half-open state machine
  streaming.py         # Server-Sent Events in OpenAI's chunk format
  providers/           # OpenAI, Anthropic, Ollama and Mock adapters behind one interface
  metrics.py           # Prometheus metrics and middleware
  health.py            # readiness checks for Postgres, Redis and Ollama
  usage_log.py, costs.py  # request logging with tokens, cost and latency
monitoring/            # Prometheus config and the provisioned Grafana dashboard
scripts/               # load test, outage demo, evaluations, demos
tests/                 # 75 tests (pytest)
results/               # raw load-test results behind the numbers above
```

## Tech stack

Python 3.14 · FastAPI · Pydantic · SQLAlchemy (async) · PostgreSQL + pgvector · Redis · httpx · Ollama · Prometheus · Grafana · Docker Compose · pytest · GitHub Actions · ruff
