"""API tests for production constraints (project defaults + per-scene overrides)."""

from oneshot.schemas import CameraMovement
from tests.test_api_shots import SHOTS, _mock_shots

UNRESTRICTED = {
    "available_lenses": [],
    "camera_movement_allowed": [],
    "high_angle_possible": True,
    "low_angle_possible": True,
}


def _setup(client):
    project = client.post("/projects", json={"name": "P"}).json()
    with open("tests/fixtures/sample_screenplay.txt", "rb") as fh:
        upload = client.post(
            f"/screenplays/projects/{project['id']}/upload",
            files={"file": ("sample.txt", fh, "text/plain")},
        ).json()
    scene_id = client.get(f"/screenplays/{upload['id']}/scenes").json()["scenes"][0]["id"]
    return project, upload, scene_id


def test_project_constraints_roundtrip(client):
    project, _, _ = _setup(client)
    payload = {
        "camera_movement_allowed": ["Static", "Dolly"],
        "high_angle_possible": True,
        "available_lenses": ["50mm", "85mm"],
    }
    put = client.put(f"/projects/{project['id']}/constraints", json=payload)
    assert put.status_code == 200
    assert put.json()["high_angle_possible"] is True

    got = client.get(f"/projects/{project['id']}/constraints").json()
    assert got["available_lenses"] == ["50mm", "85mm"]
    assert got["camera_movement_allowed"] == ["Static", "Dolly"]


def test_project_constraints_defaults_when_absent(client):
    project, _, _ = _setup(client)
    got = client.get(f"/projects/{project['id']}/constraints").json()
    assert got["confirmed"] is False
    assert set(got["missing_fields"]) == set(UNRESTRICTED)
    assert all(got[field] is None for field in UNRESTRICTED)


def test_scene_constraints_override_project(client):
    project, _, scene_id = _setup(client)
    client.put(
        f"/projects/{project['id']}/constraints",
        json={"available_lenses": ["50mm", "85mm"], "high_angle_possible": True},
    )
    put = client.put(
        f"/projects/{project['id']}/scenes/{scene_id}/constraints",
        json={"available_lenses": ["85mm"]},
    )
    assert put.status_code == 200

    merged = client.get(f"/projects/{project['id']}/scenes/{scene_id}/constraints").json()
    assert merged["available_lenses"] == ["85mm"]
    assert merged["high_angle_possible"] is True


def test_scene_constraint_null_clears_override_and_inherits_project(client):
    project, _, scene_id = _setup(client)
    project_constraints_url = f"/projects/{project['id']}/constraints"
    scene_constraints_url = f"/projects/{project['id']}/scenes/{scene_id}/constraints"

    project_put = client.put(
        project_constraints_url,
        json={"available_lenses": ["85mm"], "high_angle_possible": True},
    )
    assert project_put.status_code == 200

    scene_put = client.put(scene_constraints_url, json={"available_lenses": ["35mm"]})
    assert scene_put.status_code == 200

    merged = client.get(scene_constraints_url).json()
    assert merged["available_lenses"] == ["35mm"]
    assert merged["high_angle_possible"] is True

    clear_put = client.put(scene_constraints_url, json={"available_lenses": None})
    assert clear_put.status_code == 200

    merged = client.get(scene_constraints_url).json()
    assert merged["available_lenses"] == ["85mm"]
    assert merged["high_angle_possible"] is True


def test_constraints_404_on_missing_resources(client):
    missing_project = client.put("/projects/999999/constraints", json={})
    assert missing_project.status_code == 404

    project, _, _scene_id = _setup(client)
    missing_scene = client.put(f"/projects/{project['id']}/scenes/999999/constraints", json={})
    assert missing_scene.status_code == 404


def test_constraints_enforce_camera_movement_enum(client):
    project, _, _ = _setup(client)
    response = client.put(
        f"/projects/{project['id']}/constraints",
        json={"camera_movement_allowed": ["Crane"]},
    )
    assert response.status_code == 200
    assert response.json()["camera_movement_allowed"] == [CameraMovement.CRANE.value]


def test_incomplete_setup_and_scene_overrides_cannot_bypass_review(client, monkeypatch):
    project, _, scene = _setup(client)
    url = f"/projects/{project['id']}/constraints"
    scene_url = f"/projects/{project['id']}/scenes/{scene}/constraints"
    assert client.put(scene_url, json=UNRESTRICTED).json()["confirmed"] is False
    assert client.put(scene_url, json={"confirm": True}).status_code == 422
    client.put(url, json={"low_angle_possible": False})
    failed = client.put(url, json={"available_lenses": [], "confirm": True})
    assert failed.status_code == 422
    assert set(failed.json()["detail"]["missing_fields"]) == {
        "high_angle_possible",
        "camera_movement_allowed",
    }
    assert client.get(url).json()["available_lenses"] is None

    async def forbidden(*args):
        raise AssertionError("Retrieval before project confirmation")

    monkeypatch.setattr("oneshot.services.shot_service.retrieve_knowledge", forbidden)
    request = {"scene_id": scene, "constraints": UNRESTRICTED}
    assert client.post("/shots/generate", json=request).status_code == 409
    complete = client.put(url, json=UNRESTRICTED).json()
    assert complete["missing_fields"] == [] and not complete["confirmed"]
    assert client.post("/shots/generate", json=request).status_code == 409


