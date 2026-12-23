"""Cross-project requests and legacy corruption against the disposable client DB."""

from contextlib import contextmanager
from pathlib import Path

import pytest
from sqlmodel import select

from oneshot.db import get_session
from oneshot.db_models import ProductionConstraints, Scene, Screenplay
from tests.test_api_constraints import _setup
from tests.test_api_shots import _mock_shots


@pytest.fixture
def db(client):
    with contextmanager(client.app.dependency_overrides[get_session])() as session:
        yield session


def _url(project, scene):
    return f"/projects/{project['id']}/scenes/{scene}/constraints"


def _rows(db):
    db.expire_all()
    return [row.model_dump() for row in db.exec(select(ProductionConstraints))]


async def test_cross_project_reads_writes_and_delete(client, db, monkeypatch):
    left, first, a = _setup(client)
    right, second, b = _setup(client)
    assert db.get(Scene, a).scene_number == db.get(Scene, b).scene_number
    for project, scene in ((left, a), (right, b)):
        assert client.put(
            f"/projects/{project['id']}/constraints",
            json={"director_preferences": f"project {project['id']}", "confirm": True,
                  "available_lenses": [], "camera_movement_allowed": [],
                  "high_angle_possible": True, "low_angle_possible": True},
        ).is_success
        assert client.put(_url(project, scene), json={"additional_notes": str(scene)}).is_success
    before = _rows(db)
    for url in (_url(left, b), _url(right, a), _url(left, 999), _url({"id": 999}, b)):
        for response in (client.get(url), client.put(url, json={"additional_notes": "wrong"})):
            assert response.status_code == 404
            assert response.json() == {"detail": "Scene not found in project"}
    assert _rows(db) == before

    await _mock_shots(monkeypatch)
    for scene in (a, b):
        shot = client.post("/shots/generate", json={"scene_id": scene}).json()["shots"][0]
        assert client.post(f"/shots/{shot['id']}/approve").is_success
    saved = client.get(f"/scenes/{b}/shots").json()
    assert saved[0]["status"] == "approved"
    assert client.delete(f"/projects/{left['id']}").is_success
    assert not Path(first["source_path"]).exists()
    assert Path(second["source_path"]).is_file()
    assert client.get(f"/scenes/{b}/shots").json() == saved
    assert _rows(db) == [row for row in before if row["project_id"] == right["id"]]


@pytest.mark.parametrize("conflict", ["scene", "constraint", "shared_path"])
def test_delete_rejects_conflicts_on_either_side(client, db, conflict, monkeypatch):
    left, first, a = _setup(client)
    right, second, _ = _setup(client)
    if conflict == "scene":
        db.get(Scene, a).project_id = right["id"]
    elif conflict == "constraint":
        db.add(ProductionConstraints(project_id=right["id"], scene_id=a))
    else:
        source = Path(first["source_path"])
        db.get(Screenplay, second["id"]).source_path = str(
            source.parent / ".." / source.parent.name / source.name
        )
    db.commit()
    before = _rows(db)
    if conflict != "shared_path":

        async def unexpected(*args):
            pytest.fail("Retrieval started with invalid ownership")

        monkeypatch.setattr("oneshot.services.shot_service.retrieve_knowledge", unexpected)
        expected = 404 if conflict == "scene" else 409
        assert client.get(_url(left, a)).status_code == expected
        assert client.put(_url(left, a), json={}).status_code == expected
        assert client.post("/shots/generate", json={"scene_id": a}).status_code == expected
    for project in (left, right):
        result = client.delete(f"/projects/{project['id']}")
        assert result.status_code == 409
        assert str(a) in result.json()["detail"]
        assert client.get(f"/projects/{project['id']}").is_success
    assert _rows(db) == before
    assert all(Path(s["source_path"]).is_file() for s in (first, second))


@pytest.mark.parametrize("override", [False, True])
def test_legacy_duplicates_reject_read_and_write(client, db, override):
    project, _, scene = _setup(client)
    # Reproduce a pre-migration database without touching a real store.
    if override:
        db.connection().exec_driver_sql("DROP INDEX uq_constraints_override")
    else:
        db.connection().exec_driver_sql("DROP INDEX uq_constraints_default")
    for note in ("one", "two"):
        db.add(
            ProductionConstraints(
                project_id=project["id"],
                scene_id=scene if override else None,
                additional_notes=note,
            )
        )
    db.commit()
    before = _rows(db)
    urls = [_url(project, scene)]
    if not override:
        urls.append(f"/projects/{project['id']}/constraints")
    for url in urls:
        assert client.get(url).status_code == 409
        assert client.put(url, json={"additional_notes": "wrong"}).status_code == 409
    assert _rows(db) == before


def test_delete_leaves_outside_file_alone(client, db, tmp_path):
    project, uploaded, _ = _setup(client)
    external = tmp_path / "outside.txt"
    external.write_text("unrelated")
    db.get(Screenplay, uploaded["id"]).source_path = str(external)
    db.commit()
    assert client.delete(f"/projects/{project['id']}").is_success
    assert external.read_text() == "unrelated"
