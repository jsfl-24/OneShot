"""API tests for shot generation and persistence."""

import base64
import json
from contextlib import contextmanager
from pathlib import Path

import httpx
import pymupdf
import pytest

from oneshot.ai import shot_generator, storyboard, storyboard_image
from oneshot.config import settings
from oneshot.db import get_session
from oneshot.db_models import AlternateShotPlan, Scene, Shot

FIXTURES = Path(__file__).parent / "fixtures"
SHOTS = json.loads((FIXTURES / "sample_shots.json").read_text(encoding="utf-8"))


def _upload(client, filename="tests/fixtures/sample_screenplay.txt", fname="sample.txt"):
    project = client.post("/projects", json={"name": "P"}).json()
    response = client.put(f"/projects/{project['id']}/constraints", json={
        "available_lenses": ["50mm"], "camera_movement_allowed": ["Static"],
        "high_angle_possible": False, "low_angle_possible": False, "confirm": True,
    })
    assert response.json()["confirmed"]
    with open(filename, "rb") as fh:
        upload = client.post(
            f"/screenplays/projects/{project['id']}/upload",
            files={"file": (fname, fh, "text/plain")},
        ).json()
    return project, upload


def _first_scene(client, upload):
    return client.get(f"/screenplays/{upload['id']}/scenes").json()["scenes"][0]


async def _mock_shots(monkeypatch, payload=SHOTS):
    async def fake_generate(prompt, **kwargs):
        return json.dumps(payload)

    monkeypatch.setattr(shot_generator, "generate", fake_generate)


async def test_generate_shots_persists_and_returns_plan(client, monkeypatch):
    await _mock_shots(monkeypatch)
    _, upload = _upload(client)
    scene = _first_scene(client, upload)

    response = client.post("/shots/generate", json={"scene_id": scene["id"]})
    assert response.status_code == 200
    body = response.json()
    assert body["scene_id"] == scene["id"]
    assert body["scene_heading"] == scene["heading"]
    assert len(body["shots"]) == 3
    assert body["warnings"] == []

    shot = body["shots"][0]
    assert shot["shot_number"] == 1
    assert shot["ref"] == "Scene 01 - Shot 01"
    assert shot["status"] == "draft"
    # Auto continuity link referencing the previous shot by number
    assert "Scene 01 - Shot 01" in body["shots"][1]["continuity_notes"]

    persisted = client.get(f"/scenes/{scene['id']}/shots").json()
    assert len(persisted) == 3
    assert persisted[0]["id"] == shot["id"]


async def test_change_review_refreshes_only_separate_drafts(client, monkeypatch):
    prompts = []

    async def fake_generate(prompt, **kwargs):
        prompts.append(prompt)
        return json.dumps(SHOTS if len(prompts) == 1 else SHOTS[1:])

    monkeypatch.setattr(shot_generator, "generate", fake_generate)
    project, upload = _upload(client)
    scene_id = _first_scene(client, upload)["id"]
    entries = f"/projects/{project['id']}/bible/entries"
    review = f"/projects/{project['id']}/scenes/{scene_id}/breakdown/change-review"
    plans = f"/shots/scenes/{scene_id}/plans"
    canonical = f"/scenes/{scene_id}/shots"
    entry = client.post(entries, json={"category": "visual_style", "name": "Blue practical"}).json()
    generated = client.post("/shots/generate", json={"scene_id": scene_id})
    assert generated.is_success, generated.text
    first, second, _ = generated.json()["shots"]
    assert client.post(f"/shots/{first['id']}/approve").is_success
    assert client.patch(f"/shots/{second['id']}", json={"director_notes": "Keep this manual edit"}).is_success
    original = client.get(canonical).json()
    assert client.get(review).json()["generation_review"][0]["status"] == "current"
    assert "Blue practical" not in prompts[0]
    assert client.post(f"{plans}/refresh").status_code == 409

    approved = client.post(f"{entries}/{entry['id']}/approve", json={"expected_version": entry["version"]})
    assert approved.is_success, approved.text
    history = client.get(review).json()["generation_review"]
    assert history[0]["status"] == "stale"
    assert "Blue practical" in history[0]["reasons"][0]
    refreshed = client.post(f"{plans}/refresh")
    assert refreshed.status_code == 201, refreshed.text
    plan_id = refreshed.json()["id"]
    assert "Blue practical" in prompts[1]
    alternate = client.get(f"{plans}/{plan_id}").json()
    assert [shot["id"] for shot in alternate] == [first["id"], -1, -2]
    assert client.get(canonical).json() == original
    assert [(row["plan_id"], row["status"]) for row in client.get(review).json()["generation_review"]] == [
        (None, "stale"), (plan_id, "current"),
    ]


async def test_generate_shots_404_on_missing_scene(client, monkeypatch):
    await _mock_shots(monkeypatch)
    response = client.post("/shots/generate", json={"scene_id": 999999})
    assert response.status_code == 404


async def test_generate_shots_conflicts_without_replace(client, monkeypatch):
    await _mock_shots(monkeypatch)
    _, upload = _upload(client)
    scene = _first_scene(client, upload)
    first = client.post("/shots/generate", json={"scene_id": scene["id"]})
    assert first.status_code == 200

    second = client.post("/shots/generate", json={"scene_id": scene["id"]})
    assert second.status_code == 409

    third = client.post(
        "/shots/generate",
        json={"scene_id": scene["id"], "replace_existing": True},
    )
    assert third.status_code == 200
    assert len(third.json()["shots"]) == 3


