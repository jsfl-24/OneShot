"""Production choices must precede inference, even through the pipeline routes."""

import json
from unittest.mock import AsyncMock

from oneshot.ai import shot_generator
from tests.test_api_constraints import _setup
from tests.test_api_shots import SHOTS


def test_no_generation_entry_point_can_bypass_review(client, monkeypatch):
    project, script, scene = _setup(client)
    prefix = f"/screenplays/{script['id']}"
    routes = [
        "/shots/generate",
        prefix + "/generate-shots",
        prefix + "/generate-shots-stream",
        prefix + "/full-pipeline?generate_shots=true",
        prefix + "/full-pipeline-stream?generate_shots=true",
    ]
    retrieve = AsyncMock(side_effect=AssertionError("retrieval started without consent"))
    detect = AsyncMock(side_effect=AssertionError("pipeline started without consent"))
    monkeypatch.setattr("oneshot.services.shot_service.retrieve_knowledge", retrieve)
    monkeypatch.setattr("oneshot.services.scene_service.detect_scenes_llm_and_merge", detect)
    settings = {
        "available_lenses": [],
        "camera_movement_allowed": [],
        "high_angle_possible": True,
        "low_angle_possible": True,
    }
    target = f"/projects/{project['id']}"
    assert client.put(target + "/constraints", json=settings).is_success
    assert client.put(target + f"/scenes/{scene}/constraints", json=settings).is_success
    for route in routes:
        response = client.post(route, json={"scene_id": scene, "constraints": settings})
        assert response.status_code == 409, (route, response.text)
        assert str(project["id"]) in response.json()["detail"]
    retrieve.assert_not_called()
    detect.assert_not_called()


def test_inline_override_reaches_retrieval_prompt_and_validation(client, monkeypatch):
    project, _, scene = _setup(client)
    url = f"/projects/{project['id']}/constraints"
    saved = {
        "confirm": True,
        "available_lenses": ["85mm"],
        "camera_movement_allowed": ["Static"],
        "high_angle_possible": False,
        "low_angle_possible": True,
    }
    assert client.put(url, json=saved).json()["confirmed"]
    retrieve = AsyncMock(return_value=[])
    model = AsyncMock(return_value=json.dumps(SHOTS))
    monkeypatch.setattr("oneshot.services.shot_service.retrieve_knowledge", retrieve)
    monkeypatch.setattr(shot_generator, "generate", model)
    result = client.post(
        "/shots/generate",
        json={
            "scene_id": scene,
            "constraints": {"available_lenses": ["50mm"]},
        },
    )
    assert result.status_code == 200, result.text
    assert len(result.json()["shots"]) == len(SHOTS)
    limits = retrieve.await_args.args[2]
    assert limits["available_lenses"] == ["50mm"]
    assert limits["camera_movement_allowed"] == ["Static"]
    assert limits["high_angle_possible"] is False
    assert limits["low_angle_possible"] is True
    assert json.dumps(limits, indent=2) in model.await_args.args[0]
    assert client.get(url).json()["available_lenses"] == ["85mm"]
    assert client.get(f"/scenes/{scene}/shots").json()[0]["constraint_warnings"]
