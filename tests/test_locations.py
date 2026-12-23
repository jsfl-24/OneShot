"""Location identity, original screenplay order, review and stale snapshots."""

import json

import pytest

from oneshot.ai import shot_generator
from oneshot.services import locations
from tests.test_api_shots import SHOTS, _upload
from tests.test_services import _scene


def test_first_visits_follow_script_order():
    headings = [
        "EXT. ST. ANNE'S HOSPITAL - DAY",
        "INT. St Anne’s Hospital - ICU - DAY",
        "INT. ST ANNES HOSPITAL - HALL - NIGHT",
        "EXT. HOTEL - DAY",
        "EXT. St. Anne's Hospital - NIGHT",
        "INT./EXT. VAN - DAY",
    ]
    scenes = [_scene(id=i, scene_number=i * 2, heading=h) for i, h in enumerate(headings, 1)]
    result = locations.ordered_map(reversed(scenes))
    assert [v.requires_establishing for v in result.values()] == [
        True,
        True,
        False,
        True,
        False,
        False,
    ]
    assert result[6].unresolved
    assert result[2].main_location == "St Anne’s Hospital"


def test_correction_changes_later_visit_and_invalidates_preview(client):
    _, script = _upload(client)
    _, other = _upload(client)
    url = f"/screenplays/{script['id']}/scenes"
    first, second = client.get(url).json()["scenes"][:2]
    correction = f"/scenes/{first['id']}/location"
    target = {"scene_id": second["id"]}
    preview = client.post("/shots/replacement-preview", json=target).json()
    assert client.put(correction, json={"main_location": "", "setting": "INT"}).status_code == 422
    update = {"main_location": second["main_location"], "setting": second["setting"]}
    assert client.put(correction, json=update).json()["heading"] == first["heading"]
    assert client.get(url).json()["scenes"][1]["requires_establishing"] is False
    assert client.get(f"/screenplays/{other['id']}/scenes").json()["scenes"][1][
        "requires_establishing"
    ]
    response = client.post(
        "/shots/generate",
        json={
            **target,
            "replace_existing": True,
            "confirmed_snapshot_id": preview["snapshot_id"],
        },
    )
    assert response.status_code == 409
    assert client.put(correction, json={"main_location": None, "setting": None}).is_success
    assert client.get(url).json()["scenes"][1]["requires_establishing"]


@pytest.mark.parametrize("flag", [False, None])
def test_new_location_requires_explicit_flag(client, monkeypatch, flag):
    _, script = _upload(client)
    scenes = client.get(f"/screenplays/{script['id']}/scenes").json()["scenes"]
    candidate = SHOTS[0].copy()
    if flag is None:
        del candidate["is_establishing"]
    else:
        candidate["is_establishing"] = flag

    async def mock(*args, **kwargs):
        return json.dumps([candidate])

    monkeypatch.setattr(shot_generator, "generate", mock)
    response = client.post("/shots/generate", json={"scene_id": scenes[1]["id"]})
    assert response.status_code == 502
    assert client.get(f"/scenes/{scenes[1]['id']}/shots").json() == []


def test_return_visit_can_generate_first_without_opener(client, monkeypatch):
    _, script = _upload(client)
    scenes = client.get(f"/screenplays/{script['id']}/scenes").json()["scenes"]
    second = scenes[1]["id"]
    client.put(
        f"/scenes/{second}/location",
        json={"setting": scenes[0]["setting"], "main_location": scenes[0]["main_location"]},
    )

    async def mock(prompt, **kwargs):
        assert '"requires_establishing": false' in prompt
        return json.dumps([SHOTS[1]])

    monkeypatch.setattr(shot_generator, "generate", mock)
    result = client.post("/shots/generate", json={"scene_id": second})
    assert result.status_code == 200
    assert not result.json()["shots"][0]["is_establishing"]