async def test_generate_shots_502_on_provider_error(client, monkeypatch):
    request = httpx.Request("POST", "http://localhost:11434/api/generate")
    response = httpx.Response(500, request=request)

    async def failing_generate(prompt, **kwargs):
        raise httpx.HTTPStatusError("boom", request=request, response=response)

    monkeypatch.setattr(shot_generator, "generate", failing_generate)
    _, upload = _upload(client)
    scene = _first_scene(client, upload)
    result = client.post("/shots/generate", json={"scene_id": scene["id"]})
    assert result.status_code == 502


async def test_generate_shots_504_on_timeout(client, monkeypatch):
    async def timing_out_generate(prompt, **kwargs):
        raise httpx.ReadTimeout("timed out")

    monkeypatch.setattr(shot_generator, "generate", timing_out_generate)
    _, upload = _upload(client)
    scene = _first_scene(client, upload)
    result = client.post("/shots/generate", json={"scene_id": scene["id"]})
    assert result.status_code == 504
    assert "timed out" in result.json()["detail"]


async def test_generate_shots_reports_rejected_shot(client, monkeypatch):
    bad = dict(SHOTS[0], lens="35mm")  # The director selected only 50mm.
    await _mock_shots(monkeypatch, payload=[bad, SHOTS[0]])
    _, upload = _upload(client)
    scene = _first_scene(client, upload)

    response = client.post("/shots/generate", json={"scene_id": scene["id"]})
    assert response.status_code == 200
    body = response.json()
    assert len(body["shots"]) == 1  # violating shot excluded
    assert any("rejected" in warning and "35mm" in warning for warning in body["warnings"])


async def test_generate_shots_respects_inline_constraints(client, monkeypatch):
    shot = dict(SHOTS[0], lens="85mm")
    await _mock_shots(monkeypatch, payload=[shot])
    _, upload = _upload(client)
    scene = _first_scene(client, upload)

    response = client.post(
        "/shots/generate",
        json={"scene_id": scene["id"], "constraints": {"available_lenses": ["85mm"]}},
    )
    assert response.status_code == 200
    assert len(response.json()["shots"]) == 1


async def test_generate_shots_accepts_type_alias_for_shot_type(client, monkeypatch):
    aliased = [
        {("type" if k == "shot_type" else k): v for k, v in shot.items()} for shot in SHOTS
    ]
    await _mock_shots(monkeypatch, payload=aliased)
    _, upload = _upload(client)
    scene = _first_scene(client, upload)

    response = client.post("/shots/generate", json={"scene_id": scene["id"]})
    assert response.status_code == 200
    body = response.json()
    assert body["warnings"] == []
    assert [s["shot_type"] for s in body["shots"]] == [s["shot_type"] for s in SHOTS]

    persisted = client.get(f"/scenes/{scene['id']}/shots").json()
    assert [s["shot_type"] for s in persisted] == ["Wide", "Medium Close-Up", "Medium"]


async def test_batch_generate_shots_for_all_scenes(client, monkeypatch):
    await _mock_shots(monkeypatch)
    _, upload = _upload(client)
    scenes = client.get(f"/screenplays/{upload['id']}/scenes").json()["scenes"]
    response = client.post(f"/screenplays/{upload['id']}/generate-shots", json={})
    assert response.status_code == 200
    plans = response.json()
    assert len(plans) == len(scenes)
    assert all(len(plan["shots"]) == 3 for plan in plans)


async def test_batch_generate_shots_stream_emits_progress(client, monkeypatch):
    await _mock_shots(monkeypatch)
    _, upload = _upload(client)
    response = client.post(f"/screenplays/{upload['id']}/generate-shots-stream", json={})
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/event-stream")
    body = response.text
    assert "event: progress" in body
    assert "generating_shots" in body
    assert "event: complete" in body


async def test_full_pipeline_can_generate_shots(client, monkeypatch):
    from oneshot.ai import scene_analyzer, scene_detector_llm, screenplay_analyzer

    async def fake_detect(prompt, **kwargs):
        return json.dumps({"scenes": []})

    async def fake_analyze(prompt, **kwargs):
        return json.dumps(
            {
                "characters": ["JANE", "MARK"],
                "actions": ["Action here."],
                "dialogue": [],
                "narrative_context": "Context.",
            }
        )

    async def fake_screenplay_analyze(prompt, **kwargs):
        return json.dumps(
            {
                "one_liner": "A short film.",
                "genre": "Drama",
                "story_abstract": "A dramatic encounter.",
                "characters": ["JANE", "MARK"],
            }
        )

    monkeypatch.setattr(scene_detector_llm, "generate", fake_detect)
    monkeypatch.setattr(scene_analyzer, "generate", fake_analyze)
    monkeypatch.setattr(screenplay_analyzer, "generate", fake_screenplay_analyze)
    await _mock_shots(monkeypatch)

    _, upload = _upload(client)
    response = client.post(
        f"/screenplays/{upload['id']}/full-pipeline", params={"generate_shots": True}
    )
    assert response.status_code == 200
    scenes = response.json()["scenes"]
    assert all(s["analyzed"] for s in scenes)

    total = 0
    for scene in scenes:
        total += len(client.get(f"/scenes/{scene['id']}/shots").json())
    assert total == len(scenes) * 3


# --- Phase 5: shot editing, deletion, reordering, approval ---


def _generate(client, scene, **overrides):
    payload = {"scene_id": scene["id"], **overrides}
    response = client.post("/shots/generate", json=payload)
    assert response.status_code == 200
    return response.json()