def test_confirmation_and_equal_valued_override_provenance(client):
    project, upload, scene = _setup(client)
    url = f"/projects/{project['id']}/constraints"
    scene_url = f"/projects/{project['id']}/scenes/{scene}/constraints"
    choices = {**UNRESTRICTED, "low_angle_possible": False}
    assert client.put(url, json={**choices, "confirm": True}).json()["confirmed"]
    assert client.put(url, json={"low_angle_possible": False}).json()["confirmed"]
    overrides = {"available_lenses": [], "low_angle_possible": False}
    assert client.put(scene_url, json=overrides).json()["overrides"] == overrides
    assert client.get(url).json()["scene_overrides"] == [
        {
            "scene_id": scene,
            "scene_number": 1,
            "screenplay_id": upload["id"],
            "overrides": overrides,
        }
    ]
    assert not client.put(url, json={"available_lenses": ["35mm"]}).json()["confirmed"]
    assert client.put(url, json={"confirm": True}).json()["confirmed"]
    assert client.get(scene_url).json()["available_lenses"] == []
    inherited = client.put(scene_url, json={"available_lenses": None}).json()
    assert inherited["available_lenses"] == ["35mm"]
    assert inherited["overrides"] == {"low_angle_possible": False}
    assert inherited["confirmed"]
    assert client.put(url, json={"low_angle_possible": None}).json()["missing_fields"] == [
        "low_angle_possible"
    ]


async def test_saved_limit_changes_warn_without_mutating_approved_shots(client, monkeypatch):
    project, _, scene = _setup(client)
    url = f"/projects/{project['id']}/constraints"
    client.put(url, json={**UNRESTRICTED, "confirm": True})
    await _mock_shots(monkeypatch, payload=[dict(SHOTS[0], lens="85mm", camera_angle="High Angle")])
    plan = client.post("/shots/generate", json={"scene_id": scene}).json()
    shot_url = f"/shots/{plan['shots'][0]['id']}"
    approved = client.post(shot_url + "/approve").json()
    assert approved["status"] == "approved" and approved["constraint_warnings"] == []
    client.put(url, json={"available_lenses": ["35mm"], "high_angle_possible": False})
    saved = client.get(shot_url).json()
    warnings = saved["constraint_warnings"]
    assert len(warnings) == 2
    assert saved == {**approved, "constraint_warnings": warnings}
    assert client.get(f"/scenes/{scene}/shots").json() == [saved]
    assert client.patch(shot_url, json={"duration": 15}).status_code == 409
    assert client.get(shot_url).json() == saved


async def test_retrieval_generation_and_validation_use_same_partial_override(client, monkeypatch):
    project, _, scene = _setup(client)
    url = f"/projects/{project['id']}/constraints"
    limits = {**UNRESTRICTED, "available_lenses": ["35mm"], "low_angle_possible": False}
    client.put(url, json={**limits, "confirm": True})
    scene_url = f"/projects/{project['id']}/scenes/{scene}/constraints"
    client.put(scene_url, json={"camera_movement_allowed": ["Pan"]})
    seen = []

    async def retrieve(scene_id, session, constraints, *, context=None):
        seen.append(constraints)
        return []

    async def generate(scene, constraints, **kwargs):
        from oneshot.schemas import AIShotData

        seen.append(constraints)
        return [AIShotData(**dict(SHOTS[0], lens="85mm", camera_movement="Pan"))]

    monkeypatch.setattr("oneshot.services.shot_service.retrieve_knowledge", retrieve)
    monkeypatch.setattr("oneshot.services.shot_service.generate_shots", generate)
    request = {"scene_id": scene, "constraints": {"available_lenses": ["85mm"]}}
    result = client.post("/shots/generate", json=request).json()
    assert (
        seen == [{**limits, "camera_movement_allowed": ["Pan"], "available_lenses": ["85mm"]}] * 2
    )
    assert len(result["shots"]) == 1 and result["shots"][0]["constraint_warnings"]
    assert client.get(scene_url).json()["available_lenses"] == ["35mm"]
    assert client.post(f"/shots/{result['shots'][0]['id']}/approve").status_code == 409
