import pytest


@pytest.fixture(autouse=True)
def no_request_logging(monkeypatch):
    """Tests shouldn't write rows into the real request_logs table."""

    async def skip_log(**fields):
        return None

    monkeypatch.setattr("app.main.save_request_log", skip_log)

@pytest.fixture(autouse=True)
def no_real_cache(monkeypatch):
    """Tests shouldn't read or write the real Redis cache."""

    async def always_miss(request):
        return None

    async def skip_save(request, response):
        return None

    monkeypatch.setattr("app.main.get_cached", always_miss)
    monkeypatch.setattr("app.main.save_to_cache", skip_save)

@pytest.fixture(autouse=True)
def no_real_semantic_cache(monkeypatch):
    """Tests shouldn't call Ollama for embeddings or touch the semantic_cache table."""

    async def always_miss(request):
        return None

    async def skip_save(request, response):
        return None

    monkeypatch.setattr("app.main.find_similar", always_miss)
    monkeypatch.setattr("app.main.save_semantic", skip_save)