"""Exercise Breakdown revision carry on disposable projects."""

import pytest
from sqlmodel import Session, create_engine

from oneshot.db_models import ProductionConstraints, Scene, Shot


def _upload(client, project, name, text):
    response = client.post(
        f"/screenplays/projects/{project}/upload", files={"file": (name, text.encode())}
    )
    assert response.is_success, response.text
    screenplay = response.json()["id"]
    return screenplay, client.get(f"/screenplays/{screenplay}/scenes").json()["scenes"]


@pytest.fixture
def revision_pair(client):
    project = client.post("/projects", json={"name": "Continuity trial"}).json()["id"]
    original, source = _upload(
        client, project, "original.txt",
        "INT. STATION - DAY\nMaya holds a brass key. Her coat is red.\n\nEXT. STREET - DAY\nRain.",
    )
    revision, target = _upload(
        client, project, "revision.txt",
        "INT. STATION - DAY\nMaya holds a ticket. Her coat is red.\n\nEXT. STREET - DAY\nRain.",
    )
    base = f"/projects/{project}"
    payload = {
        "original_screenplay_id": original,
        "revision_screenplay_id": revision,
        "scenes": [{"original_scene_id": source[0]["id"], "revision_scene_id": target[0]["id"]}],
    }
    return base, payload, source[0]["id"], target[0]["id"]


def _entry(client, base, scene_id, name, evidence=None):
    response = client.post(f"{base}/bible/entries", json={
        "category": "prop", "name": name, "retry_key": f"{scene_id}:{name}",
        "first_link": {
            "scene_id": scene_id, "quantity": 2, "notes": "Left pocket",
            "evidence": evidence, "source_kind": "screenplay" if evidence else "manual",
        },
    })
    assert response.is_success, response.text
    return response.json()


def _preview(client, base, payload):
    result = client.post(f"{base}/breakdown/carry-preview", json=payload)
    assert result.is_success, result.text
    return result.json()


def test_carry_copies_selected_links_as_drafts_and_keeps_existing_shot(client, tmp_path, revision_pair):
    base, payload, source, target = revision_pair
    key = _entry(client, base, source, "Key", "brass key")
    coat = _entry(client, base, source, "Coat", "Her coat is red.")
    _entry(client, base, source, "Ticket")
    key_link = key["usage"][0]
    link_url = f"{base}/scenes/{source}/breakdown/{key_link['id']}"
    approval = client.post(f"{base}/bible/entries/{key['id']}/approve", json={"expected_version": 1})
    assert approval.is_success, approval.text
    approval = client.post(f"{link_url}/confirm", json={
        "expected_version": key_link["version"],
        "expected_entry_version": approval.json()["version"],
        "expected_source_snapshot": key_link["source_snapshot"],
    })
    assert approval.is_success, approval.text
    engine = create_engine(f"sqlite:///{tmp_path / 'test.db'}")
    try:
        with Session(engine) as session:
            scene = session.get(Scene, target)
            session.add(Shot(
                scene_id=target, shot_number=1, position=1, shot_type="Wide", camera_angle="Eye Level",
                lens="35 mm", camera_movement="Static", duration=5, action="Wait",
                visual_description="Station", status="approved",
            ))
            session.add(ProductionConstraints(
                scene_id=target, project_id=scene.project_id, additional_notes="Use a tripod",
            ))
            session.commit()
        preview = _preview(client, base, payload)
        pair = preview["scenes"][0]
        assert pair["changed"] and not pair["occupied"]
        assert pair["links"][0]["evidence_lost"] and pair["links"][0]["evidence"] is None
        assert pair["links"][1]["evidence"] == "Her coat is red."
        assert client.get(f"{base}/scenes/{target}/breakdown").json() == []

        response = client.post(f"{base}/breakdown/carry", json={
            **payload, "snapshot": preview["snapshot"], "link_ids": [key_link["id"], coat["usage"][0]["id"]],
        })
        assert response.status_code == 200, response.text
        assert response.json() == {"copied": 2}
        links = client.get(f"{base}/scenes/{target}/breakdown").json()
        assert [(link["entry_id"], link["evidence"], link["status"]) for link in links] == [
            (key["id"], None, "draft"), (coat["id"], "Her coat is red.", "draft"),
        ]
        assert links[0]["id"] != key_link["id"]
        assert links[0]["quantity"] == 2 and links[0]["notes"] == "Left pocket"
        assert links[0]["approved_entry_version"] is None
        assert client.get(f"{base}/scenes/{source}/breakdown").json()[0]["status"] == "approved"
        with Session(engine) as session:
            assert session.get(Shot, 1).status == "approved"
            assert session.get(ProductionConstraints, 1).additional_notes == "Use a tripod"
    finally:
        engine.dispose()


@pytest.mark.parametrize("change", ["entry", "link", "source", "target", "occupied"])
def test_carry_rejects_stale_preview(client, tmp_path, revision_pair, change):
    base, payload, source, target = revision_pair
    key = _entry(client, base, source, "Key")
    link = key["usage"][0]
    preview = _preview(client, base, payload)
    if change == "entry":
        response = client.patch(f"{base}/bible/entries/{key['id']}", json={
            "name": "Brass key", "expected_version": key["version"],
        })
        assert response.is_success, response.text
    elif change == "link":
        response = client.patch(f"{base}/scenes/{source}/breakdown/{link['id']}", json={
            "quantity": 3, "expected_version": link["version"],
        })
        assert response.is_success, response.text
    elif change == "occupied":
        _entry(client, base, target, "Ticket")
    else:
        engine = create_engine(f"sqlite:///{tmp_path / 'test.db'}")
        try:
            with Session(engine) as session:
                scene = session.get(Scene, source if change == "source" else target)
                scene.raw_text += "\nA phone rings."
                session.commit()
        finally:
            engine.dispose()
    result = client.post(f"{base}/breakdown/carry", json={
        **payload, "snapshot": preview["snapshot"], "link_ids": [link["id"]],
    })
    assert result.status_code == 409
    after = client.get(f"{base}/scenes/{target}/breakdown").json()
    assert len(after) == (1 if change == "occupied" else 0)
    if after:
        refreshed = _preview(client, base, payload)
        assert refreshed["scenes"][0]["occupied"]
        assert client.post(f"{base}/breakdown/carry", json={
            **payload, "snapshot": refreshed["snapshot"], "link_ids": [link["id"]],
        }).status_code == 409


def test_carry_rejects_duplicate_scene_pairs_and_foreign_ownership(client, revision_pair):
    base, payload, _, _ = revision_pair
    preview = f"{base}/breakdown/carry-preview"
    assert client.post(preview, json={**payload, "scenes": payload["scenes"] * 2}).status_code == 422
    other_project = client.post("/projects", json={"name": "Another film"}).json()["id"]
    assert client.post(f"/projects/{other_project}/breakdown/carry-preview", json=payload).status_code == 404
