"""Send a few "model": "auto" requests and show what the router chose and why."""

import os
import time

import httpx
from dotenv import load_dotenv

load_dotenv()

URL = "http://localhost:8000/v1/chat/completions"
HEADERS = {"Authorization": f"Bearer {os.environ['GATEWAY_API_KEY']}"}

PROMPTS = [
    "Hi! How are you?",
    "What is the capital of France?",
    "Write a Python function that checks if a number is prime.",
    "Compare SQLite and PostgreSQL for a small web app and recommend one.",
]

for prompt in PROMPTS:
    body = {"model": "auto", "messages": [{"role": "user", "content": prompt}]}
    start = time.perf_counter()
    response = httpx.post(URL, headers=HEADERS, json=body, timeout=120)
    elapsed_ms = (time.perf_counter() - start) * 1000

    print(prompt)
    print(
        f"  router chose: {response.headers.get('X-Router-Model')} "
        f"({response.headers.get('X-Router-Difficulty')}; "
        f"reasons: {response.headers.get('X-Router-Reasons')})"
    )
    answered_by = response.json().get("model") if response.status_code == 200 else None
    print(f"  status {response.status_code}, answered by: {answered_by}, {elapsed_ms:.0f} ms\n")
