"""API tests for project CRUD."""

import json
from datetime import UTC, datetime
from pathlib import Path

import pytest
from sqlalchemy import func, select
from sqlmodel import Session, create_engine

from oneshot.config import settings
from oneshot.db_models import ProductionConstraints, Scene, Screenplay, Shot


def _count(session, model, *conditions) -> int:
    statement = select(func.count()).select_from(model)
    for condition in conditions:
        statement = statement.where(condition)
    return session.exec(statement).one()[0]


def test_create_project(client):
    resp = client.post("/projects", json={"name": "My Film", "description": "A test"})
    assert resp.status_code == 200
    data = resp.json()
    assert data["name"] == "My Film"
    assert data["description"] == "A test"
    assert "id" in data


def test_list_projects_empty(client):
    resp = client.get("/projects")
    assert resp.status_code == 200
    assert resp.json() == []


def test_list_projects(client):
    client.post("/projects", json={"name": "Film A"})
    client.post("/projects", json={"name": "Film B"})

    resp = client.get("/projects")
    assert resp.status_code == 200
    assert len(resp.json()) == 2


def test_catalog_counts_and_rename_preserve_project_data(client, tmp_path, sample_screenplay_path):
    project_id = client.post("/projects", json={"name": "Original"}).json()["id"]
    empty_id = client.post("/projects", json={"name": "Empty"}).json()["id"]
    upload = client.post(
        f"/screenplays/projects/{project_id}/upload",
        files={"file": ("script.txt", sample_screenplay_path.read_bytes(), "text/plain")},
    )
    assert upload.status_code == 200
    engine = create_engine(f"sqlite:///{tmp_path / 'test.db'}")
    with Session(engine) as session:
        scenes = session.scalars(select(Scene).where(Scene.project_id == project_id)).all()
        assert scenes
        scenes[0].analyzed = True
        session.add(scenes[0])
        for shot_number in (1, 2):
            session.add(Shot(
                scene_id=scenes[0].id, shot_number=shot_number, shot_type="Wide",
                camera_angle="Eye Level", lens="35 mm", camera_movement="Static",
                duration=3, action="Hold", visual_description="Studio",
            ))
        session.commit()
        scene_count = len(scenes)
    engine.dispose()

    assert client.patch(f"/projects/{project_id}", json={"name": "  "}).status_code == 422
    assert client.patch(f"/projects/{project_id}", json={"name": "  Night Shoot  "}).status_code == 200
    response = client.get("/projects/catalog")
    assert response.status_code == 200
    rows = {project["id"]: project for project in response.json()}
    assert rows[project_id]["name"] == "Night Shoot"
    assert rows[project_id]["screenplay_count"] == 1
    assert rows[project_id]["scene_count"] == scene_count
    assert rows[project_id]["analyzed_scene_count"] == 1
    assert rows[project_id]["shot_count"] == 2
    assert rows[project_id]["scenes_with_shots"] == 1
    assert rows[empty_id]["scene_count"] == rows[empty_id]["shot_count"] == 0
    assert "scene_count" not in client.get(f"/projects/{project_id}").json()


def test_get_project_found(client):
    created = client.post("/projects", json={"name": "Film A"}).json()
    resp = client.get(f"/projects/{created['id']}")
    assert resp.status_code == 200
    assert resp.json()["name"] == "Film A"


def test_project_settings_preserve_omitted_description_and_accept_explicit_clear(client):
    created = client.post("/projects", json={"name": "Original", "description": "First draft"})
    url = f"/projects/{created.json()['id']}"

    renamed = client.patch(url, json={"name": "Renamed"})
    assert renamed.status_code == 200
    assert renamed.json()["description"] == "First draft"

    updated = client.patch(url, json={"name": "Renamed", "description": "New description"})
    assert updated.status_code == 200
    assert client.get(url).json()["description"] == "New description"

    cleared = client.patch(url, json={"name": "Renamed", "description": None})
    assert cleared.status_code == 200
    assert client.get(url).json()["description"] is None


def test_get_project_not_found(client):
    resp = client.get("/projects/999")
    assert resp.status_code == 404


