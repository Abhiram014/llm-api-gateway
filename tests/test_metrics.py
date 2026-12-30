from fastapi.testclient import TestClient
from prometheus_client import REGISTRY

from app.main import app

client = TestClient(app)
CHAT_BODY = {"model": "mock", "messages": [{"role": "user", "content": "Hi"}]}


def value(name, labels):
    return REGISTRY.get_sample_value(name, labels) or 0.0


def test_metrics_page_is_served():
    response = client.get("/metrics")

    assert response.status_code == 200
    assert "gateway_http_requests_total" in response.text


def test_requests_are_counted_by_route_and_status():
    labels = {"path": "/health", "status": "200"}
    before = value("gateway_http_requests_total", labels)

    client.get("/health")

    assert value("gateway_http_requests_total", labels) == before + 1


def test_refused_requests_are_counted_too():
    labels = {"path": "/v1/chat/completions", "status": "401"}
    before = value("gateway_http_requests_total", labels)

    client.post("/v1/chat/completions", json=CHAT_BODY)

    assert value("gateway_http_requests_total", labels) == before + 1


def test_unknown_urls_share_one_label():
    labels = {"path": "unmatched", "status": "404"}
    before = value("gateway_http_requests_total", labels)

    client.get("/some/random/url-123")

    assert value("gateway_http_requests_total", labels) == before + 1
