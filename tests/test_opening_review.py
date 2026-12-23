"""Opening-shot generation, playback order, approval and legacy review."""

from contextlib import contextmanager

import pytest

from oneshot.db import get_session
from oneshot.db_models import Shot
from tests.test_api_shots import SHOTS, _first_scene, _generate, _mock_shots, _upload


@pytest.fixture
async def plan(client, monkeypatch):
    await _mock_shots(monkeypatch)
    _, upload = _upload(client)
    scene = _first_scene(client, upload)
    return scene["id"], _generate(client, scene)["shots"]


def _confirm(client, scene):
    state = client.get(f"/scenes/{scene}/opening").json()
    return {key: state[key] for key in ("version", "first_shot_id")}


def _legacy(client, shot_id, *, approved=False):
    with contextmanager(client.app.dependency_overrides[get_session])() as db:
        first = db.get(Shot, shot_id)
        first.is_establishing = None
        first.manually_edited = None
        if approved:
            first.status = "approved"
        db.commit()


@pytest.mark.parametrize("approved", [True, False])
def test_legacy_review_preserves_approval_and_protects_manual_work(client, plan, approved):
    scene, shots = plan
    first = shots[0]["id"]
    _legacy(client, first, approved=approved)
    url = f"/scenes/{scene}/opening"
    assert client.get(url).json()["reason"]
    scope = {"scene_id": scene}
    preview = client.post("/shots/replacement-preview", json=scope).json()
    request = dict(scope, replace_existing=True, confirmed_snapshot_id=preview["snapshot_id"])
    rejection = client.post("/shots/generate", json=request)
    assert rejection.status_code == 409 and "review" in rejection.json()["detail"]
    assert client.post(f"/shots/{shots[1]['id']}/approve").status_code == 409
    state = _confirm(client, scene)
    assert client.post(url, json=dict(state, first_shot_id=None)).status_code == 409
    reviewed = client.post(url, json=state).json()
    assert reviewed["approved"] is approved
    assert reviewed == client.get(url).json()
    assert client.post(url, json=state).status_code == 409
    assert client.get(f"/shots/{first}").json() == {
        **shots[0],
        "status": "approved" if approved else "draft",
    }
    affected = client.post("/shots/replacement-preview", json=scope).json()["scenes"]
    if approved:
        assert affected == []
    else:
        assert affected[0]["edited_count"] == 1
        assert affected[0]["unknown_count"] == 0


def test_insert_before_approved_and_repair_draft_opener(client, plan):
    scene, shots = plan
    first, second, third = [s["id"] for s in shots]
    assert client.post(f"/shots/{second}/approve").status_code == 409
    assert client.post(f"/shots/{first}/approve").status_code == 200
    assert client.post(f"/shots/{second}/approve").status_code == 200
    assert client.patch(f"/shots/{first}", json={"is_establishing": False}).json()["position"] == 1
    assert client.post(f"/shots/{third}/approve").status_code == 409
    assert client.delete(f"/shots/{first}").status_code == 204
    url = f"/scenes/{scene}/opening"
    state = _confirm(client, scene)
    assert state["first_shot_id"] == second
    assert client.post(url, json=state).status_code == 409
    before = client.get(f"/shots/{second}").json()
    for bad in ({"lens": "85mm"}, {"shot_type": "Medium"}, {"visual_description": " "}):
        assert client.post(url, json=dict(state, new_shot={**SHOTS[0], **bad})).status_code == 409
        assert _confirm(client, scene) == state
    inserted = client.post(url, json=dict(state, new_shot=SHOTS[0])).json()
    assert not inserted["approved"]
    opener = inserted["first_shot_id"]
    result = client.get(f"/scenes/{scene}/shots").json()
    assert result[0]["shot_number"] == 4 and result[0]["position"] == 1
    assert result[1] == {**before, "position": 2}
    assert client.post(f"/shots/{third}/approve").status_code == 409
    assert client.post(f"/shots/{opener}/approve").status_code == 200
    assert client.post(f"/shots/{third}/approve").status_code == 200


