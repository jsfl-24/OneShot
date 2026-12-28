"""Exercise Film Bible persistence with disposable projects and scene IDs."""

import asyncio
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager

from starlette.requests import Request

from oneshot.db import get_session
from oneshot.db_models import Scene, SceneElement
from oneshot.services import bible_suggestions
from oneshot.services.bible_service import suggestion_snapshot
from tests.test_api_constraints import _setup


def _entries(project_id):
    return f"/projects/{project_id}/bible/entries"


def _breakdown(project_id, scene_id):
    return f"/projects/{project_id}/scenes/{scene_id}/breakdown"


def test_suggestion_disconnect_cancels_pending_generation(client, monkeypatch):
    cancelled = False

    async def generate(*_):
        nonlocal cancelled
        try:
            await asyncio.Event().wait()
        finally:
            cancelled = True

    async def disconnected(_):
        return True

    monkeypatch.setattr(bible_suggestions, "suggest_scene_elements", generate)
    monkeypatch.setattr(Request, "is_disconnected", disconnected)
    response = client.post(f"{_breakdown(1, 1)}/suggestions")
    assert response.status_code == 499
    assert cancelled


def test_suggestion_save_requires_current_scene_and_keeps_approvals_separate(client):
    project, script, scene_id = _setup(client)
    project_id = project["id"]
    entries = _entries(project_id)
    breakdown = _breakdown(project_id, scene_id)
    scene_rows = client.get(f"/screenplays/{script['id']}/scenes").json()["scenes"]
    other_scene_id = scene_rows[1]["id"]
    quote = "Maya carries two brass keys."
    session_scope = contextmanager(client.app.dependency_overrides[get_session])
    with session_scope() as session:
        for ident in (scene_id, other_scene_id):
            scene = session.get(Scene, ident)
            scene.heading = "INT. HALL - DAY"
            scene.raw_text = quote
        session.commit()
        token = suggestion_snapshot(session.get(Scene, scene_id))

    saved_entry = client.post(entries, json={
        "category": "prop", "name": "Keys", "aliases": ["Brass key"],
    }).json()
    entry_url = f"{entries}/{saved_entry['id']}"
    assert client.post(f"{entry_url}/approve", json={"expected_version": 1}).is_success
    attach = {
        "entry_id": saved_entry["id"], "evidence": quote, "quantity": 2,
        "expected_source_snapshot": token, "source_kind": "screenplay",
    }
    assert client.post(_breakdown(project_id, other_scene_id), json=attach).status_code == 409
    assert client.post(breakdown, json={**attach, "quantity": 7}).status_code == 422
    invented = client.post(breakdown, json={**attach, "evidence": "Maya saw two brass keys."})
    assert invented.status_code == 422
    assert "Evidence must appear" in invented.json()["detail"]
    assert client.get(breakdown).json() == []
    response = client.post(breakdown, json=attach)
    assert response.is_success, response.text
    linked = response.json()
    assert linked["status"] == "draft"
    assert linked["approved_entry_version"] is None
    assert client.get(entry_url).json()["status"] == "approved"

    with session_scope() as session:
        scene = session.get(Scene, scene_id)
        scene.raw_text += "\nMaya opens the door."
        session.commit()
        fresh = suggestion_snapshot(scene)

    request = {
        "category": "prop", "name": "Brass keys", "retry_key": "accept-draft",
        "first_link": {
            "scene_id": scene_id, "source_kind": "screenplay", "quantity": 2,
            "evidence": quote, "expected_source_snapshot": token,
        },
    }
    response = client.post(entries, json=request)
    assert response.status_code == 409
    assert response.json()["detail"]["code"] == "stale_breakdown_suggestion"
    assert client.post(breakdown, json=attach).status_code == 409
    assert len(client.get(entries).json()) == 1
    request["first_link"]["expected_source_snapshot"] = fresh
    response = client.post(entries, json=request)
    assert response.is_success, response.text
    assert response.json()["status"] == "draft"
    assert response.json()["usage"][0]["status"] == "draft"
    assert response.json()["usage"][0]["quantity"] == 2
    assert len(client.get(breakdown).json()) == 2