async def test_draft_table_single_and_bulk_edit_preserves_approved_shot(client, monkeypatch):
    await _mock_shots(monkeypatch)
    _, upload = _upload(client)
    scene_id = _first_scene(client, upload)["id"]
    shots_url = f"/scenes/{scene_id}/shots"
    edit_url = f"/shots/scenes/{scene_id}/drafts"
    shots = _generate(client, {"id": scene_id})["shots"]
    assert client.post(f"/shots/{shots[0]['id']}/approve").status_code == 200
    before = client.get(shots_url).json()

    single = client.patch(edit_url, json={"shot_ids": [shots[1]["id"]], "changes": {"action": "New action"}})
    assert single.status_code == 200
    assert single.json() == [before[0], {**before[1], "action": "New action"}, before[2]]
    bulk = client.patch(edit_url, json={"shot_ids": [shot["id"] for shot in shots[1:]], "changes": {"duration": 21}})
    assert bulk.status_code == 200
    expected = [before[0], {**single.json()[1], "duration": 21}, {**before[2], "duration": 21}]
    assert bulk.json() == client.get(shots_url).json() == expected

    blocked = client.patch(edit_url, json={"shot_ids": [shots[1]["id"], shots[0]["id"]], "changes": {"duration": 22}})
    assert blocked.status_code == 409
    assert client.get(shots_url).json() == expected


async def test_draft_table_bulk_edit_rolls_back_when_later_shot_fails_validation(client, monkeypatch):
    await _mock_shots(monkeypatch)
    _, upload = _upload(client)
    scene = _first_scene(client, upload)
    shots = _generate(client, scene)["shots"]
    with contextmanager(client.app.dependency_overrides[get_session])() as session:
        legacy = session.get(Shot, shots[2]["id"])
        legacy.action = ""
        session.commit()

    shots_url = f"/scenes/{scene['id']}/shots"
    before = client.get(shots_url).json()
    response = client.patch(
        f"/shots/scenes/{scene['id']}/drafts",
        json={"shot_ids": [shot["id"] for shot in shots[1:]], "changes": {"duration": 21}},
    )
    assert response.status_code == 400
    assert "action must not be empty" in response.json()["detail"]
    assert client.get(shots_url).json() == before


@pytest.mark.parametrize("alternate", [False, True], ids=["main", "alternate"])
@pytest.mark.parametrize("field", ["lighting_notes", "director_notes"])
async def test_shot_notes_save_edit_and_clear_only_in_selected_plan(client, monkeypatch, alternate, field):
    await _mock_shots(monkeypatch)
    _, upload = _upload(client)
    scene = _first_scene(client, upload)
    scene_id = scene["id"]
    shots = _generate(client, scene)["shots"]
    assert client.post(f"/shots/{shots[0]['id']}/approve").status_code == 200
    main_url = f"/scenes/{scene_id}/shots"
    main_before = client.get(main_url).json()
    route = f"/shots/scenes/{scene_id}"
    plan = client.post(route + "/plans", json={"name": "Night lighting"}).json()
    alternate_url = f"{route}/plans/{plan['id']}"
    alternate_before = client.get(alternate_url).json()
    read_url, patch_url = (alternate_url, alternate_url) if alternate else (main_url, route)
    before = alternate_before if alternate else main_before
    approved, draft, untouched = before

    rejected = client.patch(patch_url + "/drafts", json={
        "shot_ids": [approved["id"]], "changes": {field: "Keep the lamp in frame."},
    })
    assert rejected.status_code == 409
    assert client.get(read_url).json() == before
    for note in ("Hold on Maya.\nLeave room for the cutaway.", "Keep the cup in frame.", "  ", None):
        edited = client.patch(patch_url + "/drafts", json={
            "shot_ids": [draft["id"]], "changes": {field: note},
        })
        assert edited.status_code == 200
        assert edited.json() == client.get(read_url).json() == [
            approved, {**draft, field: (note or "").strip() or None}, untouched,
        ]
        if alternate:
            assert client.get(main_url).json() == main_before
        else:
            assert client.get(alternate_url).json() == alternate_before


@pytest.mark.parametrize("alternate", [False, True], ids=["main", "alternate"])
async def test_camera_preset_applies_atomically_with_constraints(client, monkeypatch, alternate):
    await _mock_shots(monkeypatch)
    project, upload = _upload(client)
    scene = _first_scene(client, upload)
    scene_id = scene["id"]
    main_url = f"/scenes/{scene_id}/shots"
    route = f"/shots/scenes/{scene_id}"
    shots = _generate(client, scene)["shots"]
    assert client.post(f"/shots/{shots[0]['id']}/approve").status_code == 200
    with contextmanager(client.app.dependency_overrides[get_session])() as session:
        session.get(Shot, shots[2]["id"]).visual_description = "A high angle shot reveals the room."
        session.commit()

    main_before = client.get(main_url).json()
    read_url = main_url
    if alternate:
        plan = client.post(route + "/plans", json={"name": "Coverage"}).json()
        route += f"/plans/{plan['id']}"
        read_url = route
    before = client.get(read_url).json()
    approved, first, last = before

    catalog = client.get("/shots/presets").json()
    preset = next(item["key"] for item in catalog if item["label"] == "Wide · 24 mm · Static")
    payload = {"shot_ids": [first["id"], last["id"]], "preset": preset}
    edit_url = route + "/drafts"

    rejected = client.patch(edit_url, json=payload)
    assert rejected.status_code == 409
    assert "available lenses" in rejected.json()["detail"]
    assert client.get(read_url).json() == before
    constraints = f"/projects/{project['id']}/constraints"
    assert client.put(constraints, json={"available_lenses": ["24mm", "50mm"]}).status_code == 200
    before = client.get(read_url).json()
    rejected = client.patch(edit_url, json=payload)
    assert rejected.status_code == 409
    assert "high angle" in rejected.json()["detail"]
    assert client.get(read_url).json() == before

    assert client.put(constraints, json={"high_angle_possible": True}).status_code == 200
    before = client.get(read_url).json()
    approved = before[0]
    assert client.patch(edit_url, json={**payload, "shot_ids": [first["id"], approved["id"]]}).status_code == 409
    assert client.patch(edit_url, json={**payload, "changes": {"lens": "50mm"}}).status_code == 422
    assert client.get(read_url).json() == before
    edited = client.patch(edit_url, json=payload)
    assert edited.status_code == 200
    camera = {"shot_type": "Wide", "camera_angle": "Eye Level", "lens": "24mm", "camera_movement": "Static"}
    assert edited.json() == [approved, *[{**draft, **camera} for draft in before[1:]]]
    assert client.get(read_url).json() == edited.json()
    if alternate:
        canonical = client.get(main_url).json()
        # Constraint warnings may change because constraints were updated.
        assert [shot["lens"] for shot in canonical] == [shot["lens"] for shot in main_before]