def test_draft_reorder_uses_only_draft_slots(client, plan):
    scene, shots = plan
    first, second, third = [s["id"] for s in shots]
    for shot in (first, second):
        assert client.post(f"/shots/{shot}/approve").is_success
    client.patch(f"/shots/{first}", json={"director_notes": "Updated"})
    approved = client.get(f"/shots/{second}").json()
    for order in ([third, first], [first, third]):
        result = client.put(f"/shots/{first}/reorder", json={"shot_ids": order}).json()
        assert [s["position"] for s in result] == [1, 2, 3]
        assert [s["id"] for s in result] == [order[0], second, order[1]]
        assert result[1] == approved
        assert approved["ref"] in result[2]["continuity_notes"]
    assert client.post(f"/shots/{first}/approve").is_success
    assert client.get(f"/scenes/{scene}/opening").json()["approved"]


@pytest.mark.parametrize(
    "payload",
    [
        [],
        [SHOTS[1]],
        [dict(SHOTS[0], is_establishing=False)],
        [dict(SHOTS[0], shot_type="Medium")],
        [dict(SHOTS[0], visual_description=" ")],
        [dict(SHOTS[0], lens="85mm"), SHOTS[1]],
    ],
)
async def test_invalid_first_retained_shot_saves_nothing(client, monkeypatch, payload):
    await _mock_shots(monkeypatch, payload)
    _, upload = _upload(client)
    scene = _first_scene(client, upload)["id"]
    response = client.post("/shots/generate", json={"scene_id": scene})
    assert response.status_code == 502
    assert "establishing" in response.json()["detail"]
    assert client.get(f"/scenes/{scene}/shots").json() == []


async def test_approved_opener_reused_and_invalid_replacement_preserves_all(
    client, plan, monkeypatch
):
    scene, shots = plan
    endpoint = f"/scenes/{scene}/shots"
    request = {"scene_id": scene, "replace_existing": True}
    await _mock_shots(monkeypatch, [SHOTS[1]])
    assert client.post("/shots/generate", json=request).status_code == 502
    assert client.get(endpoint).json() == shots
    approved = client.post(f"/shots/{shots[0]['id']}/approve").json()
    await _mock_shots(monkeypatch)
    assert client.post("/shots/generate", json=request).status_code == 502
    assert client.get(endpoint).json() == [approved, *shots[1:]]
    await _mock_shots(monkeypatch, [SHOTS[1]])
    result = client.post("/shots/generate", json=request).json()
    assert len(result["shots"]) == 2 and result["shots"][0] == approved


@pytest.mark.parametrize("suffix", ["", "-stream"])
def test_location_correction_stales_review_and_batch_preview(client, plan, suffix):
    scene, _ = plan
    screenplay = client.get(f"/scenes/{scene}").json()["screenplay_id"]
    state = _confirm(client, scene)
    preview = client.post("/shots/replacement-preview", json={"screenplay_id": screenplay}).json()
    correction = {"main_location": "A hotel", "setting": "EXT"}
    assert client.put(f"/scenes/{scene}/location", json=correction).is_success
    assert client.post(f"/scenes/{scene}/opening", json=state).status_code == 409
    request = {"replace_existing": True, "confirmed_snapshot_id": preview["snapshot_id"]}
    url = f"/screenplays/{screenplay}/generate-shots{suffix}"
    assert client.post(url, json=request).status_code == 409


@pytest.mark.parametrize("suffix", ["", "-stream"])
async def test_later_legacy_opening_blocks_before_first_scene(client, monkeypatch, suffix):
    await _mock_shots(monkeypatch)
    _, upload = _upload(client)
    url = f"/screenplays/{upload['id']}/generate-shots"
    plans = client.post(url).json()
    _legacy(client, plans[1]["shots"][0]["id"])
    preview = client.post("/shots/replacement-preview", json={"screenplay_id": upload["id"]}).json()

    async def forbidden(*args, **kwargs):
        pytest.fail("Legacy review should block the batch before generation")

    monkeypatch.setattr("oneshot.services.shot_service.retrieve_knowledge", forbidden)
    request = {"replace_existing": True, "confirmed_snapshot_id": preview["snapshot_id"]}
    response = client.post(url + suffix, json=request)
    assert response.status_code == 409
    assert "review" in response.json()["detail"]