def test_bible_entry_replay_version_and_link_lifecycle(client):
    project, script, first_id = _setup(client)
    project_id = project["id"]
    scenes = client.get(f"/screenplays/{script['id']}/scenes").json()["scenes"]
    second_id = scenes[1]["id"]
    entries = _entries(project_id)
    first_breakdown = _breakdown(project_id, first_id)
    second_breakdown = _breakdown(project_id, second_id)
    payload = {
        "category": "prop",
        "name": " Brass key ",
        "aliases": ["Clé"],
        "retry_key": "create-one-key",
        "first_link": {"scene_id": first_id, "quantity": 1, "notes": "Left hand"},
    }
    created = client.post(entries, json=payload)
    assert created.is_success, created.text
    entry = created.json()
    assert entry["name"] == "Brass key"
    assert entry["status"] == "draft"
    assert entry["version"] == 1
    assert "creation_key" not in entry
    assert "creation_payload" not in entry
    entry_url = f"{entries}/{entry['id']}"
    first = client.get(first_breakdown).json()[0]
    assert first["notes"] == "Left hand"
    assert first["quantity"] == 1
    assert first["source_snapshot"] is None
    assert first["entry_id"] == entry["id"]

    assert client.post(entries, json=payload).json()["id"] == entry["id"]
    assert client.post(entries, json={**payload, "name": "Other key"}).status_code == 409
    assert len(client.get(entries).json()) == 1

    second_attachment = {"entry_id": entry["id"], "notes": "In pocket"}
    second = client.post(second_breakdown, json=second_attachment).json()
    assert second["notes"] == "In pocket"
    assert client.post(second_breakdown, json={**second_attachment, "notes": "Changed"}).json() == second
    assert [link["scene_id"] for link in client.get(entry_url).json()["usage"]] == [first_id, second_id]
    assert [row["id"] for row in client.get(entries, params={"category": "prop", "query": "CLÉ"}).json()] == [
        entry["id"]
    ]
    assert client.get(entries, params={"category": "character"}).json() == []

    update = client.patch(entry_url, json={"expected_version": 1, "description": "Antique"})
    assert update.is_success, update.text
    assert update.json()["version"] == 2
    stale = client.patch(entry_url, json={"expected_version": 1, "description": "Stale"})
    assert stale.status_code == 409
    assert client.get(entry_url).json()["description"] == "Antique"
    assert client.patch(entry_url, json={"expected_version": 2, "status": "approved"}).status_code == 422

    second_url = f"{second_breakdown}/{second['id']}"
    link_update = client.patch(second_url, json={"expected_version": 1, "quantity": 2})
    assert link_update.json()["version"] == 2
    assert link_update.json()["notes"] == "In pocket"
    assert client.delete(second_url, params={"expected_version": 1}).status_code == 409
    in_use = client.delete(entry_url, params={"expected_version": 2})
    assert in_use.status_code == 409
    assert in_use.json()["detail"]["scene_ids"] == [first_id, second_id]
    assert client.delete(second_url, params={"expected_version": 2}).is_success
    assert client.get(second_breakdown).json() == []
    assert client.get(first_breakdown).json() == [first]
    assert client.delete(f"{first_breakdown}/{first['id']}", params={"expected_version": 1}).is_success
    assert client.delete(entry_url, params={"expected_version": 2}).is_success
    assert client.get(entries).json() == []


