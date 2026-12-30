import os
import sys
import time

from dotenv import load_dotenv
from openai import OpenAI

load_dotenv()

client = OpenAI(base_url="http://localhost:8000/v1", api_key=os.environ["GATEWAY_API_KEY"])
model = sys.argv[1] if len(sys.argv) > 1 else "llama3.2:1b"

start = time.perf_counter()
first_token_at = None

stream = client.chat.completions.create(
    model=model,
    messages=[{"role": "user", "content": "Explain what a CPU does in three sentences."}],
    stream=True,
)

for chunk in stream:
    if not chunk.choices:
        continue
    piece = chunk.choices[0].delta.content or ""
    if piece and first_token_at is None:
        first_token_at = time.perf_counter()
    print(piece, end="", flush=True)

total = time.perf_counter() - start
print("\n")
if first_token_at:
    print(f"Time to first token: {(first_token_at - start) * 1000:.0f} ms")
print(f"Total time:          {total * 1000:.0f} ms")