async def test_alternate_plans_isolate_draft_edits_and_order(client, monkeypatch):
    await _mock_shots(monkeypatch)
    project, upload = _upload(client)
    scene = _first_scene(client, upload)
    scene_id = scene["id"]
    main_url = f"/scenes/{scene_id}/shots"
    base = f"/shots/scenes/{scene_id}/plans"
    assert client.post(base, json={"name": "No drafts yet"}).status_code == 409
    shots = _generate(client, scene)["shots"]
    assert client.post(f"/shots/{shots[0]['id']}/approve").status_code == 200
    main = client.get(main_url).json()
    first = client.post(base, json={"name": "Handheld coverage"})
    second = client.post(base, json={"name": "Locked coverage"})
    assert first.status_code == second.status_code == 201
    first, second = first.json(), second.json()
    assert client.get(base).json() == [first, second]
    alternate = f"{base}/{first['id']}"
    other = f"{base}/{second['id']}"
    before = client.get(alternate).json()
    assert before[0] == main[0]
    assert client.get(other).json() == before
    assert [shot["id"] for shot in before[1:]] == [-shot["id"] for shot in main[1:]]
    draft_ids = [shot["id"] for shot in before[1:]]

    blocked = client.patch(alternate + "/drafts", json={
        "shot_ids": [*draft_ids, main[0]["id"]], "changes": {"duration": 21},
    })
    assert blocked.status_code == 409
    assert client.put(alternate + "/reorder", json={"shot_ids": [draft_ids[0], main[0]["id"]]}).status_code == 400
    assert client.get(alternate).json() == before
    edit = client.patch(alternate + "/drafts", json={"shot_ids": draft_ids, "changes": {"duration": 21}})
    assert edit.status_code == 200
    assert edit.json() == [before[0], *[{**shot, "duration": 21} for shot in before[1:]]]
    reorder = client.put(alternate + "/reorder", json={"shot_ids": draft_ids[::-1]})
    assert reorder.status_code == 200
    assert reorder.json()[0] == main[0]
    assert [shot["id"] for shot in reorder.json()[1:]] == draft_ids[::-1]
    assert client.get(alternate).json() == reorder.json()
    assert client.get(other).json() == before
    assert client.get(main_url).json() == main

    # The alternate preserves its snapshot even when main approves that slot.
    assert client.post(f"/shots/{main[1]['id']}/approve").status_code == 200
    approved = [shot for shot in client.get(main_url).json() if shot["status"] == "approved"]
    updated = client.get(alternate).json()
    assert [shot for shot in updated if shot["status"] == "approved"] == approved
    assert len({shot["position"] for shot in updated}) == len(updated)

    assert client.patch(alternate, json={"name": " Pickups "}).json() == {**first, "name": "Pickups"}
    assert client.delete(alternate).status_code == 204
    assert client.get(base).json() == [second]
    assert client.get(alternate).status_code == 404
    assert client.delete(f"/projects/{project['id']}").status_code == 200
    with contextmanager(client.app.dependency_overrides[get_session])() as session:
        assert session.get(AlternateShotPlan, second["id"]) is None


async def test_patch_shot_updates_editable_fields(client, monkeypatch):
    await _mock_shots(monkeypatch)
    _, upload = _upload(client)
    scene = _first_scene(client, upload)
    shot = _generate(client, scene)["shots"][0]

    response = client.patch(
        f"/shots/{shot['id']}",
        json={
            "duration": 9,
            "action": "JANE slides a cold cup across the table.",
            "director_notes": "let the silence sit",
            "status": "approved",
        },
    )

    assert response.status_code == 200
    body = response.json()
    assert body["duration"] == 9
    assert body["action"] == "JANE slides a cold cup across the table."
    assert body["director_notes"] == "let the silence sit"
    assert body["status"] == "draft"  # approval is only via /approve
    assert body["shot_number"] == shot["shot_number"]
    assert body["ref"] == shot["ref"]

    persisted = client.get(f"/shots/{shot['id']}").json()
    assert persisted["duration"] == 9
    assert persisted["status"] == "draft"


async def test_patch_shot_empty_body_is_noop(client, monkeypatch):
    await _mock_shots(monkeypatch)
    _, upload = _upload(client)
    scene = _first_scene(client, upload)
    shot = _generate(client, scene)["shots"][0]

    response = client.patch(f"/shots/{shot['id']}", json={})
    assert response.status_code == 200
    assert response.json()["duration"] == shot["duration"]


async def test_patch_shot_invalid_duration_returns_400(client, monkeypatch):
    await _mock_shots(monkeypatch)
    _, upload = _upload(client)
    scene = _first_scene(client, upload)
    shot = _generate(client, scene)["shots"][0]

    response = client.patch(f"/shots/{shot['id']}", json={"duration": 0})
    assert response.status_code == 400
    assert "duration" in response.json()["detail"]
    # the failed update must not be persisted
    assert client.get(f"/shots/{shot['id']}").json()["duration"] == shot["duration"]


