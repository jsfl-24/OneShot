"""Production schedule persistence against disposable project data."""

from contextlib import contextmanager

from oneshot.db import get_session
from oneshot.db_models import ProductionSchedule, Shot


def test_schedule_persists_by_revision_without_changing_scene_or_shot_order(client):
    project_id = client.post("/projects", json={"name": "Night shoot"}).json()["id"]
    script = b"INT. KITCHEN - NIGHT\nA cup falls.\n\nEXT. COURTYARD - NIGHT\nJo waits.\n"

    def upload(name):
        response = client.post(
            f"/screenplays/projects/{project_id}/upload",
            files={"file": (name, script, "text/plain")},
        )
        assert response.status_code == 200
        return response.json()["id"]

    screenplay_id = upload("first.txt")
    revision_id = upload("revision.txt")
    endpoint = f"/screenplays/{screenplay_id}/production"
    revision_endpoint = f"/screenplays/{revision_id}/production"
    scene_endpoint = f"/screenplays/{screenplay_id}/scenes"
    initial_scenes = client.get(scene_endpoint).json()
    first, second = [scene["id"] for scene in initial_scenes["scenes"]]
    foreign_scene = client.get(f"/screenplays/{revision_id}/scenes").json()["scenes"][0]["id"]
    with contextmanager(client.app.dependency_overrides[get_session])() as session:
        for position, number in [(1, 5), (2, 1)]:
            session.add(Shot(
                scene_id=first, position=position, shot_number=number, status="approved", duration=position * 3,
                shot_type="Wide", camera_angle="Eye Level", lens="35mm", camera_movement="Static",
                action="Cup falls", visual_description="Kitchen table",
            ))
        session.commit()
    shot_endpoint = f"/scenes/{first}/shots"
    initial_shots = client.get(shot_endpoint).json()
    assert len(initial_shots) == 2
    empty = {"version": 0, "schedule": {"actors": [], "locations": [], "scenes": [], "days": []}}
    assert client.get(endpoint).json() == empty

    window = {"start": "2026-08-25T22:00:00Z", "end": "2026-08-26T10:00:00Z"}
    day = {"id": "night-1", "name": "Day 1", "call": window["start"], "confirmed": False}
    schedule = {
        "actors": [{"name": "Jo", "characters": ["Julie"], "availability": [window]}],
        "locations": [{"name": "Courtyard", "group": "House", "availability": [window], "night_windows": [window]}],
        "scenes": [{"scene_id": second, "minutes": 45, "setup_minutes": 10, "travel_minutes": 0,
                    "look_change_minutes": 5, "looks": {"Jo": "Wet jacket"}}],
        "days": [{**day, "scene_ids": [second, first]}],
    }
    response = client.put(endpoint, json={"version": 0, "schedule": schedule})
    assert response.status_code == 200, response.text
    saved = {"version": 1, "schedule": schedule}
    assert response.json() == client.get(endpoint).json() == saved
    assert client.get(revision_endpoint).json() == empty

    assert client.put(endpoint, json={"version": 0, "schedule": schedule}).status_code == 409
    duplicated = {**schedule, "days": [*schedule["days"], {**day, "id": "night-2", "scene_ids": [first]}]}
    assert client.put(endpoint, json={"version": 1, "schedule": duplicated}).status_code == 422
    foreign = {**schedule, "days": [{**day, "scene_ids": [foreign_scene]}]}
    assert client.put(endpoint, json={"version": 1, "schedule": foreign}).status_code == 400
    assert client.get(endpoint).json() == saved
    assert client.get(scene_endpoint).json() == initial_scenes
    assert client.get(shot_endpoint).json() == initial_shots

    assert client.delete(f"/projects/{project_id}").status_code == 200
    with contextmanager(client.app.dependency_overrides[get_session])() as session:
        assert session.get(ProductionSchedule, screenplay_id) is None