def test_archive_and_restore_keep_project_data(client, sample_screenplay_path):
    project_id = client.post("/projects", json={"name": "Film A"}).json()["id"]
    upload = client.post(
        f"/screenplays/projects/{project_id}/upload",
        files={"file": ("script.txt", sample_screenplay_path.read_bytes(), "text/plain")},
    ).json()
    original = client.get(f"/screenplays/{upload['id']}/scenes").json()

    archived = client.post(f"/projects/{project_id}/archive")
    assert archived.status_code == 200
    assert archived.json()["archived_at"]
    assert client.post(f"/projects/{project_id}/archive").json() == archived.json()
    assert client.get("/projects").json() == []
    assert client.get("/projects/catalog").json()[0]["archived_at"] == archived.json()["archived_at"]
    assert Path(upload["source_path"]).is_file()

    restored = client.post(f"/projects/{project_id}/restore")
    assert restored.status_code == 200
    assert restored.json()["archived_at"] is None
    assert client.get("/projects").json()[0]["id"] == project_id
    assert client.get(f"/screenplays/{upload['id']}/scenes").json() == original


@pytest.mark.parametrize("use_backup", [False, True])
def test_project_copy_preserves_approvals_order_constraints_and_independent_upload(
    client, tmp_path, sample_screenplay_path, use_backup
):
    project_id = client.post("/projects", json={"name": "Film A", "description": "Notes"}).json()["id"]
    upload = client.post(
        f"/screenplays/projects/{project_id}/upload",
        files={"file": ("script.txt", sample_screenplay_path.read_bytes(), "text/plain")},
    ).json()
    engine = create_engine(f"sqlite:///{tmp_path / 'test.db'}")
    with Session(engine) as session:
        scene = session.scalars(select(Scene).where(Scene.screenplay_id == upload["id"])).first()
        scene_id = scene.id
        scene.analyzed = True
        scene.main_location_override = "Corrected studio"
        session.add(Shot(
            scene_id=scene_id, shot_number=7, position=1, shot_type="Wide",
            camera_angle="Eye Level", lens="35 mm", camera_movement="Static",
            duration=3, action="Hold", visual_description="Studio",
            status="approved", is_establishing=True, manually_edited=True,
        ))
        session.add(ProductionConstraints(
            project_id=project_id, available_lenses=[], camera_movement_allowed=["Static"],
            high_angle_possible=False, low_angle_possible=False, confirmed_at=datetime.now(UTC),
        ))
        session.add(ProductionConstraints(project_id=project_id, scene_id=scene_id,
                                          additional_notes="Keep the doorway clear"))
        session.commit()

    assert client.post(f"/projects/{project_id}/archive").status_code == 200
    if use_backup:
        backup = client.get(f"/projects/{project_id}/backup")
        assert backup.status_code == 200
        assert "attachment" in backup.headers["content-disposition"]
        assert "source_path" not in backup.json()["screenplays"][0]
        invalid = backup.json()
        invalid["scenes"][0]["screenplay_id"] = 999999
        paths = set(settings.UPLOAD_DIR.iterdir())
        response = client.post("/projects/restore-backup", files={
            "file": ("invalid.json", json.dumps(invalid), "application/json"),
        })
        assert response.status_code == 400
        assert set(settings.UPLOAD_DIR.iterdir()) == paths
        response = client.post("/projects/restore-backup", files={
            "file": ("backup.json", backup.content, "application/json"),
        })
        assert response.status_code == 201, response.json()
    else:
        response = client.post(f"/projects/{project_id}/duplicate")
        assert response.status_code == 200
    duplicate = response.json()
    assert duplicate["id"] != project_id
    assert duplicate["name"] == "Film A (copy)"
    assert duplicate["description"] == "Notes"
    assert duplicate["archived_at"] is None
    copy_id = duplicate["id"]

    with Session(engine) as session:
        script = session.scalars(select(Screenplay).where(Screenplay.project_id == copy_id)).one()
        assert script.id != upload["id"]
        copied_path = Path(script.source_path)
        scene = session.scalars(select(Scene).where(
            Scene.screenplay_id == script.id, Scene.analyzed.is_(True)
        )).one()
        assert scene.id != scene_id
        assert scene.project_id == copy_id
        assert scene.main_location_override == "Corrected studio"
        shot = session.scalars(select(Shot).where(Shot.scene_id == scene.id)).one()
        assert (shot.position, shot.shot_number, shot.status) == (1, 7, "approved")
        assert shot.is_establishing and shot.manually_edited
        defaults = session.scalars(select(ProductionConstraints).where(
            ProductionConstraints.project_id == copy_id, ProductionConstraints.scene_id.is_(None)
        )).one()
        assert defaults.confirmed_at is not None
        assert defaults.available_lenses == []
        assert defaults.high_angle_possible is False
        override = session.scalars(select(ProductionConstraints).where(
            ProductionConstraints.project_id == copy_id, ProductionConstraints.scene_id == scene.id
        )).one()
        assert override.additional_notes == "Keep the doorway clear"
    engine.dispose()

    original_path = Path(upload["source_path"])
    assert copied_path != original_path
    assert copied_path.read_bytes() == original_path.read_bytes()
    assert client.post(f"/projects/{project_id}/duplicate").json()["name"] == "Film A (copy 2)"
    assert client.delete(f"/projects/{copy_id}").status_code == 200
    assert not copied_path.exists()
    assert original_path.is_file()
    if use_backup:
        assert client.delete(f"/projects/{project_id}").status_code == 200
        assert not original_path.exists()
        response = client.post("/projects/restore-backup", files={
            "file": ("backup.json", backup.content, "application/json"),
        })
        assert response.status_code == 201
        scripts = client.get(f"/screenplays/projects/{response.json()['id']}").json()
        assert Path(scripts[0]["source_path"]).read_bytes() == sample_screenplay_path.read_bytes()


