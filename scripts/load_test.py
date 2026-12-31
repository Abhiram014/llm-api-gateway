"""Load test: N simulated users send requests nonstop for a fixed time, then report the numbers.

Examples:
  python -m scripts.load_test --users 20 --seconds 30 --model mock --unique
  python -m scripts.load_test --users 20 --seconds 30 --model mock
"""

import argparse
import asyncio
import json
import math
import os
import time
import uuid
from collections import Counter
from pathlib import Path

import httpx
from dotenv import load_dotenv

load_dotenv()

URL = "http://localhost:8000/v1/chat/completions"
HEADERS = {"Authorization": f"Bearer {os.environ['GATEWAY_API_KEY']}"}
RESULTS_FILE = Path("results/load_tests.jsonl")


def percentile(sorted_values: list[float], p: float) -> float:
    """The value that p% of requests were at or below (nearest-rank method)."""
    if not sorted_values:
        return 0.0
    rank = math.ceil(p / 100 * len(sorted_values))
    return sorted_values[max(rank - 1, 0)]


async def one_user(client, model, unique, stop_at, results):
    """One simulated user: send a request, wait for the answer, repeat until time is up."""
    while time.perf_counter() < stop_at:
        question = f"Load test question {uuid.uuid4().hex}" if unique else "What is a load test?"
        body = {"model": model, "messages": [{"role": "user", "content": question}]}

        start = time.perf_counter()
        try:
            response = await client.post(URL, headers=HEADERS, json=body)
            status = response.status_code
            served_by = response.json()["model"] if status == 200 else None
        except httpx.HTTPError as error:
            status = type(error).__name__  # e.g. ReadTimeout: the request never got an answer
            served_by = None
        elapsed_ms = (time.perf_counter() - start) * 1000

        if results is not None:  # None during warm-up: run it, but don't count it
            results.append((status, elapsed_ms, served_by))


async def run_phase(client, args, seconds, results):
    stop_at = time.perf_counter() + seconds
    users = [one_user(client, args.model, args.unique, stop_at, results) for _ in range(args.users)]
    await asyncio.gather(*users)


async def main(args):
    limits = httpx.Limits(max_connections=args.users)
    async with httpx.AsyncClient(timeout=60, limits=limits) as client:
        print(f"Warming up for {args.warmup} s...")
        await run_phase(client, args, args.warmup, results=None)

        print(f"Running {args.users} users for {args.seconds} s...")
        results = []
        started = time.perf_counter()
        await run_phase(client, args, args.seconds, results)
        duration = time.perf_counter() - started

    statuses = Counter(status for status, _, _ in results)
    served = Counter(who for status, _, who in results if status == 200)
    ok_times = sorted(ms for status, ms, _ in results if status == 200)
    total = len(results)
    success_rate = 100 * statuses[200] / total if total else 0.0

    summary = {
        "label": args.label,
        "model": args.model,
        "unique_prompts": args.unique,
        "users": args.users,
        "seconds": round(duration, 1),
        "requests": total,
        "requests_per_second": round(total / duration, 1),
        "success_rate_percent": round(success_rate, 2),
        "statuses": {str(code): count for code, count in statuses.items()},
        "answered_by": dict(served),
        "latency_ms": {
            "p50": round(percentile(ok_times, 50), 1),
            "p95": round(percentile(ok_times, 95), 1),
            "p99": round(percentile(ok_times, 99), 1),
            "max": round(ok_times[-1], 1) if ok_times else 0.0,
        },
    }

    print(json.dumps(summary, indent=2))

    RESULTS_FILE.parent.mkdir(exist_ok=True)
    with RESULTS_FILE.open("a") as file:
        file.write(json.dumps(summary) + "\n")
    print(f"Saved to {RESULTS_FILE}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Load-test the gateway.")
    parser.add_argument("--users", type=int, default=20, help="simulated users at once")
    parser.add_argument("--seconds", type=int, default=30, help="how long to measure")
    parser.add_argument("--warmup", type=int, default=3, help="seconds to run first, not counted")
    parser.add_argument("--model", default="mock")
    parser.add_argument("--unique", action="store_true", help="a different question every time")
    parser.add_argument("--label", default="", help="a name for this run, saved with the results")
    asyncio.run(main(parser.parse_args()))