async def test_patch_shot_empty_lens_returns_400(client, monkeypatch):
    await _mock_shots(monkeypatch)
    _, upload = _upload(client)
    scene = _first_scene(client, upload)
    shot = _generate(client, scene)["shots"][0]

    response = client.patch(f"/shots/{shot['id']}", json={"lens": "  "})
    assert response.status_code == 400
    assert "lens" in response.json()["detail"]


async def test_patch_shot_constraint_violation_returns_409(client, monkeypatch):
    await _mock_shots(monkeypatch)
    _, upload = _upload(client)
    scene = _first_scene(client, upload)
    shot = _generate(client, scene)["shots"][0]

    response = client.patch(f"/shots/{shot['id']}", json={"lens": "35mm"})
    assert response.status_code == 409
    assert "35mm" in response.json()["detail"]


async def test_patch_shot_missing_returns_404(client):
    response = client.patch("/shots/999999", json={"duration": 4})
    assert response.status_code == 404


async def test_delete_draft_renumbers_and_rebuilds_continuity(client, monkeypatch):
    await _mock_shots(monkeypatch)
    _, upload = _upload(client)
    scene = _first_scene(client, upload)
    shots = _generate(client, scene)["shots"]

    response = client.delete(f"/shots/{shots[1]['id']}")
    assert response.status_code == 204

    remaining = client.get(f"/scenes/{scene['id']}/shots").json()
    assert [shot["shot_number"] for shot in remaining] == [1, 2]
    assert [shot["ref"] for shot in remaining] == [
        "Scene 01 - Shot 01",
        "Scene 01 - Shot 02",
    ]
    survivor = remaining[1]
    assert "[auto]" in survivor["continuity_notes"]
    assert "Scene 01 - Shot 01" in survivor["continuity_notes"]
    # the deleted shot number must not be referenced anymore
    assert "Shot 03" not in survivor["continuity_notes"]


async def test_delete_approved_shot_is_protected(client, monkeypatch):
    await _mock_shots(monkeypatch)
    _, upload = _upload(client)
    scene = _first_scene(client, upload)
    shots = _generate(client, scene)["shots"]

    assert client.post(f"/shots/{shots[0]['id']}/approve").status_code == 200

    response = client.delete(f"/shots/{shots[0]['id']}")
    assert response.status_code == 409
    assert "approved" in response.json()["detail"]
    assert client.get(f"/shots/{shots[0]['id']}").status_code == 200


async def test_storyboard_image_is_optional_local_and_preserves_approved_plan(client, monkeypatch):
    await _mock_shots(monkeypatch)
    _, upload = _upload(client)
    scene = _first_scene(client, upload)
    shot = _generate(client, scene)["shots"][0]
    shot_url = f"/shots/{shot['id']}"
    url = f"{shot_url}/storyboard/image"
    prompt = {"prompt": "A wide studio frame", "negative_prompt": "Blur"}
    monkeypatch.setattr(settings, "STORYBOARD_IMAGE_URL", "")
    assert client.post(url, json=prompt).status_code == 409
    assert client.post(f"{shot_url}/approve").json()["status"] == "approved"
    before = client.get(f"/scenes/{scene['id']}/shots").json()
    assert client.post(url, json=prompt).status_code == 503
    monkeypatch.setattr(settings, "STORYBOARD_IMAGE_URL", "http://192.0.2.1:7860")
    assert client.post(url, json=prompt).status_code == 503
    monkeypatch.setattr(settings, "STORYBOARD_IMAGE_URL", "http://127.0.0.1:7860")

    pixmap = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 8, 8), False)
    pixmap.clear_with(120)
    encoded = base64.b64encode(pixmap.tobytes("png")).decode()
    corrupt_png = base64.b64encode(b"\x89PNG\r\n\x1a\n").decode()
    outputs = iter([["not an image"], [corrupt_png], [encoded]])

    def respond(request):
        assert str(request.url) == "http://127.0.0.1:7860/sdapi/v1/txt2img"
        payload = json.loads(request.content)
        assert payload["prompt"] == prompt["prompt"]
        assert payload["negative_prompt"] == prompt["negative_prompt"]
        assert payload["save_images"] is False
        return httpx.Response(200, json={"images": next(outputs)})

    client_factory = httpx.AsyncClient

    def local_client(**kwargs):
        assert kwargs["trust_env"] is False
        return client_factory(transport=httpx.MockTransport(respond), **kwargs)

    monkeypatch.setattr(storyboard_image.httpx, "AsyncClient", local_client)
    assert client.post(url, json=prompt).status_code == 502
    assert client.post(url, json=prompt).status_code == 502
    assert client.get(f"/scenes/{scene['id']}/shots").json() == before
    result = client.post(url, json=prompt)
    assert result.status_code == 200
    assert result.headers["content-type"] == "image/png"
    assert pymupdf.Pixmap(result.content).width == 8
    assert client.get(f"/scenes/{scene['id']}/shots").json() == before


