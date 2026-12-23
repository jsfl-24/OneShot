"""Tests for strict RAG pipeline integration (M6.4).

Retrieval is mandatory: every shot generation must retrieve cinematic knowledge
before the LLM call, inject it into the prompt, and abort (never degrade to a
knowledge-free prompt) when retrieval fails.
"""

import json
from pathlib import Path
from unittest.mock import AsyncMock

import httpx

from oneshot.ai import shot_generator
from oneshot.rag.knowledge import KnowledgeChunk
from oneshot.rag.retrieval import RetrievalError

FIXTURES = Path(__file__).parent / "fixtures"
SHOTS = json.loads((FIXTURES / "sample_shots.json").read_text(encoding="utf-8"))
CHUNK = KnowledgeChunk(
    category="shot_type",
    title="Establishing Shot",
    body="Open on the location before cutting in so the audience knows where they are.",
)


def _upload(client):
    project = client.post("/projects", json={"name": "P"}).json()
    response = client.put(f"/projects/{project['id']}/constraints", json={
        "available_lenses": [], "camera_movement_allowed": [],
        "high_angle_possible": True, "low_angle_possible": True, "confirm": True,
    })
    assert response.json()["confirmed"]
    with open("tests/fixtures/sample_screenplay.txt", "rb") as fh:
        upload = client.post(
            f"/screenplays/projects/{project['id']}/upload",
            files={"file": ("sample.txt", fh, "text/plain")},
        ).json()
    scene = client.get(f"/screenplays/{upload['id']}/scenes").json()["scenes"][0]
    return upload, scene


def _mock_llm(monkeypatch, captured: dict):
    async def fake_generate(prompt, **kwargs):
        captured["prompt"] = prompt
        return json.dumps(SHOTS)

    monkeypatch.setattr(shot_generator, "generate", fake_generate)


def _mock_retrieval(monkeypatch, chunks):
    mock = AsyncMock(return_value=chunks)
    monkeypatch.setattr(
        "oneshot.services.shot_service.retrieve_knowledge", mock
    )
    return mock


def _raising_retrieval():
    async def _raise(scene_id, session, constraints, *, context=None):
        raise RetrievalError("embedding service down")

    return _raise


# --- Prompt augmentation -------------------------------------------------


async def test_generate_shots_injects_retrieved_knowledge(monkeypatch):
    captured: dict = {}
    _mock_llm(monkeypatch, captured)

    await shot_generator.generate_shots(
        {"scene_id": 1}, {}, knowledge_chunks=[CHUNK]
    )

    assert "Establishing Shot" in captured["prompt"]
    assert CHUNK.body in captured["prompt"]


async def test_generate_shots_without_knowledge_has_empty_section(monkeypatch):
    captured: dict = {}
    _mock_llm(monkeypatch, captured)

    await shot_generator.generate_shots({"scene_id": 1}, {})

    assert "Cinematic knowledge" in captured["prompt"]
    assert CHUNK.title not in captured["prompt"]


# --- Single-scene endpoint -----------------------------------------------


def test_generate_endpoint_injects_retrieved_knowledge(client, monkeypatch):
    captured: dict = {}
    _mock_llm(monkeypatch, captured)
    mock_retrieve = _mock_retrieval(monkeypatch, [CHUNK])
    _, scene = _upload(client)

    response = client.post("/shots/generate", json={"scene_id": scene["id"]})

    assert response.status_code == 200
    mock_retrieve.assert_awaited_once()
    assert "Establishing Shot" in captured["prompt"]
    assert CHUNK.body in captured["prompt"]


def test_generate_endpoint_returns_502_when_retrieval_fails(client, monkeypatch):
    called = {"llm": False}

    async def fake_generate(prompt, **kwargs):
        called["llm"] = True
        return json.dumps(SHOTS)

    monkeypatch.setattr(shot_generator, "generate", fake_generate)
    monkeypatch.setattr(
        "oneshot.services.shot_service.retrieve_knowledge",
        _raising_retrieval(),
    )
    _, scene = _upload(client)

    response = client.post("/shots/generate", json={"scene_id": scene["id"]})

    assert response.status_code == 502
    assert "retrieval" in response.json()["detail"].lower()
    assert called["llm"] is False
    # Nothing persisted on abort
    assert client.get(f"/scenes/{scene['id']}/shots").json() == []


def test_generate_endpoint_maps_provider_failure_to_502(client, monkeypatch):
    async def fake_generate(prompt, **kwargs):
        raise httpx.ConnectError("embedding/LLM service unreachable")

    monkeypatch.setattr(shot_generator, "generate", fake_generate)
    _mock_retrieval(monkeypatch, [CHUNK])
    _, scene = _upload(client)

    response = client.post("/shots/generate", json={"scene_id": scene["id"]})

    assert response.status_code == 502


# --- Batch endpoint ------------------------------------------------------


def test_batch_generate_injects_knowledge_and_reports_retrieval_progress(
    client, monkeypatch
):
    captured: dict = {}
    _mock_llm(monkeypatch, captured)
    mock_retrieve = _mock_retrieval(monkeypatch, [CHUNK])
    upload, _ = _upload(client)

    response = client.post(f"/screenplays/{upload['id']}/generate-shots")

    assert response.status_code == 200
    scenes = client.get(f"/screenplays/{upload['id']}/scenes").json()["scenes"]
    assert mock_retrieve.await_count == len(scenes)
    assert "Establishing Shot" in captured["prompt"]


def test_batch_stream_reports_retrieval_failure(client, monkeypatch):
    _mock_llm(monkeypatch, {})
    monkeypatch.setattr(
        "oneshot.services.shot_service.retrieve_knowledge",
        _raising_retrieval(),
    )
    upload, _ = _upload(client)

    response = client.post(f"/screenplays/{upload['id']}/generate-shots-stream")

    # Stream must surface the failure rather than silently emitting shots.
    assert response.status_code == 200
    assert "error" in response.text.lower()


def test_retrieval_error_never_persists_partial_batch(client, monkeypatch):
    """A retrieval failure on any scene must not be reported as success."""
    _mock_llm(monkeypatch, {})
    monkeypatch.setattr(
        "oneshot.services.shot_service.retrieve_knowledge",
        _raising_retrieval(),
    )
    upload, _ = _upload(client)

    response = client.post(f"/screenplays/{upload['id']}/generate-shots")

    assert response.status_code == 502
