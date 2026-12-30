import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.rate_limit import enforce_token_limit
from app.tables import ApiKey


def fake_require_api_key() -> ApiKey:
    return ApiKey(name="test-key", key_prefix="gw_test", key_hash="x" * 64, is_active=True)


@pytest.fixture
def client(monkeypatch):
    async def no_op_record(api_key, tokens_used):
        return None

    monkeypatch.setattr("app.main.record_token_usage", no_op_record)
    app.dependency_overrides[enforce_token_limit] = fake_require_api_key
    yield TestClient(app)
    app.dependency_overrides.clear()


def test_chat_completion_returns_openai_shape(client):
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


def test_empty_messages_returns_422(client):
    response = client.post(
        "/v1/chat/completions",
        json={"model": "mock", "messages": []},
    )

    assert response.status_code == 422


def test_unknown_model_returns_404(client):
    response = client.post(
        "/v1/chat/completions",
        json={"model": "banana-9000", "messages": [{"role": "user", "content": "Hi"}]},
    )

    assert response.status_code == 404
    assert "banana-9000" in response.json()["detail"]