async def test_storyboard_prompt_uses_only_approved_shots_and_is_read_only(client, monkeypatch):
    await _mock_shots(monkeypatch)
    _, upload = _upload(client)
    scene = _first_scene(client, upload)
    shot = _generate(client, scene)["shots"][0]
    url = f"/shots/{shot['id']}"
    calls = []
    outputs = iter(['{"prompt":" "}', '{"prompt":"Wide studio frame","negative_prompt":"Blur"}'])

    async def generate(prompt, **kwargs):
        calls.append((prompt, kwargs))
        return next(outputs)

    monkeypatch.setattr(storyboard, "generate", generate)
    assert client.post(f"{url}/storyboard").status_code == 409
    assert not calls
    approved = client.post(f"{url}/approve").json()
    assert approved["status"] == "approved"
    before = client.get(f"/scenes/{scene['id']}/shots").json()

    assert client.post(f"{url}/storyboard").status_code == 502
    assert client.get(f"/scenes/{scene['id']}/shots").json() == before
    response = client.post(f"{url}/storyboard")
    assert response.status_code == 200, response.json()
    assert response.json() == {
        "shot_id": shot["id"], "prompt": "Wide studio frame", "negative_prompt": "Blur",
    }
    assert calls[-1][1]["provider"] == "litert"
    assert shot["visual_description"] in calls[-1][0]
    assert client.get(f"/scenes/{scene['id']}/shots").json() == before


async def test_approved_context_preview_leaves_shot_plan_prompt_and_export_unchanged(
    client, monkeypatch,
):
    await _mock_shots(monkeypatch)
    project, upload = _upload(client)
    scene = _first_scene(client, upload)
    shot = _generate(client, scene)["shots"][0]
    assert client.post(f"/shots/{shot['id']}/approve").is_success
    prompts = []

    async def render(prompt, **kwargs):
        prompts.append((prompt, kwargs))
        return '{"prompt":"Wide studio frame"}'

    monkeypatch.setattr(storyboard, "generate", render)
    project_url = f"/projects/{project['id']}"
    shots_url = f"/scenes/{scene['id']}/shots"
    csv_url = f"{project_url}/approved-shots.csv"
    prompt_url = f"/shots/{shot['id']}/storyboard"
    before_shots = client.get(shots_url)
    before_csv = client.get(csv_url)
    before_prompt = client.post(prompt_url)
    assert before_shots.is_success and before_csv.is_success and before_prompt.is_success

    entries_url = f"{project_url}/bible/entries"
    note = "Use a cyan practical behind the counter."
    entry = client.post(entries_url, json={
        "category": "visual_style", "name": "Practical lighting", "description": note,
    }).json()
    entry_url = f"{entries_url}/{entry['id']}"
    approved = client.post(f"{entry_url}/approve", json={"expected_version": entry["version"]})
    assert approved.is_success
    context = client.get(f"{project_url}/scenes/{scene['id']}/breakdown/context")
    assert context.is_success, context.text
    assert note in context.text
    assert client.get(entry_url).json() == approved.json()
    assert client.get(shots_url).json() == before_shots.json()
    assert client.get(csv_url).content == before_csv.content
    assert client.post(prompt_url).json() == before_prompt.json()
    assert len(prompts) == 2 and prompts[0] == prompts[1]
    assert note not in prompts[1][0]


@pytest.mark.parametrize("corrected", [False, True])
async def test_storyboard_prompt_uses_resolved_scene_and_time(client, monkeypatch, corrected):
    await _mock_shots(monkeypatch)
    _, upload = _upload(client)
    scene = _first_scene(client, upload)
    if corrected:
        correction = {"setting": "EXT", "main_location": "Market square"}
        assert client.put(f"/scenes/{scene['id']}/location", json=correction).is_success
    shot = _generate(client, scene)["shots"][0]
    url = f"/shots/{shot['id']}"
    assert client.post(f"{url}/approve").is_success
    plan = f"/scenes/{scene['id']}/shots"
    before = client.get(plan).json()

    async def generate(prompt, **kwargs):
        context = json.loads(prompt.rsplit("\n", 1)[-1])
        assert "heading" not in context
        assert "camera_movement" not in context
        assert context["setting"] == ("EXT" if corrected else "INT")
        assert context["location"] == ("Market square" if corrected else "COFFEE SHOP")
        assert context["time_of_day"] == "DAY"
        for field in ("shot_type", "camera_angle", "lens", "characters", "visual_description"):
            assert context[field] == shot[field]
        return '{"prompt":"Daylight establishing frame"}'

    monkeypatch.setattr(storyboard, "generate", generate)
    response = client.post(f"{url}/storyboard")
    assert response.status_code == 200, response.json()
    assert response.json() == {
        "shot_id": shot["id"], "prompt": "Daylight establishing frame", "negative_prompt": None,
    }
    assert client.get(plan).json() == before


@pytest.mark.parametrize("change", ["approval", "time"])
async def test_storyboard_rejects_context_changed_during_generation(client, monkeypatch, change):
    await _mock_shots(monkeypatch)
    _, upload = _upload(client)
    scene = _first_scene(client, upload)
    shot = _generate(client, scene)["shots"][0]
    url = f"/shots/{shot['id']}"
    assert client.post(f"{url}/approve").is_success
    plan = f"/scenes/{scene['id']}/shots"
    expected = client.get(plan).json()

    async def generate(prompt, **kwargs):
        with contextmanager(client.app.dependency_overrides[get_session])() as other:
            if change == "approval":
                other.get(Shot, shot["id"]).status = "draft"
                expected[0]["status"] = "draft"
            else:
                other.get(Scene, scene["id"]).time_of_day = "NIGHT"
            other.commit()
        return '{"prompt":"Stale frame"}'

    monkeypatch.setattr(storyboard, "generate", generate)
    response = client.post(f"{url}/storyboard")
    assert response.status_code == 409, response.json()
    assert client.get(plan).json() == expected
    if change == "time":
        assert _first_scene(client, upload)["time_of_day"] == "NIGHT"


