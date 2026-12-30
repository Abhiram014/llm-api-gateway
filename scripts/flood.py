import asyncio
import os
from collections import Counter

import httpx
from dotenv import load_dotenv

load_dotenv()

URL = "http://localhost:8000/v1/chat/completions"
HEADERS = {"Authorization": f"Bearer {os.environ['GATEWAY_API_KEY']}"}
BODY = {"model": "mock", "messages": [{"role": "user", "content": "Hi"}]}


async def main(total: int = 30):
    async with httpx.AsyncClient(timeout=30) as client:
        tasks = [client.post(URL, headers=HEADERS, json=BODY) for _ in range(total)]
        responses = await asyncio.gather(*tasks)

    counts = Counter(response.status_code for response in responses)
    print(f"Sent {total} requests at once:")
    for code, count in sorted(counts.items()):
        print(f"  {code}: {count}")


asyncio.run(main())
