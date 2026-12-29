"""Project asset copies and backups on disposable storage."""

import base64
import json

import pytest
from sqlmodel import Session, create_engine, select

from oneshot.config import settings
from oneshot.db_models import AssetLink, ProjectAsset, Scene, Shot

PNG = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+aX2cAAAAASUVORK5CYII="
)


@pytest.fixture
def asset_project(client, tmp_path, sample_screenplay_path):
    project_id = client.post("/projects", json={"name": "Film"}).json()["id"]
    screenplay = client.post(
        f"/screenplays/projects/{project_id}/upload",
        files={"file": ("script.txt", sample_screenplay_path.read_bytes(), "text/plain")},
    )
    assert screenplay.is_success
    entry = client.post(
        f"/projects/{project_id}/bible/entries", json={"name": "Key", "category": "prop"},
    ).json()
    engine = create_engine(f"sqlite:///{tmp_path / 'test.db'}")
    try:
        with Session(engine) as session:
            scene = session.exec(
                select(Scene).where(Scene.project_id == project_id).order_by(Scene.id)
            ).first()
            shot = Shot(
                scene_id=scene.id, shot_number=1, position=1, shot_type="Wide",
                camera_angle="Eye Level", lens="35mm", camera_movement="Static",
                duration=3, action="Maya finds a key", visual_description="A wide view",
                status="approved",
            )
            session.add(shot)
            session.commit()
            shot_id = shot.id

        assets = f"/projects/{project_id}/assets"
        response = client.post(assets, files={"file": ("key.png", PNG, "image/png")})
        assert response.is_success, response.text
        asset_id = response.json()["id"]
        for kind, target in (("bible_entry", entry["id"]), ("shot", shot_id), ("storyboard", shot_id)):
            response = client.post(
                f"{assets}/{asset_id}/links", json={"target_kind": kind, "target_id": target}
            )
            assert response.is_success, response.text
        # Editing an approved shot can put it back into draft while retaining its storyboard link.
        with Session(engine) as session:
            session.get(Shot, shot_id).status = "draft"
            session.commit()
        yield project_id, asset_id, engine
    finally:
        engine.dispose()


def _restore(client, backup):
    return client.post(
        "/projects/restore-backup",
        files={"file": ("backup.json", json.dumps(backup), "application/json")},
    )


@pytest.mark.parametrize("method", ["duplicate", "restore"])
def test_asset_project_copy_carries_files_and_remaps_all_links(client, asset_project, method):
    project_id, asset_id, engine = asset_project
    original = client.get(f"/projects/{project_id}/backup")
    assert original.is_success, original.text
    backup = original.json()
    assert backup["version"] == 4
    assert base64.b64decode(backup["assets"][0]["source"]) == PNG
    assert "storage_name" not in backup["assets"][0]
    response = (
        client.post(f"/projects/{project_id}/duplicate")
        if method == "duplicate" else _restore(client, backup)
    )
    assert response.is_success, response.text
    copy_id = response.json()["id"]
    copy = client.get(f"/projects/{copy_id}/backup").json()
    assert copy["version"] == 4
    assert copy["assets"][0]["id"] != asset_id
    assert base64.b64decode(copy["assets"][0]["source"]) == PNG
    assert copy["shots"][0]["id"] != backup["shots"][0]["id"]
    assert copy["shots"][0]["status"] == "draft"
    assert copy["bible_entries"][0]["id"] != backup["bible_entries"][0]["id"]
    assert {
        (link["target_kind"], link["target_id"]) for link in copy["asset_links"]
    } == {
        ("bible_entry", copy["bible_entries"][0]["id"]),
        ("shot", copy["shots"][0]["id"]),
        ("storyboard", copy["shots"][0]["id"]),
    }
    assert {link["asset_id"] for link in copy["asset_links"]} == {copy["assets"][0]["id"]}
    with Session(engine) as session:
        original_row = session.get(ProjectAsset, asset_id)
        copy_row = session.get(ProjectAsset, copy["assets"][0]["id"])
        assert original_row.storage_name != copy_row.storage_name
        original_path = settings.UPLOAD_DIR / "assets" / original_row.storage_name
        copy_path = settings.UPLOAD_DIR / "assets" / copy_row.storage_name
        assert original_path.read_bytes() == copy_path.read_bytes() == PNG

    assert client.delete(f"/projects/{project_id}").is_success
    assert not original_path.exists()
    assert copy_path.read_bytes() == PNG
    with Session(engine) as session:
        assert session.get(ProjectAsset, asset_id) is None
        assert session.exec(select(AssetLink).where(AssetLink.asset_id == asset_id)).all() == []
    assert client.get(f"/projects/{copy_id}/backup").json() == copy


@pytest.mark.parametrize("malformed", ["missing target", "invalid file"])
def test_asset_restore_failure_leaves_no_project_or_staged_files(client, asset_project, malformed):
    project, _, _ = asset_project
    backup = client.get(f"/projects/{project}/backup").json()
    if malformed == "missing target":
        backup["asset_links"][0]["target_id"] = 10000
    else:
        backup["assets"].append({**backup["assets"][0], "id": 10000, "source": "aW52YWxpZA=="})
    before_projects = client.get("/projects/catalog").json()
    before_files = {path for path in settings.UPLOAD_DIR.rglob("*") if path.is_file()}
    response = _restore(client, backup)
    assert response.status_code == 400, response.text
    assert client.get("/projects/catalog").json() == before_projects
    assert {path for path in settings.UPLOAD_DIR.rglob("*") if path.is_file()} == before_files


def test_unsafe_asset_relationship_blocks_project_deletion(client, asset_project):
    project, asset_id, engine = asset_project
    foreign = client.post("/projects", json={"name": "Another project"}).json()["id"]
    entry = client.post(
        f"/projects/{foreign}/bible/entries", json={"name": "Foreign", "category": "prop"},
    ).json()["id"]
    with Session(engine) as session:
        session.add(AssetLink(asset_id=asset_id, target_kind="bible_entry", target_id=entry))
        session.commit()
    for project_id in (project, foreign):
        assert client.get(f"/projects/{project_id}/backup").status_code == 409
        assert client.delete(f"/projects/{project_id}").status_code == 409


def test_missing_asset_blocks_portable_copy_until_relinked(client, asset_project):
    project, asset_id, engine = asset_project
    with Session(engine) as session:
        asset = session.get(ProjectAsset, asset_id)
        (settings.UPLOAD_DIR / "assets" / asset.storage_name).unlink()

    assert client.get(f"/projects/{project}/backup").status_code == 409
    assert client.post(f"/projects/{project}/duplicate").status_code == 409
    assert len(client.get("/projects/catalog").json()) == 1
    asset_url = f"/projects/{project}/assets/{asset_id}"
    restored = client.post(
        f"{asset_url}/relink", files={"file": ("key.png", PNG, "image/png")},
    )
    assert restored.is_success, restored.text
    assert len(restored.json()["links"]) == 3
    assert client.get(f"{asset_url}/content").content == PNG
    backup = client.get(f"/projects/{project}/backup")
    assert backup.is_success, backup.text
    assert len(backup.json()["asset_links"]) == 3