async def test_split_draft_preserves_duration_and_approved_shots(client, monkeypatch):
    await _mock_shots(monkeypatch)
    _, upload = _upload(client)
    scene = _first_scene(client, upload)
    first, second, *_ = _generate(client, scene)["shots"]
    approved_url = f"/shots/{first['id']}"
    approved = client.post(f"{approved_url}/approve").json()
    assert approved["status"] == "approved"
    assert client.post(f"{approved_url}/split").status_code == 409

    url = f"/shots/{second['id']}"
    assert client.patch(url, json={"duration": 1}).status_code == 200
    assert client.post(f"{url}/split").status_code == 400
    assert client.patch(url, json={"duration": 5}).status_code == 200
    scene_url = f"/scenes/{scene['id']}/shots"
    before = client.get(scene_url).json()
    response = client.post(f"{url}/split")
    assert response.status_code == 200, response.json()
    saved = response.json()
    left, right = saved[1:3]
    assert left["id"] == second["id"]
    assert left["duration"] == 2
    assert right["duration"] == 3
    assert left["status"] == right["status"] == "draft"
    assert right["id"] != left["id"]
    assert right["is_establishing"] is False
    assert client.get(approved_url).json() == approved
    assert client.get(scene_url).json() == saved

    undo_url = f"/shots/scenes/{scene['id']}/undo"
    assert client.patch(url, json={"duration": 4}).status_code == 200
    assert client.post(undo_url, json={"before": before, "expected": saved}).status_code == 409
    current = client.get(scene_url).json()
    response = client.post(undo_url, json={"before": before, "expected": current})
    assert response.status_code == 200, response.json()
    assert response.json() == before
    assert client.get(approved_url).json() == approved

    assert client.delete(url).status_code == 204
    current = client.get(scene_url).json()
    response = client.post(undo_url, json={"before": before, "expected": current})
    assert response.status_code == 200, response.json()
    assert response.json() == before


async def test_manual_shot_preserves_approved_shot(client, monkeypatch):
    await _mock_shots(monkeypatch)
    _, upload = _upload(client)
    scene = _first_scene(client, upload)
    shots = _generate(client, scene)["shots"]
    source = f"/shots/{shots[0]['id']}"
    approved = client.post(f"{source}/approve").json()
    assert approved["status"] == "approved"
    payload = {
        **{field: approved[field] for field in (
            "shot_type", "camera_angle", "lens", "camera_movement",
        )},
        "duration": 4, "is_establishing": False,
        "action": "Maya steps away.", "visual_description": "Maya crosses frame.",
        "status": "approved",
    }
    response = client.post(f"/shots/scenes/{scene['id']}", json=payload)
    assert response.status_code == 201, response.json()
    draft = response.json()
    assert draft["status"] == "draft"
    saved = client.get(f"/scenes/{scene['id']}/shots").json()
    assert saved[-1] == draft
    assert client.get(source).json() == approved


async def test_duplicate_approved_shot_appends_independent_draft(client, monkeypatch):
    await _mock_shots(monkeypatch)
    _, upload = _upload(client)
    scene = _first_scene(client, upload)
    shots = _generate(client, scene)["shots"]
    url = f"/shots/{shots[0]['id']}"
    approved = client.post(f"{url}/approve").json()
    assert approved["status"] == "approved"

    response = client.post(f"{url}/duplicate")
    assert response.status_code == 201
    copy = response.json()
    assert copy["status"] == "draft"
    assert copy["is_establishing"] is False
    assert copy["visual_description"] == approved["visual_description"]
    assert client.get(url).json() == approved
    saved = client.get(f"/scenes/{scene['id']}/shots").json()
    assert [item["id"] for item in saved] == [*(shot["id"] for shot in shots), copy["id"]]


async def test_delete_missing_shot_returns_404(client):
    assert client.delete("/shots/999999").status_code == 404


async def test_reorder_drafts_updates_numbers_and_continuity(client, monkeypatch):
    await _mock_shots(monkeypatch)
    _, upload = _upload(client)
    scene = _first_scene(client, upload)
    shots = _generate(client, scene)["shots"]

    reversed_ids = [shots[2]["id"], shots[0]["id"], shots[1]["id"]]
    response = client.put(
        f"/shots/{shots[0]['id']}/reorder", json={"shot_ids": reversed_ids}
    )
    assert response.status_code == 200

    body = response.json()
    assert [shot["id"] for shot in body] == reversed_ids
    assert [shot["shot_number"] for shot in body] == [1, 2, 3]
    assert [shot["ref"] for shot in body] == [
        "Scene 01 - Shot 01",
        "Scene 01 - Shot 02",
        "Scene 01 - Shot 03",
    ]
    # continuity was rebuilt for the new order, not the old one
    assert "[auto]" not in (body[0]["continuity_notes"] or "")
    assert "Scene 01 - Shot 01" in body[1]["continuity_notes"]
    assert "Scene 01 - Shot 02" in body[2]["continuity_notes"]

    persisted = client.get(f"/scenes/{scene['id']}/shots").json()
    assert [shot["id"] for shot in persisted] == reversed_ids


async def test_reorder_preserves_approved_shots(client, monkeypatch):
    await _mock_shots(monkeypatch)
    _, upload = _upload(client)
    scene = _first_scene(client, upload)
    shots = _generate(client, scene)["shots"]

    assert client.post(f"/shots/{shots[0]['id']}/approve").status_code == 200

    response = client.put(
        f"/shots/{shots[1]['id']}/reorder",
        json={"shot_ids": [shots[2]["id"], shots[1]["id"]]},
    )
    assert response.status_code == 200
    body = response.json()
    assert [shot["id"] for shot in body] == [
        shots[0]["id"],
        shots[2]["id"],
        shots[1]["id"],
    ]
    assert body[0]["shot_number"] == 1
    assert body[0]["status"] == "approved"


