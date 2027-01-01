"""Production schedule persistence against disposable project data."""

from contextlib import contextmanager
from datetime import datetime, timedelta

import pymupdf
import pytest

from oneshot.db import get_session
from oneshot.db_models import ProductionSchedule, Shot


@pytest.mark.parametrize("count", [2, 48])
def test_call_sheet_pdf_preserves_confirmed_overnight_shooting_order(client, count):
    project_id = client.post("/projects", json={"name": "Kitchen & Courtyard"}).json()["id"]
    script = "\n\n".join(f"EXT. COURTYARD {index} - NIGHT\nJo waits." for index in range(1, count + 1))
    upload = client.post(
        f"/screenplays/projects/{project_id}/upload",
        files={"file": ("revised.txt", script.encode(), "text/plain")},
    )
    assert upload.status_code == 200, upload.text
    revision_id = upload.json()["id"]
    production_url = f"/screenplays/{revision_id}/production"
    export_url = production_url + "/call-sheet.pdf"
    scene_url = f"/screenplays/{revision_id}/scenes"
    before_scenes = client.get(scene_url).json()
    ids = [scene["id"] for scene in reversed(before_scenes["scenes"])]
    start = datetime.fromisoformat("2026-08-25T22:00:00+05:30")
    wrap = start + timedelta(hours=12)
    day = {"id": "night", "name": "Night / Day 1", "call": start.isoformat(), "scene_ids": ids, "confirmed": False}
    schedule = {"days": [day]}
    assert client.put(production_url, json={"version": 0, "schedule": schedule}).status_code == 200

    rows = []
    for index, scene_id in enumerate(ids):
        rows.append({
            "scene_id": scene_id, "start": (start + timedelta(minutes=index * 10)).isoformat(),
            "end": (start + timedelta(minutes=(index + 1) * 10)).isoformat(),
            "location": "Courtyard behind the kitchen with a long access path",
            "cast": [{"name": "Jo", "look": f"Look note {index + 1} · Blue jacket with wet cuffs and mud on boots"}],
            "exterior_night": True,
        })
    payload = {
        "version": 1, "day_id": "night", "time_zone": "Asia/Kolkata", "call": start.isoformat(),
        "wrap": wrap.isoformat(), "actor_calls": [{"name": "Jo", "time": start.isoformat()}], "scenes": rows,
    }
    assert client.post(export_url, json=payload).status_code == 409
    day["confirmed"] = True
    assert client.put(production_url, json={"version": 1, "schedule": schedule}).status_code == 200
    assert client.post(export_url, json=payload).status_code == 409
    payload["version"] = 2
    bad_order = client.post(export_url, json={**payload, "scenes": list(reversed(rows))})
    assert bad_order.status_code == 409
    before_schedule = client.get(production_url).json()

    response = client.post(export_url, json=payload)
    assert response.status_code == 200, response.text
    assert response.headers["content-type"] == "application/pdf"
    assert f"oneshot-project-{project_id}-Night-Day-1-call-sheet.pdf" in response.headers["content-disposition"]
    with pymupdf.open(stream=response.content, filetype="pdf") as pdf:
        pages = [page.get_text(flags=pymupdf.TEXTFLAGS_TEXT & ~pymupdf.TEXT_PRESERVE_LIGATURES) for page in pdf]
        assert len(pages) > 1 if count > 2 else len(pages) == 1
        assert all("Scene and location" in page for page in pages)
        text = " ".join(" ".join(pages).split())
        for from_plan in (
            "Kitchen & Courtyard", "revised.txt", "Asia/Kolkata", "Tue 2026-08-25 22:00",
            "Wed 2026-08-26 10:00", "Actor calls", "Jo", "Exterior night",
            f"Look note {count} · Blue jacket with wet cuffs and mud on boots",
        ):
            assert from_plan in text
        assert text.index(f"Scene {count} ·") < text.index("Scene 1 ·")

    assert client.get(production_url).json() == before_schedule
    assert client.get(scene_url).json() == before_scenes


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
    empty = {"version": 0, "schedule": {
        "actors": [], "locations": [], "scenes": [], "days": [], "equipment": [], "budget_currency": None,
        "scene_progress": [],
    }}
    assert client.get(endpoint).json() == empty

    window = {"start": "2026-08-25T22:00:00Z", "end": "2026-08-26T10:00:00Z"}
    day = {"id": "night-1", "name": "Day 1", "call": window["start"], "confirmed": True, "checklist": [], "budget": None}
    schedule = {
        "actors": [{"name": "Jo", "characters": ["Julie"], "availability": [window]}],
        "locations": [{"name": "Courtyard", "group": "House", "availability": [window], "night_windows": [window]}],
        "equipment": [{"name": "Camera A", "availability": [window]}],
        "budget_currency": None,
        "scene_progress": [],
        "scenes": [{"scene_id": second, "minutes": 45, "setup_minutes": 10, "travel_minutes": 0,
                    "look_change_minutes": 5, "looks": {"Jo": "Wet jacket"}, "equipment": ["Camera A"]}],
        "days": [{**day, "scene_ids": [second, first]}],
    }
    response = client.put(endpoint, json={"version": 0, "schedule": schedule})
    assert response.status_code == 200, response.text
    saved = {"version": 1, "schedule": schedule}
    assert response.json() == client.get(endpoint).json() == saved
    assert client.get(revision_endpoint).json() == empty
    invalid_equipment = {**schedule, "equipment": []}
    assert client.put(endpoint, json={"version": 1, "schedule": invalid_equipment}).status_code == 422

    assert client.put(endpoint, json={"version": 0, "schedule": schedule}).status_code == 409
    duplicated = {**schedule, "days": [*schedule["days"], {**day, "id": "night-2", "scene_ids": [first]}]}
    assert client.put(endpoint, json={"version": 1, "schedule": duplicated}).status_code == 422
    foreign = {**schedule, "days": [{**day, "scene_ids": [foreign_scene]}]}
    assert client.put(endpoint, json={"version": 1, "schedule": foreign}).status_code == 400
    assert client.get(endpoint).json() == saved

    checked_day = {**schedule["days"][0], "checklist": ["equipment:Camera A"]}
    progress = {**schedule, "days": [checked_day]}
    response = client.put(endpoint, json={"version": 1, "schedule": progress})
    assert response.status_code == 200, response.text
    assert client.get(endpoint).json() == {"version": 2, "schedule": progress}
    assert client.get(revision_endpoint).json() == empty
    budget_day = {**checked_day, "budget": {"cast_crew": 125050, "locations": None, "equipment": 0, "other": None}}
    budget = {**progress, "days": [budget_day]}
    assert client.put(endpoint, json={"version": 2, "schedule": budget}).status_code == 422
    budget["budget_currency"] = "INR"
    response = client.put(endpoint, json={"version": 2, "schedule": budget})
    assert response.status_code == 200, response.text
    assert client.get(endpoint).json() == {"version": 3, "schedule": budget}
    take = {"shot_ref": "02A", "number": 1, "result": "preferred", "note": "Clean action."}
    logged = {**budget, "scene_progress": [{"scene_id": second, "status": "complete", "takes": [take]}]}
    response = client.put(endpoint, json={"version": 3, "schedule": logged})
    assert response.status_code == 200, response.text
    assert client.get(endpoint).json() == {"version": 4, "schedule": logged}

    moved = {**logged, "days": [
        {**budget_day, "scene_ids": [first], "confirmed": False},
        {**day, "id": "night-2", "name": "Day 2", "scene_ids": [second], "confirmed": False},
    ]}
    response = client.put(endpoint, json={"version": 4, "schedule": moved})
    assert response.status_code == 200, response.text
    assert client.get(endpoint).json() == {"version": 5, "schedule": moved}
    assert client.get(revision_endpoint).json() == empty
    assert client.get(scene_endpoint).json() == initial_scenes
    assert client.get(shot_endpoint).json() == initial_shots

    assert client.delete(f"/projects/{project_id}").status_code == 200
    with contextmanager(client.app.dependency_overrides[get_session])() as session:
        assert session.get(ProductionSchedule, screenplay_id) is None
