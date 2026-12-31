import asyncio
import os
import sys
import time

import httpx
from dotenv import load_dotenv

load_dotenv()

URL = "http://localhost:8000/v1/chat/completions"
HEADERS = {"Authorization": f"Bearer {os.environ['GATEWAY_API_KEY']}"}
BODY = {"model": "llama3.2:1b", "messages": [{"role": "user", "content": "Say hi in three words."}]}


async def main(total: int):
    async with httpx.AsyncClient(timeout=120) as client:
        for i in range(1, total + 1):
            start = time.perf_counter()
            response = await client.post(URL, headers=HEADERS, json=BODY)
            elapsed_ms = (time.perf_counter() - start) * 1000

            if response.status_code == 200:
                who = response.json()["model"]
            else:
                try:
                    who = response.json()["detail"]
                except ValueError:
                    who = response.text[:40]
            print(
                f"Request {i}: {response.status_code}  answered by: {who:<14} {elapsed_ms:6.0f} ms"
            )


asyncio.run(main(int(sys.argv[1]) if len(sys.argv) > 1 else 8))
