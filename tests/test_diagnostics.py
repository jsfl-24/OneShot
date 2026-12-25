import json

import httpx

from oneshot.ai import llm
from oneshot.config import settings
from oneshot.rag.store import KnowledgePoint, open_store, point_uuid


def test_diagnostics_checks_local_models_and_index(client, monkeypatch):
    dim = settings.EMBEDDING_DIMENSION
    store = open_store()
    try:
        store.ensure_collection(dim)
        store.upsert_points([KnowledgePoint("test", point_uuid("test"), [1.0] * dim, {})])
    finally:
        store.close()

    async_client = httpx.AsyncClient

    def service(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/v1/models":
            assert request.method == "GET"
            return httpx.Response(200, json={"model": settings.LITERT_LLM_MODEL})
        assert request.url.path == "/v1/embeddings"
        assert json.loads(request.content)["input"] == "OneShot readiness check"
        return httpx.Response(200, json={
            "model": settings.LITERT_EMBEDDING_MODEL, "dimension": dim, "embedding": [1.0] * dim,
        })

    monkeypatch.setattr(llm.httpx, "AsyncClient", lambda **options: async_client(
        transport=httpx.MockTransport(service), **options
    ))
    result = client.get("/diagnostics")
    assert result.status_code == 200
    assert [(row["id"], row["status"]) for row in result.json()["services"]] == [
        ("llm", "ready"), ("embedding", "ready"), ("knowledge", "ready"),
    ]


def test_diagnostics_reports_independent_failures_without_creating_index(client, monkeypatch):
    async_client = httpx.AsyncClient

    def service(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/v1/models":
            return httpx.Response(503, json={"detail": "model is not loaded"})
        return httpx.Response(200, json={
            "model": settings.LITERT_EMBEDDING_MODEL, "dimension": 1, "embedding": [1.0],
        })

    monkeypatch.setattr(llm.httpx, "AsyncClient", lambda **options: async_client(
        transport=httpx.MockTransport(service), **options
    ))
    result = client.get("/diagnostics")
    assert result.status_code == 200
    assert [row["status"] for row in result.json()["services"]] == ["unavailable"] * 3
    assert not settings.RAG_QDRANT_PATH.exists()
    assert client.get("/health").json()["status"] == "ok"
