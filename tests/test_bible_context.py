"""Approved context and exclusions on disposable screenplay revisions."""

from contextlib import contextmanager

import pytest

from oneshot.db import get_session
from oneshot.db_models import FilmBibleEntry, Scene, SceneElement
from tests.test_bible_carry import _upload


@pytest.fixture
def context_project(client):
    project = client.post("/projects", json={"name": "Context trial"}).json()["id"]
    _, scenes = _upload(
        client, project, "original.txt",
        "INT. STATION - DAY\nMaya takes the brass key.\n\n"
        "EXT. STREET - NIGHT\nMaya puts the brass key in her pocket.",
    )
    _, revision = _upload(
        client, project, "revision.txt",
        "INT. STATION - DAY\nMaya picks up a ticket.",
    )
    return project, scenes[0]["id"], scenes[1]["id"], revision[0]["id"]


def _entry(client, project, category, name, *, approved=True, **fields):
    path = f"/projects/{project}/bible/entries"
    response = client.post(path, json={"category": category, "name": name, **fields})
    assert response.is_success, response.text
    entry = response.json()
    if approved:
        response = client.post(
            f"{path}/{entry['id']}/approve", json={"expected_version": entry["version"]},
        )
        assert response.is_success, response.text
        entry = response.json()
    return entry


def _use(client, project, scene, entry, *, confirmed=True, **fields):
    path = f"/projects/{project}/scenes/{scene}/breakdown"
    response = client.post(path, json={"entry_id": entry["id"], **fields})
    assert response.is_success, response.text
    link = response.json()
    if confirmed:
        response = client.post(f"{path}/{link['id']}/confirm", json={
            "expected_version": link["version"],
            "expected_entry_version": entry["version"],
            "expected_source_snapshot": link["current_source_snapshot"],
        })
        assert response.is_success, response.text
        link = response.json()
    return link


def _preview(client, project, scene, comparison=None):
    response = client.get(
        f"/projects/{project}/scenes/{scene}/breakdown/context",
        params={"compare_scene_id": comparison} if comparison is not None else {},
    )
    assert response.is_success, response.text
    return response.json()


def test_context_filters_and_compares_confirmed_facts(client, context_project):
    project, first, second, revision = context_project
    key = _entry(client, project, "prop", "Brass key", description="Rounded grip")
    first_use = _use(
        client, project, first, key, notes="Left hand", quantity=1, evidence="brass key",
    )
    _use(client, project, second, key, notes="In pocket", quantity=1, evidence="brass key")
    style = _entry(client, project, "visual_style", "Warm palette")
    override = _entry(client, project, "visual_style", "Cool palette")
    _use(client, project, second, override)
    lighting = _entry(client, project, "cinematography", "Soft contrast")
    draft_guidance = _entry(client, project, "cinematography", "Experiment", approved=False)
    draft_link = _entry(client, project, "wardrobe", "Red coat")
    _use(client, project, first, draft_link, confirmed=False, notes="Still unsure")
    conflict = _entry(client, project, "location", "Airport")
    _use(client, project, first, conflict)
    matching = _entry(client, project, "location", "Grand Station", aliases=["Station"])
    _use(client, project, first, matching)
    unused = _entry(client, project, "prop", "Ticket")
    _use(client, project, revision, unused)
    same_name = _entry(client, project, "prop", "Brass key")
    _use(client, project, first, same_name, notes="Spare key")

    result = _preview(client, project, first, second)
    assert result == _preview(client, project, first, second)
    original = result["scene"]
    other = result["comparison"]
    facts = {fact["entry_id"]: fact for fact in original["facts"]}
    other_facts = {fact["entry_id"]: fact for fact in other["facts"]}
    assert original["location"] == {"name": "STATION", "setting": "INT", "time_of_day": "DAY"}
    assert facts[key["id"]]["notes"] == "Left hand"
    assert other_facts[key["id"]]["notes"] == "In pocket"
    assert facts[key["id"]]["link_id"] == first_use["id"]
    assert facts[key["id"]]["link_version"] == first_use["version"]
    assert facts[key["id"]]["entry_version"] == key["version"]
    assert facts[same_name["id"]]["notes"] == "Spare key"
    assert facts[style["id"]]["link_id"] is None
    assert matching["id"] in facts
    excluded = {item["entry_id"]: item["reason"] for item in original["excluded"]}
    assert excluded[draft_guidance["id"]] == "entry_draft"
    assert excluded[draft_link["id"]] == "link_draft"
    assert excluded[conflict["id"]] == "location_conflict"
    assert lighting["id"] in other_facts
    assert override["id"] in other_facts
    assert next(
        item["reason"] for item in other["excluded"] if item["entry_id"] == style["id"]
    ) == "scene_override"
    assert draft_link["id"] not in other_facts
    assert unused["id"] not in facts
    assert unused["id"] not in other_facts
    path = f"/projects/{project}/scenes/{first}/breakdown/context"
    assert client.get(path, params={"compare_scene_id": revision}).status_code == 404
    assert client.get(path, params={"compare_scene_id": first}).status_code == 422


def test_context_excludes_stale_source_and_entry_versions(client, context_project):
    project, first, second, _ = context_project
    key = _entry(client, project, "prop", "Brass key")
    _use(client, project, first, key, notes="Left hand")
    edited = client.patch(f"/projects/{project}/bible/entries/{key['id']}", json={
        "expected_version": key["version"], "description": "Revised",
    }).json()
    client.post(
        f"/projects/{project}/bible/entries/{key['id']}/approve",
        json={"expected_version": edited["version"]},
    ).raise_for_status()
    evidence_entry = _entry(client, project, "character", "Maya")
    _use(client, project, second, evidence_entry, evidence="Maya", source_kind="screenplay")
    with contextmanager(client.app.dependency_overrides[get_session])() as session:
        scene = session.get(Scene, second)
        scene.raw_text = "Maya walks away."
        session.commit()
    result = _preview(client, project, first, second)
    for context, entry_id in [(result["scene"], key["id"]), (result["comparison"], evidence_entry["id"])]:
        assert context["facts"] == []
        assert context["excluded"][0]["entry_id"] == entry_id
        assert context["excluded"][0]["reason"] == "needs_review"


def test_context_bounds_facts_with_explicit_omissions(client, context_project):
    project, first, _, _ = context_project
    with contextmanager(client.app.dependency_overrides[get_session])() as session:
        for index in range(4):
            entry = FilmBibleEntry(
                project_id=project, category="prop", name=f"Item {index}",
                description="Description. " * 250, status="approved",
            )
            session.add(entry)
            session.flush()
            session.add(SceneElement(
                scene_id=first, entry_id=entry.id, status="approved", approved_entry_version=1,
                notes="Per-scene note. " * 250,
            ))
        session.commit()
    preview = _preview(client, project, first)["scene"]
    assert preview["truncated"]
    assert [fact["name"] for fact in preview["facts"]] == ["Item 0"]
    assert [fact["reason"] for fact in preview["excluded"]] == ["context_limit"] * 3