def test_duplicate_rolls_back_if_a_source_file_is_missing(client, sample_screenplay_path):
    project_id = client.post("/projects", json={"name": "Film A"}).json()["id"]
    uploads = [
        client.post(
            f"/screenplays/projects/{project_id}/upload",
            files={"file": (name, sample_screenplay_path.read_bytes(), "text/plain")},
        ).json()
        for name in ("a.txt", "b.txt")
    ]
    Path(uploads[1]["source_path"]).unlink()
    before = set(settings.UPLOAD_DIR.iterdir())
    outcome = client.post(f"/projects/{project_id}/duplicate")
    assert outcome.status_code == 409
    assert {project["id"] for project in client.get("/projects/catalog").json()} == {project_id}
    assert set(settings.UPLOAD_DIR.iterdir()) == before


def test_delete_project(client):
    created = client.post("/projects", json={"name": "Film A"}).json()

    resp = client.delete(f"/projects/{created['id']}")
    assert resp.status_code == 200
    assert resp.json() == {"id": created["id"], "deleted": True}

    assert client.get("/projects").json() == []
    assert client.get(f"/projects/{created['id']}").status_code == 404


def test_delete_project_not_found(client):
    resp = client.delete("/projects/999")
    assert resp.status_code == 404


def test_delete_project_cascade(client, tmp_path, sample_screenplay_path):
    project_id = client.post("/projects", json={"name": "Film A"}).json()["id"]

    with sample_screenplay_path.open("rb") as handle:
        upload = client.post(
            f"/screenplays/projects/{project_id}/upload",
            files={"file": (sample_screenplay_path.name, handle, "text/plain")},
        )
    assert upload.status_code == 200
    source_path = upload.json()["source_path"]
    assert (settings.UPLOAD_DIR).is_dir()
    assert list(settings.UPLOAD_DIR.iterdir())

    resp = client.delete(f"/projects/{project_id}")
    assert resp.status_code == 200
    assert client.get("/projects").json() == []

    assert not Path(source_path).exists()

    engine = create_engine(
        f"sqlite:///{tmp_path / 'test.db'}", connect_args={"check_same_thread": False}
    )
    with Session(engine) as session:
        screenplay_ids = session.exec(
            select(Screenplay.id).where(Screenplay.project_id == project_id)
        ).all()
        scene_ids = session.exec(
            select(Scene.id).where(Scene.project_id == project_id)
        ).all()
        counts = {
            "screenplays": _count(session, Screenplay, Screenplay.project_id == project_id),
            "scenes": _count(session, Scene, Scene.project_id == project_id),
            "shots": _count(session, Shot),
            "production_constraints": _count(
                session, ProductionConstraints, ProductionConstraints.project_id == project_id
            ),
        }
    engine.dispose()

    assert screenplay_ids == []
    assert scene_ids == []
    assert all(count == 0 for count in counts.values()), counts
