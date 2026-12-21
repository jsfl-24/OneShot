"""Exercise the replacement contract across scene, batch, and streaming routes."""

import json

import pytest

from oneshot.ai import shot_generator
from tests.test_api_shots import SHOTS, _mock_shots, _upload

PREVIEW = "/shots/replacement-preview"


def test_preview_requires_one_existing_target(client):
    for invalid in ({}, {"scene_id": 1, "screenplay_id": 1}):
        assert client.post(PREVIEW, json=invalid).status_code == 422
    for key in ("scene_id", "screenplay_id"):
        assert client.post(PREVIEW, json={key: 999}).status_code == 404


async def test_edit_reapproval_and_replacement(client, monkeypatch):
    await _mock_shots(monkeypatch)
    _, upload = _upload(client)
    scenes = client.get(f"/screenplays/{upload['id']}/scenes").json()["scenes"]
    scope = {"scene_id": scenes[0]["id"]}
    shots = client.post("/shots/generate", json=scope).json()["shots"]
    first = f"/shots/{shots[0]['id']}"
    assert client.post(first + "/approve").status_code == 200
    assert client.patch(first, json={"duration": 0}).status_code == 400
    for patch in ({"status": "draft"}, {"duration": shots[0]["duration"]}):
        assert client.patch(first, json=patch).json()["status"] == "approved"
    assert client.post(PREVIEW, json=scope).json()["scenes"] == []
    assert client.patch(first, json={"director_notes": "edited"}).json()["status"] == "draft"
    preview = client.post(PREVIEW, json=scope).json()
    assert preview["scenes"] == [dict(scope, scene_number=1, edited_count=1, unknown_count=0)]
    replace = dict(scope, replace_existing=True)
    assert client.post("/shots/generate", json=replace).status_code == 409
    replace["confirmed_snapshot_id"] = preview["snapshot_id"]
    assert client.post(first + "/approve").status_code == 200
    assert client.post("/shots/generate", json=replace).status_code == 409
    assert client.patch(first, json={"director_notes": "changed"}).status_code == 200
    replace["confirmed_snapshot_id"] = client.post(PREVIEW, json=scope).json()["snapshot_id"]
    assert client.post("/shots/generate", json=replace).status_code == 200
    assert client.post(PREVIEW, json=scope).json()["scenes"] == []


@pytest.mark.parametrize("stream", [False, True])
async def test_batch_preflight_and_later_failure(client, monkeypatch, stream):
    await _mock_shots(monkeypatch)
    _, upload = _upload(client)
    url = f"/screenplays/{upload['id']}/generate-shots"
    plans = client.post(url).json()
    assert len(plans) >= 3
    if stream:
        url += "-stream"
    second = plans[1]
    ids = [s["id"] for s in second["shots"]]
    reorder = f"/shots/{ids[0]}/reorder"
    scope = {"screenplay_id": upload["id"]}
    assert client.put(reorder, json={"shot_ids": ids}).status_code == 200
    assert client.post(PREVIEW, json=scope).json()["scenes"] == []
    assert client.put(reorder, json={"shot_ids": ids[::-1]}).status_code == 200
    preview = client.post(PREVIEW, json=scope).json()
    assert preview["scenes"] == [{
        "scene_id": second["scene_id"], "scene_number": second["scene_number"],
        "edited_count": 2, "unknown_count": 0,
    }]
    calls = []

    async def generate(prompt, **kwargs):
        calls.append(prompt)
        return json.dumps([dict(SHOTS[0], action="new shot")] if len(calls) == 1 else [])

    monkeypatch.setattr(shot_generator, "generate", generate)
    payload = {"replace_existing": True}
    assert client.post(url, json=payload).status_code == 409
    other = client.post(PREVIEW, json={"scene_id": second["scene_id"]}).json()
    payload["confirmed_snapshot_id"] = other["snapshot_id"]
    assert client.post(url, json=payload).status_code == 409
    payload["confirmed_snapshot_id"] = preview["snapshot_id"]
    assert client.patch(f"/shots/{ids[0]}", json={"director_notes": "late"}).status_code == 200
    assert client.post(url, json=payload).status_code == 409
    assert not calls

    def saved():
        return [client.get(f"/scenes/{p['scene_id']}/shots").json() for p in plans]

    before = saved()
    payload["confirmed_snapshot_id"] = client.post(PREVIEW, json=scope).json()["snapshot_id"]
    response = client.post(url, json=payload)
    if stream:
        assert response.status_code == 200
        assert response.text.count("event: error") == 1
        assert "event: complete" not in response.text
    else:
        assert response.status_code == 502
    assert len(calls) == 2
    after = saved()
    assert after[0][0]["action"] == "new shot"
    assert after[1:] == before[1:]
