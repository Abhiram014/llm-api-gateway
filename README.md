# LLM API Gateway

[![CI](https://github.com/Abhiram014/llm-api-gateway/actions/workflows/ci.yml/badge.svg)](https://github.com/Abhiram014/llm-api-gateway/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/Python-3.14-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-009688?logo=fastapi&logoColor=white)
![Docker](https://img.shields.io/badge/Docker-Compose-2496ED?logo=docker&logoColor=white)

**One front door for AI models.** Apps send all their AI requests here, and the gateway handles security, cost control, speed, and keeping things running when a model breaks. It speaks OpenAI's API format, so any OpenAI SDK works by changing one line, and it can send requests to OpenAI, Anthropic (Claude) or local models (Ollama) behind the scenes.

```python
from openai import OpenAI

client = OpenAI(base_url="http://localhost:8000/v1", api_key="gw_...")  # the only change
reply = client.chat.completions.create(
    model="auto",  # or "llama3.2:1b", "gpt-4o-mini", "claude-3-5-haiku-latest", "mock"
    messages=[{"role": "user", "content": "What is a token bucket?"}],
)
```

## Contents

[Problem](#the-problem-it-solves) · [Architecture](#architecture) · [Results](#results) · [Features](#features) · [See it working](#see-it-working) · [Quick start](#quick-start) · [Request flow](#how-a-request-flows) · [Failures](#staying-up-when-things-break) · [What testing found](#what-testing-found) · [Design decisions](#design-decisions) · [Project structure](#project-structure) · [Limitations](#limitations-and-future-work) · [Tech stack](#tech-stack)

## The problem it solves

| Without a gateway | With this gateway |
|---|---|
| Every app talks to each AI provider separately | Every app uses one endpoint, in one format |
| If a provider goes down, the app breaks | It retries, then switches to a backup model |
| Repeated questions cost money every time | Repeated (and reworded) questions come from a cache, instantly |
| One user can use up the whole budget | Each API key has request and token limits |
| Every request goes to the expensive model | `"model": "auto"` sends easy questions to a cheap model |
| No idea what is used, spent, or failing | Every request's cost is logged and shown on a live dashboard |

## Architecture

![Architecture diagram](docs/images/architecture.png)

Each request passes through six stages in order, cheapest first: an exact cache hit never pays for an embedding or a model call. Redis holds the rate-limit buckets and the exact cache; Postgres holds API keys, request logs and the semantic cache's vectors. Prometheus collects metrics and Grafana shows them.

## Results

All measured by me, on one laptop. Raw data: [`results/load_tests.jsonl`](results/load_tests.jsonl).

- **Kept answering 100% of requests when the AI model crashed** mid-test (1,606 of 1,606); without the fallback, every request after the crash failed.
- **Handles ~290 requests per second** at 65 ms median latency; the gateway's own work is ~3 ms per request, under 1% of a real model call.
- **Repeated questions served ~330× faster** from the cache on a local Llama model (0.3 → 98 requests/s).
- **Smart routing cuts API cost ~50%**, with 85% routing accuracy on prompts it was never tuned on.
- **The semantic cache catches 84% of reworded questions with 0 wrong answers** on labelled look-alike pairs (the similarity score alone gave 48% wrong answers).

| Test | Users | Requests/s | p50 | p95 | Success |
|---|---|---|---|---|---|
| Mock model, caches off (gateway overhead) | 20 | 291 | 65 ms | 92 ms | 100% |
| Mock model, exact cache hits | 20 | 290 | 66 ms | 92 ms | 100% |
| Mock model, semantic-cache misses | 20 | 17 | 1,153 ms | 1,335 ms | 100% |
| Llama 3.2 1B, caches off | 4 | 0.3 | 5,834 ms | 32,398 ms | 100% |
| Llama 3.2 1B, exact cache hits | 20 | 98 | 183 ms | 359 ms | 100% |
| Ollama killed mid-run, with fallback | 4 | 27 | 47 ms | 83 ms | 100% |
| Ollama killed mid-run, no fallback | 4 | — | — | — | 0.15% |

Setup: a single uvicorn process on a Windows laptop, with the load generator on the same machine (they compete for CPU). p50 = half of requests were faster; p95 = 95% were faster. With 20 users, most of the 65 ms is waiting in line: 20 users ÷ 291 requests/s ≈ 69 ms (Little's law). The cost figure assumes 300-token answers and counts the local model as $0 in API cost.

## Features

| Feature | What it means | Example |
|---|---|---|
| OpenAI-compatible API | Works with existing OpenAI tools and SDKs | Change `base_url`, nothing else |
| Multiple providers | One format in, translated for each provider | Ask for `claude-3-5-haiku-latest` in OpenAI's format |
| Streaming | Answers arrive word by word (Server-Sent Events) | `stream: true`, as with OpenAI |
| API keys | Only known apps can use it; keys are stored only as SHA-256 hashes | A missing or revoked key gets 401 |
| Rate limiting | Limits per key on requests and tokens per minute (Redis token buckets, updated atomically by a Lua script) | The 21st request in a minute gets 429 with `Retry-After` |
| Retries and fallback | Failed calls retry with backoff, then a backup model answers | Llama down → Mock answers |
| Circuit breaker | Stops calling a provider that keeps failing, tests it again later | After 5 failures, skip it for 30 s |
| Exact cache | Identical questions are answered from Redis | Same question twice → the second takes ~1 ms of work |
| Semantic cache | Reworded questions are answered from pgvector, with guards against look-alikes | "Explain Redis" matches "What is Redis?", "Don't cancel" never matches "Cancel" |
| Smart router | `"model": "auto"` picks a cheap or strong model and explains why in headers | Code question → `X-Router-Reasons: code` |
| Usage and cost logs | Tokens, cost and latency of every request in Postgres | Spend per key, errors per model |
| Monitoring | Prometheus metrics, a Grafana dashboard, `/health` and `/ready` | p95 latency, cache hit rate, breaker state |
| Engineering | 75 tests, CI on every push (lint, format, tests with Redis), Docker Compose | One command runs everything |

## See it working

Flooding the gateway: the rate limiter answers 429 alongside the successful requests.

![Grafana dashboard during a flood](docs/images/dashboard-flood.png)

Killing the local model mid-traffic: fallbacks rise and the circuit breaker opens.

![Grafana dashboard during a provider outage](docs/images/dashboard-outage.png)

## Quick start

You need Docker, and [Ollama](https://ollama.com) for local models.

```bash
ollama pull llama3.2:1b && ollama pull nomic-embed-text     # local models
cp .env.example .env                                        # then set your own Postgres password
docker compose --profile app up -d --build                  # gateway, Postgres, Redis, Prometheus, Grafana
docker compose exec gateway python -m scripts.create_api_key demo   # shown once: put it in .env as GATEWAY_API_KEY
```

Then open the API docs at http://localhost:8000/docs, readiness at http://localhost:8000/ready, Grafana at http://localhost:3000 (admin / admin, dashboard "LLM Gateway") and Prometheus at http://localhost:9090/targets. OpenAI and Anthropic are optional: set `OPENAI_API_KEY` or `ANTHROPIC_API_KEY` in `.env`; without them, those requests fall back to the local model.

**Try it.** The `mock` model needs no Ollama. With `"model": "auto"`, the response headers show what the router chose and why:

```bash
curl -i http://localhost:8000/v1/chat/completions \
  -H "Authorization: Bearer $GATEWAY_API_KEY" -H "Content-Type: application/json" \
  -d '{"model": "auto", "messages": [{"role": "user", "content": "Write a Python function that checks if a number is prime."}]}'
```
```
HTTP/1.1 200 OK
x-router-model: gpt-4o-mini
x-router-difficulty: hard
x-router-reasons: code
```

On Windows PowerShell, run `python -m scripts.try_router` instead.

**Develop locally:**

```bash
python -m venv .venv && .venv\Scripts\activate    # Windows; source .venv/bin/activate elsewhere
pip install -r requirements.txt
docker compose up -d                               # infrastructure only
python -m uvicorn app.main:app --reload --host 0.0.0.0
python -m pytest
```

## How a request flows

![Request flow diagram](docs/images/request-flow.png)

The key is checked first, then the limits. `"auto"` is turned into a real model before anything else, so caching, fallback and logging all work with that model. Then the cheap checks: the exact cache, then the semantic cache (cosine similarity ≥ 0.82 on `nomic-embed-text` embeddings with an HNSW index, plus a negation guard and a minimal-edit guard). Only on a miss is a model called. Answers are saved to both caches and logged in the background, so the user doesn't wait.

## Staying up when things break

![Circuit breaker diagram](docs/images/circuit-breaker.png)

- **A model fails:** up to 3 attempts with exponential backoff and jitter, then the next fallback model (for example `gpt-4o-mini` → `llama3.2:1b` → `mock`). The response's `model` field shows who really answered.
- **A model keeps failing:** its circuit breaker opens after 5 failures, so requests skip it instantly instead of waiting (~7.5 s → under 10 ms). After 30 s, one test request checks whether it's back.
- **Redis is down:** the rate limiter and exact cache are skipped (fail open), so requests still work; `/ready` reports "degraded".
- **Postgres is down:** requests get 503, because keys can't be checked (fail closed); `/ready` reports "not ready".
- **A stream breaks midway:** retries and fallback only happen before the first chunk, because the 200 status is already sent; afterwards the failure becomes an error event inside the stream.

## What testing found

- **A deadlock under load.** 30 requests at once all timed out: auth held a database connection for the whole request while the semantic cache waited for a second one, so the 15-connection pool ran dry. Fixed by giving the auth connection back right after the key lookup, not by enlarging the pool, with a regression test.
- **The semantic cache is the bottleneck on misses.** It caps throughput at ~17 requests/s, because each miss makes two embedding calls that Ollama handles one at a time. Worth it in front of a multi-second model, a slowdown in front of a fast one.
- **Embeddings miss one-word flips.** "Cancel my order" vs "Don't cancel my order" scored higher than a real paraphrase, so a threshold alone served wrong answers to about half the look-alikes; the guards brought that to zero, checked on held-out pairs.
- **The router looked perfect on the prompts it was written on (40/40)** but scored 17/20 on held-out prompts: keyword rules miss hard prompts with unfamiliar words.

## Design decisions

- **Fail open for limits, fail closed for auth:** availability matters more than strict limits, but unknown keys must never get in.
- **Cheapest check first:** exact cache, then semantic cache, then the model.
- **Fallback answers are never cached**, so a degraded answer isn't served after the provider recovers.
- **Explainable routing rules before a trained model:** every decision lists its reasons, runs in microseconds, and needs no training data.
- **Measured on labelled data with held-out sets** (semantic cache, router), so the numbers aren't tuned to the test.
- **Metrics label paths by route template**, so random URLs can't create unlimited time series.
- **Secrets are never baked into the Docker image:** `.env` is passed at runtime.

## Project structure

```
app/
  main.py              # chat endpoint: router → caches → providers; /health, /ready, /metrics
  auth.py              # API keys: generation, hashing, the Bearer-key check
  rate_limit.py        # per-key token buckets (requests and tokens per minute)
  router.py            # "model": "auto": explainable easy/hard scoring
  cache.py             # exact-match cache (Redis)
  semantic_cache.py    # semantic cache (pgvector) with look-alike guards
  resilience.py        # retries, fallback models, circuit breakers
  circuit_breaker.py   # closed → open → half-open state machine
  streaming.py         # Server-Sent Events in OpenAI's chunk format
  providers/           # OpenAI, Anthropic, Ollama and Mock adapters
  metrics.py           # Prometheus metrics and middleware
  health.py            # readiness checks for Postgres, Redis and Ollama
  usage_log.py, costs.py  # request logging with tokens, cost and latency
monitoring/            # Prometheus config and the Grafana dashboard
docs/                  # diagrams (images and Mermaid sources) and screenshots
scripts/               # load test, outage demo, evaluations, demos
tests/                 # 75 tests (pytest)
results/               # raw load-test results
```

| Script | What it shows |
|---|---|
| `python -m scripts.load_test --users 20 --seconds 30 --model mock --unique` | Throughput and exact p50/p95/p99 |
| `python -m scripts.outage_demo 8` | Fallback and circuit breaker (quit Ollama while it runs) |
| `python -m scripts.flood` | Rate limiting under a burst |
| `python -m scripts.try_router` | What `"model": "auto"` chose and why |
| `python -m scripts.eval_router` | Router accuracy and cost on labelled prompts |
| `python -m scripts.eval_semantic_cache` | Semantic cache hits and wrong answers on labelled pairs |
| `python -m scripts.try_streaming` | Streaming with the official OpenAI SDK |

## Limitations and future work

- **Semantic cache:** embed once per miss (reuse the lookup embedding when saving), skip the check when the embedding service is busy, and move embeddings to a separate service.
- **Router:** 3 of 10 held-out hard prompts were sent to the cheap model; next step is a small trained classifier.
- **Anthropic adapter:** tested against mocked responses, not the live API.
- **Scaling:** one process today; several workers would need Prometheus multiprocess mode.
- **Operations:** schema changes by hand instead of Alembic migrations; not deployed to a cloud server yet.

## Tech stack

Python 3.14 · FastAPI · Pydantic · SQLAlchemy (async) · PostgreSQL + pgvector · Redis · httpx · Ollama · Prometheus · Grafana · Docker Compose · pytest · GitHub Actions · ruff