def test_bible_scope_and_atomic_first_link(client):
    left, script, scene_id = _setup(client)
    right, _, foreign_scene = _setup(client)
    project_id = left["id"]
    entries = _entries(project_id)
    payload = {"category": "character", "name": "Maya", "retry_key": "first-link"}
    invalid = client.post(entries, json={**payload, "first_link": {"scene_id": foreign_scene}})
    assert invalid.status_code == 404
    forged = client.post(entries, json={
        **payload, "first_link": {"scene_id": scene_id, "evidence": "Citation absent from script"},
    })
    assert forged.status_code == 422
    assert client.get(entries).json() == []

    heading = client.get(f"/screenplays/{script['id']}/scenes").json()["scenes"][0]["heading"]
    created = client.post(entries, json={
        **payload, "first_link": {"scene_id": scene_id, "source_kind": "screenplay", "evidence": heading},
    })
    assert created.is_success, created.text
    entry = created.json()
    current = client.get(_breakdown(project_id, scene_id)).json()[0]
    assert current["evidence"] == heading
    assert current["source_snapshot"]
    create_same_name = client.post(entries, json={"category": "character", "name": "Maya"})
    assert create_same_name.is_success
    assert create_same_name.json()["id"] != entry["id"]

    guessed_entry = f"{_entries(right['id'])}/{entry['id']}"
    assert client.get(guessed_entry).status_code == 404
    assert client.patch(guessed_entry, json={"expected_version": 1, "name": "Guess"}).status_code == 404
    assert client.get(_breakdown(project_id, foreign_scene)).status_code == 404
    attachment = client.post(_breakdown(right["id"], foreign_scene), json={"entry_id": entry["id"]})
    assert attachment.status_code == 404
    foreign_link = f"{_breakdown(right['id'], foreign_scene)}/{current['id']}"
    assert client.delete(foreign_link, params={"expected_version": 1}).status_code == 404
    assert client.get(_breakdown(project_id, scene_id)).json() == [current]


def test_concurrent_bible_creation_and_attachment_are_idempotent(client):
    project, script, first_scene = _setup(client)
    project_id = project["id"]
    entries = _entries(project_id)
    scenes = client.get(f"/screenplays/{script['id']}/scenes").json()["scenes"]
    second_scene = scenes[1]["id"]
    payload = {
        "category": "character", "name": "Maya", "retry_key": "create-maya",
        "first_link": {"scene_id": first_scene},
    }
    with ThreadPoolExecutor(max_workers=2) as pool:
        responses = list(pool.map(lambda _: client.post(entries, json=payload), range(2)))
        assert all(response.is_success for response in responses)
        created = [response.json() for response in responses]
        assert created[0]["id"] == created[1]["id"]
        url = _breakdown(project_id, second_scene)
        attachment = {"entry_id": created[0]["id"], "quantity": 1}
        responses = list(pool.map(lambda _: client.post(url, json=attachment), range(2)))
    assert all(response.is_success for response in responses)
    assert responses[0].json()["id"] == responses[1].json()["id"]
    assert len(client.get(entries).json()) == 1
    assert len(client.get(_breakdown(project_id, first_scene)).json()) == 1
    assert len(client.get(url).json()) == 1


def test_corrupt_links_are_rejected_by_both_read_paths(client):
    left, _, _ = _setup(client)
    right, _, right_scene = _setup(client)
    entries = _entries(left["id"])
    entry = client.post(entries, json={"category": "prop", "name": "Key"}).json()
    with contextmanager(client.app.dependency_overrides[get_session])() as session:
        session.add(SceneElement(scene_id=right_scene, entry_id=entry["id"], notes="Private notes"))
        session.commit()

    entry_path = f"{entries}/{entry['id']}"
    scene_path = _breakdown(right["id"], right_scene)
    for response in (client.get(entry_path), client.get(scene_path)):
        assert response.status_code == 409
        assert "Private notes" not in response.text
    assert client.delete(entry_path, params={"expected_version": 1}).status_code == 409


def test_bible_request_validation_preserves_saved_records(client):
    project, _, scene_id = _setup(client)
    entries = _entries(project["id"])
    draft = {"category": "prop", "name": "Brass key"}
    assert client.post(entries, json={**draft, "name": "  "}).status_code == 422
    assert client.post(entries, json={**draft, "aliases": ["Key", " key "]}).status_code == 422
    assert client.post(entries, json={**draft, "first_link": {"scene_id": scene_id}}).status_code == 422
    assert client.get(entries).json() == []

    draft["retry_key"] = "add-key"
    draft["first_link"] = {"scene_id": scene_id}
    entry = client.post(entries, json=draft).json()
    entry_url = f"{entries}/{entry['id']}"
    link = entry["usage"][0]
    link_url = f"{_breakdown(project['id'], scene_id)}/{link['id']}"
    assert client.get(f"{entries}/{2**63}").status_code == 422
    for field in ("name", "category", "aliases"):
        assert client.patch(entry_url, json={"expected_version": 1, field: None}).status_code == 422
    assert client.patch(link_url, json={"expected_version": 1, "source_kind": None}).status_code == 422
    assert client.patch(link_url, json={"expected_version": 1, "quantity": True}).status_code == 422
    assert client.patch(link_url, json={"expected_version": 1, "quantity": 0}).status_code == 422
    assert client.delete(link_url).status_code == 422
    assert client.get(entry_url).json() == entry


