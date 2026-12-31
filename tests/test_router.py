import pytest
from fastapi.testclient import TestClient

from app.config import settings
from app.main import app
from app.rate_limit import enforce_token_limit
from app.router import classify, route
from app.schemas import ChatCompletionRequest
from app.tables import ApiKey
from scripts.router_prompts import MAIN


def test_simple_question_is_easy():
    difficulty, _, reasons = classify("What is the capital of Japan?")
    assert difficulty == "easy"
    assert reasons == []


def test_code_request_is_hard_and_says_why():
    difficulty, _, reasons = classify("Write a Python function that reverses a list.")
    assert difficulty == "hard"
    assert "code" in reasons


def test_short_proof_is_hard():
    difficulty, _, _ = classify("Prove that the square root of 2 is irrational.")
    assert difficulty == "hard"


def test_explain_like_im_five_stays_easy():
    difficulty, _, _ = classify("Explain like I'm 5 what a cloud is.")
    assert difficulty == "easy"


def test_route_picks_models_from_settings():
    easy = ChatCompletionRequest(model="auto", messages=[{"role": "user", "content": "Hi!"}])
    hard = ChatCompletionRequest(
        model="auto", messages=[{"role": "user", "content": "Compare Redis and Memcached."}]
    )

    assert route(easy).model == "llama3.2:1b"
    assert route(hard).model == "gpt-4o-mini"


def test_router_gets_at_least_90_percent_of_the_main_set_right():
    correct = sum(classify(prompt)[0] == label for prompt, label in MAIN)
    assert correct / len(MAIN) >= 0.9


@pytest.fixture
def client(monkeypatch):
    """A client whose "auto" requests are answered by Mock, so no real model is needed."""

    async def no_op_record(api_key, tokens_used):
        return None

    def fake_api_key() -> ApiKey:
        return ApiKey(name="test-key", key_prefix="gw_test", key_hash="x" * 64, is_active=True)

    monkeypatch.setattr("app.main.record_token_usage", no_op_record)
    monkeypatch.setattr(settings, "router_easy_model", "mock")
    monkeypatch.setattr(settings, "router_hard_model", "mock")
    app.dependency_overrides[enforce_token_limit] = fake_api_key
    yield TestClient(app)
    app.dependency_overrides.clear()


def ask_auto(client, content, stream=False):
    return client.post(
        "/v1/chat/completions",
        json={
            "model": "auto",
            "messages": [{"role": "user", "content": content}],
            "stream": stream,
        },
    )


def test_auto_easy_prompt_reports_its_choice(client):
    response = ask_auto(client, "What is the capital of Japan?")

    assert response.status_code == 200
    assert response.json()["model"] == "mock"
    assert response.headers["X-Router-Model"] == "mock"
    assert response.headers["X-Router-Difficulty"] == "easy"
    assert response.headers["X-Router-Reasons"] == "none"


def test_auto_hard_prompt_reports_why(client):
    response = ask_auto(client, "Write a Python function that reverses a list.")

    assert response.status_code == 200
    assert response.headers["X-Router-Difficulty"] == "hard"
    assert "code" in response.headers["X-Router-Reasons"]


def test_auto_works_with_streaming(client):
    response = ask_auto(client, "Hi!", stream=True)

    assert response.status_code == 200
    assert response.headers["X-Router-Model"] == "mock"
    assert "data: [DONE]" in response.text


def test_normal_model_has_no_router_headers(client):
    response = client.post(
        "/v1/chat/completions",
        json={"model": "mock", "messages": [{"role": "user", "content": "Hi"}]},
    )

    assert response.status_code == 200
    assert "X-Router-Model" not in response.headers
