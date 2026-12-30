import os

from dotenv import load_dotenv
from openai import OpenAI

load_dotenv()

client = OpenAI(
    base_url="http://localhost:8000/v1",
    api_key=os.environ["GATEWAY_API_KEY"],
)

response = client.chat.completions.create(
    model="mock",
    messages=[{"role": "user", "content": "Hello from the official OpenAI library!"}],
)

print("Answer:", response.choices[0].message.content)
print("Tokens used:", response.usage.total_tokens)
print("Response ID:", response.id)
