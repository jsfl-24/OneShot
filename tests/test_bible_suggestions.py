"""Exercise transient local Breakdown suggestions with disposable project data."""

import asyncio
import json
from contextlib import contextmanager

import httpx
import pytest

from oneshot.ai import bible_suggestions as extraction
from oneshot.db import get_session
from oneshot.db_models import Scene
from oneshot.services.bible_suggestions import suggest_scene_elements

SCREENPLAY = b"""INT. STATION - DAY

Maya takes a brass key. Six commuters wait under a flickering lamp.
Sign 2. Maya still holds the key.
Wet footprints lead inside.

EXT. ALLEY - NIGHT

A separate scene has a green bicycle.
"""


@pytest.fixture
def scene_setup(client):
    project_id = client.post("/projects", json={"name": "Suggestions"}).json()["id"]
    uploaded = client.post(
        f"/screenplays/projects/{project_id}/upload",
        files={"file": ("scene.txt", SCREENPLAY, "text/plain")},
    )
    assert uploaded.is_success, uploaded.text
    screenplay_id = uploaded.json()["id"]
    scene_id = client.get(f"/screenplays/{screenplay_id}/scenes").json()["scenes"][0]["id"]
    with contextmanager(client.app.dependency_overrides[get_session])() as session:
        scene = session.get(Scene, scene_id)
        scene.analyzed = True
        scene.characters = ["Maya", " MAYA ", "Omar"]
        scene.main_location_override = "Central station"
        scene.setting_override = "INT"
        session.commit()
    path = f"/projects/{project_id}/scenes/{scene_id}/breakdown"
    return project_id, scene_id, path


def test_suggestions_reuse_scene_facts_and_return_no_saved_records(client, scene_setup, monkeypatch):
    project_id, _, path = scene_setup

    async def fake_generate(prompt, **options):
        assert "Maya takes a brass key" in prompt
        assert "green bicycle" not in prompt
        assert options["provider"] == "litert"
        assert options["local_only"] is True
        assert options["json_schema"]["type"] == "object"
        return json.dumps({"candidates": [
            {"category": "prop", "name": "Brass key",
             "evidence": "Sign 2. Maya still holds the key.", "quantity": 2},
            {"category": "prop", "name": "BRASS   KEY", "evidence": "a brass key"},
            {"category": "background", "name": "Commuters",
             "evidence": "Six commuters wait", "quantity": 6},
            {"category": "special_requirement", "name": "Wet floor",
             "evidence": "Wet footprints lead inside.", "inferred": True},
        ]})

    monkeypatch.setattr(extraction, "generate", fake_generate)
    response = client.post(f"{path}/suggestions")
    assert response.is_success, response.text
    result = response.json()
    assert len(result["source_snapshot"]) == 64
    candidates = result["candidates"]
    assert [candidate["name"] for candidate in candidates] == [
        "Maya", "Omar", "Central station", "Brass key", "Commuters", "Wet floor",
    ]
    assert candidates[0]["evidence"] == "Maya"
    assert candidates[1]["inferred"] is True and candidates[1]["evidence"] is None
    assert candidates[2]["inferred"] is False and candidates[2]["evidence"] is None
    assert candidates[3]["quantity"] is None
    assert candidates[4]["quantity"] == 6
    assert candidates[5]["inferred"] is True
    assert client.get(path).json() == []
    assert client.get(f"/projects/{project_id}/bible/entries").json() == []


@pytest.mark.parametrize(("model_output", "message"), [
    ("not JSON", "valid Breakdown suggestions"),
    (
        '{"candidates":[{"category":"unrecognized","name":"Key","evidence":"a brass key"}]}',
        "valid Breakdown suggestions",
    ),
    (
        '{"candidates":[{"category":"prop","name":"Key","evidence":"A golden key"}]}',
        "evidence missing from this scene",
    ),
])
def test_invalid_model_output_is_rejected(client, scene_setup, monkeypatch, model_output, message):
    _, _, path = scene_setup

    async def fake_generate(*args, **kwargs):
        return model_output

    monkeypatch.setattr(extraction, "generate", fake_generate)
    response = client.post(f"{path}/suggestions")
    assert response.status_code == 502
    assert message in response.json()["detail"]
    assert model_output not in response.text


def test_source_changed_during_generation_is_rejected(client, scene_setup, monkeypatch):
    _, scene_id, path = scene_setup

    async def fake_generate(*args, **kwargs):
        with contextmanager(client.app.dependency_overrides[get_session])() as session:
            scene = session.get(Scene, scene_id)
            scene.raw_text += "\nThe lamp switches off."
            session.commit()
        return '{"candidates":[]}'

    monkeypatch.setattr(extraction, "generate", fake_generate)
    response = client.post(f"{path}/suggestions")
    assert response.status_code == 409
    assert response.json()["detail"]["code"] == "stale_breakdown_suggestion"
    assert client.get(path).json() == []


def test_model_timeout_preserves_manual_breakdown(client, scene_setup, monkeypatch):
    project_id, _, path = scene_setup
    entry = client.post(
        f"/projects/{project_id}/bible/entries",
        json={"name": "Existing entry", "category": "prop"},
    )
    assert entry.is_success
    attached = client.post(path, json={"entry_id": entry.json()["id"], "notes": "Keep this note"})
    assert attached.is_success

    async def fake_generate(*args, **kwargs):
        raise httpx.ReadTimeout("private request detail")

    monkeypatch.setattr(extraction, "generate", fake_generate)
    response = client.post(f"{path}/suggestions")
    assert response.status_code == 502
    assert "timed out" in response.json()["detail"]
    assert "private request detail" not in response.text
    assert client.get(path).json() == [attached.json()]


@pytest.mark.asyncio
async def test_cancelled_generation_does_not_save(client, scene_setup, monkeypatch):
    project_id, scene_id, path = scene_setup

    async def fake_generate(*args, **kwargs):
        raise asyncio.CancelledError()

    monkeypatch.setattr(extraction, "generate", fake_generate)
    with (
        contextmanager(client.app.dependency_overrides[get_session])() as session,
        pytest.raises(asyncio.CancelledError),
    ):
        await suggest_scene_elements(session, project_id, scene_id)
    assert client.get(path).json() == []
