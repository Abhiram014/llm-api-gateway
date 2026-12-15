from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_chat_completion_returns_openai_shape():
    response = client.post(
        "/v1/chat/completions",
        json={
            "model": "mock",
            "messages": [{"role": "user", "content": "Hello gateway!"}],
        },
    )

    assert response.status_code == 200

    body = response.json()
    assert body["object"] == "chat.completion"
    assert body["model"] == "mock"
    assert body["choices"][0]["message"]["role"] == "assistant"
    assert body["choices"][0]["message"]["content"] == "Mock response to: Hello gateway!"

    usage = body["usage"]
    assert usage["total_tokens"] == usage["prompt_tokens"] + usage["completion_tokens"]

def test_empty_messages_returns_422():
    response = client.post(
        "/v1/chat/completions",
        json={"model": "test-model", "messages": []},
    )

    assert response.status_code == 422

def test_unknown_model_returns_404():
    response = client.post(
        "/v1/chat/completions",
        json={"model": "banana-9000", "messages": [{"role": "user", "content": "Hi"}]},
    )

    assert response.status_code == 404
    assert "banana-9000" in response.json()["detail"]