async def test_reorder_rejects_approved_shot_in_list(client, monkeypatch):
    await _mock_shots(monkeypatch)
    _, upload = _upload(client)
    scene = _first_scene(client, upload)
    shots = _generate(client, scene)["shots"]
    assert client.post(f"/shots/{shots[0]['id']}/approve").status_code == 200

    response = client.put(
        f"/shots/{shots[1]['id']}/reorder",
        json={"shot_ids": [shots[0]["id"], shots[1]["id"]]},
    )
    assert response.status_code == 400
    assert "approved" in response.json()["detail"]


async def test_reorder_rejects_foreign_scene_shot(client, monkeypatch):
    await _mock_shots(monkeypatch)
    _, upload = _upload(client)
    scenes = client.get(f"/screenplays/{upload['id']}/scenes").json()["scenes"]
    first = _generate(client, scenes[0])["shots"]
    second = _generate(client, scenes[1])["shots"]

    response = client.put(
        f"/shots/{first[0]['id']}/reorder",
        json={"shot_ids": [second[0]["id"], first[1]["id"], first[2]["id"]]},
    )
    assert response.status_code == 400
    assert "does not belong" in response.json()["detail"]


async def test_reorder_rejects_incomplete_or_duplicate_lists(client, monkeypatch):
    await _mock_shots(monkeypatch)
    _, upload = _upload(client)
    scene = _first_scene(client, upload)
    shots = _generate(client, scene)["shots"]

    incomplete = client.put(
        f"/shots/{shots[0]['id']}/reorder",
        json={"shot_ids": [shots[0]["id"], shots[1]["id"]]},
    )
    assert incomplete.status_code == 400

    duplicate = client.put(
        f"/shots/{shots[0]['id']}/reorder",
        json={"shot_ids": [shots[0]["id"], shots[0]["id"], shots[1]["id"]]},
    )
    assert duplicate.status_code == 400

    unknown = client.put(
        f"/shots/{shots[0]['id']}/reorder",
        json={"shot_ids": [shots[0]["id"], shots[1]["id"], 999999]},
    )
    assert unknown.status_code == 404


async def test_reorder_missing_anchor_returns_404(client):
    response = client.put("/shots/999999/reorder", json={"shot_ids": []})
    assert response.status_code == 404


async def test_approve_valid_shot(client, monkeypatch):
    await _mock_shots(monkeypatch)
    _, upload = _upload(client)
    scene = _first_scene(client, upload)
    shot = _generate(client, scene)["shots"][0]

    response = client.post(f"/shots/{shot['id']}/approve")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "approved"
    assert client.get(f"/shots/{shot['id']}").json()["status"] == "approved"


async def test_approve_constraint_violation_returns_409(client, monkeypatch):
    await _mock_shots(monkeypatch)
    _, upload = _upload(client)
    project = client.get("/projects").json()[0]
    scene = _first_scene(client, upload)
    shot = _generate(client, scene)["shots"][0]  # Static movement

    # Tighten project constraints so the existing draft is no longer filmable.
    constraints = client.put(
        f"/projects/{project['id']}/constraints",
        json={"camera_movement_allowed": ["Dolly"]},
    )
    assert constraints.status_code == 200

    response = client.post(f"/shots/{shot['id']}/approve")
    assert response.status_code == 409
    assert "camera movement" in response.json()["detail"]
    assert client.get(f"/shots/{shot['id']}").json()["status"] == "draft"


async def test_approve_twice_returns_409(client, monkeypatch):
    await _mock_shots(monkeypatch)
    _, upload = _upload(client)
    scene = _first_scene(client, upload)
    shot = _generate(client, scene)["shots"][0]

    assert client.post(f"/shots/{shot['id']}/approve").status_code == 200
    response = client.post(f"/shots/{shot['id']}/approve")
    assert response.status_code == 409


async def test_approve_missing_shot_returns_404(client):
    assert client.post("/shots/999999/approve").status_code == 404


async def test_shot_editing_workflow_end_to_end(client, monkeypatch):
    await _mock_shots(monkeypatch)
    _, upload = _upload(client)
    scene = _first_scene(client, upload)
    shots = _generate(client, scene)["shots"]
    first, second, third = shots

    edited = client.patch(
        f"/shots/{first['id']}",
        json={"duration": 7, "visual_description": "Wide, warm morning light."},
    )
    assert edited.status_code == 200

    assert client.delete(f"/shots/{third['id']}").status_code == 204

    reordered = client.put(
        f"/shots/{first['id']}/reorder",
        json={"shot_ids": [second["id"], first["id"]]},
    )
    assert reordered.status_code == 200
    assert [shot["id"] for shot in reordered.json()] == [second["id"], first["id"]]
    assert [shot["shot_number"] for shot in reordered.json()] == [1, 2]

    assert client.post(f"/shots/{second['id']}/approve").status_code == 409
    repair = client.patch(
        f"/shots/{second['id']}",
        json={"shot_type": "Wide", "is_establishing": True, "visual_description": "Coffee shop."},
    )
    assert repair.status_code == 200
    approved = client.post(f"/shots/{second['id']}/approve")
    assert approved.status_code == 200
    assert approved.json()["status"] == "approved"

    final = client.get(f"/scenes/{scene['id']}/shots").json()
    assert [shot["id"] for shot in final] == [second["id"], first["id"]]
    assert [shot["ref"] for shot in final] == [
        "Scene 01 - Shot 01",
        "Scene 01 - Shot 02",
    ]
    assert final[0]["status"] == "approved"
    assert final[1]["duration"] == 7
    assert "[auto]" in final[1]["continuity_notes"]
