from openai import OpenAI

client = OpenAI(
    base_url="http://localhost:8000/v1",
    api_key="not-needed-yet",
)

response = client.chat.completions.create(
    model="test-model",
    messages=[{"role": "user", "content": "Hello from the official OpenAI library!"}],
)

print("Answer:", response.choices[0].message.content)
print("Tokens used:", response.usage.total_tokens)
print("Response ID:", response.id)