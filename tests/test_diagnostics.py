import json

import httpx
import pytest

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
    assert "its model is not ready" in result.json()["services"][0]["detail"]
    assert "unexpected embedding size" in result.json()["services"][1]["detail"]
    assert not settings.RAG_QDRANT_PATH.exists()
    assert client.get("/health").json()["status"] == "ok"


@pytest.mark.parametrize(
    ("issue", "llm_detail", "embedding_detail"),
    [
        ("missing_files", "Check MODEL_PATH", "Check EMBEDDING_MODEL_PATH and TOKENIZER_PATH"),
        ("invalid_config", "configuration is invalid", "configuration is invalid"),
        ("load_failed", "could not be loaded", "could not be loaded"),
        ("unrecognized", "its model is not ready", "its model is not ready"),
    ],
)
def test_model_readiness_uses_safe_details(client, monkeypatch, issue, llm_detail, embedding_detail):
    async_client = httpx.AsyncClient

    def service(_request):
        return httpx.Response(
            503,
            json={"detail": "private file path"},
            headers={"X-OneShot-Model-Issue": issue},
        )

    monkeypatch.setattr(llm.httpx, "AsyncClient", lambda **options: async_client(
        transport=httpx.MockTransport(service), **options
    ))
    response = client.get("/diagnostics")
    llm_row, embedding_row, _ = response.json()["services"]
    assert llm_row["status"] == embedding_row["status"] == "unavailable"
    assert llm_detail in llm_row["detail"]
    assert embedding_detail in embedding_row["detail"]
    assert "private file path" not in response.text


def test_diagnostics_distinguish_invalid_address_and_offline_service(client, monkeypatch):
    async_client = httpx.AsyncClient
    monkeypatch.setattr(settings, "LITERT_LLM_URL", "invalid service URL")

    def offline(request):
        assert request.url.path == "/v1/embeddings"
        raise httpx.ConnectError("private address", request=request)

    monkeypatch.setattr(llm.httpx, "AsyncClient", lambda **options: async_client(
        transport=httpx.MockTransport(offline), **options
    ))
    response = client.get("/diagnostics")
    llm_row, embedding_row, _ = response.json()["services"]
    assert "LITERT_LLM_URL must be" in llm_row["detail"]
    assert "Could not reach the local service" in embedding_row["detail"]
    assert "private address" not in response.text