def test_bible_approval_tracks_reviewed_scene_source_and_entry_versions(client):
    project, script, scene_id = _setup(client)
    project_id = project["id"]
    heading = client.get(f"/screenplays/{script['id']}/scenes").json()["scenes"][0]["heading"]
    entries = _entries(project_id)
    entry = client.post(entries, json={
        "category": "prop", "name": "Key", "retry_key": "reviewed-key",
        "first_link": {
            "scene_id": scene_id, "source_kind": "screenplay", "evidence": heading,
        },
    }).json()
    entry_url = f"{entries}/{entry['id']}"
    breakdown = _breakdown(project_id, scene_id)
    link = entry["usage"][0]
    link_url = f"{breakdown}/{link['id']}"

    def confirmation(link, entry_version):
        return {
            "expected_version": link["version"],
            "expected_entry_version": entry_version,
            "expected_source_snapshot": link["current_source_snapshot"],
        }

    assert client.post(f"{link_url}/confirm", json=confirmation(link, 1)).status_code == 409
    response = client.post(f"{entry_url}/approve", json={"expected_version": 1})
    assert response.is_success, response.text
    assert (response.json()["status"], response.json()["version"]) == ("approved", 1)
    response = client.post(f"{link_url}/confirm", json=confirmation(link, 1))
    assert response.is_success, response.text
    approved = response.json()
    assert approved["approved_entry_version"] == 1
    assert approved["status"] == "approved"
    assert approved["needs_review"] is False

    with contextmanager(client.app.dependency_overrides[get_session])() as session:
        scene = session.get(Scene, scene_id)
        scene.raw_text += "\nMaya steps forward."
        session.commit()
    assert client.post(f"{link_url}/confirm", json=confirmation(approved, 1)).status_code == 409
    needs_review = client.get(entry_url).json()["usage"][0]
    assert needs_review["needs_review"] is True
    assert needs_review["evidence_valid"] is True
    refreshed = client.post(f"{link_url}/confirm", json=confirmation(needs_review, 1)).json()
    assert refreshed["needs_review"] is False

    edited = client.patch(entry_url, json={"description": "Antique", "expected_version": 1}).json()
    assert edited["status"] == "draft"
    assert edited["usage"][0]["needs_review"] is True
    assert client.post(f"{entry_url}/approve", json={"expected_version": 1}).status_code == 409
    assert client.post(f"{entry_url}/approve", json={"expected_version": 2}).is_success
    assert client.post(f"{link_url}/confirm", json=confirmation(refreshed, 1)).status_code == 409
    reviewed = client.post(f"{link_url}/confirm", json=confirmation(refreshed, 2)).json()
    assert reviewed["approved_entry_version"] == 2
    assert reviewed["needs_review"] is False

    with contextmanager(client.app.dependency_overrides[get_session])() as session:
        scene = session.get(Scene, scene_id)
        scene.heading = "EXT. STREET"
        scene.raw_text = "Maya closes her hand."
        session.commit()
    missing_quote = client.get(breakdown).json()[0]
    assert missing_quote["needs_review"] is True
    assert missing_quote["evidence_valid"] is False
    assert client.post(f"{link_url}/confirm", json=confirmation(missing_quote, 2)).status_code == 422
    revision = client.patch(link_url, json={
        "expected_version": reviewed["version"], "notes": "In pocket", "evidence": None,
    }).json()
    assert revision["status"] == "draft"
    assert revision["approved_entry_version"] is None
    assert revision["version"] == reviewed["version"] + 1
