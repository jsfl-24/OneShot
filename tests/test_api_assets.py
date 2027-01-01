"""Project asset imports, uses, and relinking on isolated projects."""

from base64 import b64decode
from contextlib import contextmanager
from io import BytesIO
from wave import open as open_wave

import pytest

from oneshot.config import settings
from oneshot.db import get_session
from oneshot.db_models import ProjectAsset, Shot
from oneshot.services import assets

PNG = b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+aZuoAAAAASUVORK5CYII="
)


def _project(client, name="Test film"):
    response = client.post("/projects", json={"name": name})
    assert response.is_success, response.text
    return response.json()["id"]


def _entry(client, project):
    response = client.post(f"/projects/{project}/bible/entries", json={
        "category": "prop", "name": "Brass key",
    })
    assert response.is_success, response.text
    return response.json()["id"]


def _upload(client, path, name="key.png", data=PNG):
    return client.post(path, files={"file": (name, data, "application/octet-stream")})


def _draft_shot(client, project):
    response = client.post(f"/screenplays/projects/{project}/upload", files={
        "file": ("scene.txt", b"INT. ROOM - DAY\n\nMaya picks up the key.\n", "text/plain"),
    })
    assert response.is_success, response.text
    script_id = response.json()["id"]
    scene_id = client.get(f"/screenplays/{script_id}/scenes").json()["scenes"][0]["id"]
    with contextmanager(client.app.dependency_overrides[get_session])() as session:
        shot = Shot(
            scene_id=scene_id, shot_number=1, position=1, status="draft", shot_type="Wide",
            camera_angle="Eye", lens="35mm", camera_movement="Static", duration=4,
            action="Pick up key", visual_description="Wide view",
        )
        session.add(shot)
        session.flush()
        shot_id = shot.id
        session.commit()
    return shot_id


def test_import_preview_rename_and_reject_disguised_or_oversize_uploads(client, monkeypatch):
    project = _project(client)
    path = f"/projects/{project}/assets"
    imported = _upload(client, path)
    assert imported.status_code == 201, imported.text
    asset = imported.json()
    assert asset["name"] == "key"
    assert asset["byte_size"] == len(PNG)
    assert asset["missing"] is False
    assert "storage_name" not in asset
    item = f"{path}/{asset['id']}"
    assert client.get(path).json() == [asset]
    preview = client.get(f"{item}/content")
    assert preview.status_code == 200
    assert preview.headers["content-type"] == "image/png"
    assert preview.headers["x-content-type-options"] == "nosniff"
    assert preview.content == PNG
    assert client.patch(item, json={"name": "Key reference"}).json()["name"] == "Key reference"

    note = _upload(client, path, "notes.txt", b"Production note").json()
    response = client.get(f"{path}/{note['id']}/content")
    assert response.content == b"Production note"
    assert response.headers["content-type"].startswith("text/plain")
    sample = BytesIO()
    with open_wave(sample, "wb") as wave:
        wave.setparams((1, 2, 8000, 0, "NONE", "not compressed"))
        wave.writeframes(b"\x00\x00" * 80)
    audio = _upload(client, path, "silent.wav", sample.getvalue())
    assert audio.is_success, audio.text
    preview = client.get(f"{path}/{audio.json()['id']}/content")
    assert preview.content == sample.getvalue()
    assert preview.headers["content-type"] == "audio/wav"
    assert _upload(client, path, "fake.png", b"<svg/>").status_code == 422
    assert _upload(client, path, "drawing.svg", b"<svg/>").status_code == 422
    monkeypatch.setattr(assets, "ASSET_LIMIT", 16)
    assert _upload(client, path).status_code == 413
    assert len(client.get(path).json()) == 3
    assert len(list((settings.UPLOAD_DIR / "assets").iterdir())) == 3


def test_asset_links_are_project_scoped_and_protect_asset_removal(client):
    project = _project(client)
    outside = _project(client, "Other film")
    path = f"/projects/{project}/assets"
    asset = _upload(client, path).json()
    item = f"{path}/{asset['id']}"
    entry = _entry(client, project)
    foreign_entry = _entry(client, outside)
    assert client.post(f"{item}/links", json={
        "target_kind": "bible_entry", "target_id": foreign_entry,
    }).status_code == 404
    assert client.get(f"/projects/{outside}/assets/{asset['id']}/content").status_code == 404

    shot_id = _draft_shot(client, project)
    session_scope = contextmanager(client.app.dependency_overrides[get_session])

    def link(kind, target):
        return client.post(f"{item}/links", json={"target_kind": kind, "target_id": target})

    created = link("bible_entry", entry)
    assert created.is_success, created.text
    assert created.json()["links"][0]["label"] == "Brass key"
    assert link("bible_entry", entry).json()["links"] == created.json()["links"]
    assert link("shot", shot_id).is_success
    assert link("storyboard", shot_id).status_code == 409
    with session_scope() as session:
        session.get(Shot, shot_id).status = "approved"
        session.commit()
    assert link("storyboard", shot_id).is_success
    with session_scope() as session:
        session.get(Shot, shot_id).status = "draft"
        session.commit()
    uses = client.get(path).json()[0]["links"]
    assert [use["target_kind"] for use in uses] == ["bible_entry", "shot", "storyboard"]
    assert uses[-1]["label"] == "Scene 1 · Shot 1"
    assert client.delete(item).status_code == 409
    for use in uses:
        assert client.delete(f"{item}/links/{use['id']}").status_code == 204
    assert client.delete(item).status_code == 204
    assert client.get(path).json() == []
    assert list((settings.UPLOAD_DIR / "assets").iterdir()) == []


def test_storyboard_frame_links_require_an_image(client):
    project = _project(client)
    path = f"/projects/{project}/assets"
    shot_id = _draft_shot(client, project)
    with contextmanager(client.app.dependency_overrides[get_session])() as session:
        session.get(Shot, shot_id).status = "approved"
        session.commit()

    note = _upload(client, path, "notes.txt", b"Production note").json()
    image = _upload(client, path).json()
    frame = {"target_kind": "storyboard", "target_id": shot_id}
    rejected = client.post(f"{path}/{note['id']}/links", json=frame)
    assert rejected.status_code == 422, rejected.text
    assert client.get(f"{path}/{note['id']}").json()["links"] == []
    linked = client.post(f"{path}/{image['id']}/links", json=frame)
    assert linked.is_success, linked.text
    assert linked.json()["links"][0]["target_kind"] == "storyboard"


def test_shot_planning_links_previews_and_unlinks_draft_references(client):
    project = _project(client)
    draft = _draft_shot(client, project)
    approved = _draft_shot(client, project)
    path = f"/projects/{project}/assets"
    asset = _upload(client, path).json()
    item = f"{path}/{asset['id']}"
    links = f"{item}/links"
    params = {"draft_only": True}

    def link(shot_id):
        return client.post(links, params=params, json={
            "target_kind": "shot", "target_id": shot_id,
        })

    before_approval = link(approved).json()["links"][0]
    with contextmanager(client.app.dependency_overrides[get_session])() as session:
        session.get(Shot, approved).status = "approved"
        session.commit()

    response = link(draft)
    assert response.status_code == 201, response.text
    uses = response.json()["links"]
    assert [use["target_id"] for use in uses] == [approved, draft]
    assert client.get(f"{item}/content").content == PNG
    assert link(approved).status_code == 409
    assert client.delete(f"{links}/{before_approval['id']}", params=params).status_code == 409
    assert client.get(item).json()["links"] == uses
    assert client.delete(f"{links}/{uses[1]['id']}", params=params).status_code == 204
    assert client.get(item).json()["links"] == [before_approval]
    assert client.get(f"{item}/content").content == PNG
    assert client.delete(f"{links}/{before_approval['id']}").status_code == 204


@pytest.mark.parametrize("corrupt", [False, True])
def test_relink_missing_asset_keeps_id_display_name_and_links(client, corrupt):
    project = _project(client)
    path = f"/projects/{project}/assets"
    asset = _upload(client, path).json()
    item = f"{path}/{asset['id']}"
    assert client.post(f"{item}/links", json={
        "target_kind": "bible_entry", "target_id": _entry(client, project),
    }).is_success
    before = client.get(item).json()
    assert _upload(client, f"{item}/relink").status_code == 409
    folder = settings.UPLOAD_DIR / "assets"
    [original] = list(folder.iterdir())
    if corrupt:
        original.write_bytes(b"x" * len(PNG))
    else:
        original.unlink()
    assert client.get(item).json()["missing"] is True
    assert client.get(f"{item}/content").status_code == 409
    assert _upload(client, f"{item}/relink", "notes.txt", b"Wrong type").status_code == 422
    assert list(folder.iterdir()) == ([original] if corrupt else [])

    relinked = _upload(client, f"{item}/relink", "moved-key.png")
    assert relinked.is_success, relinked.text
    assert relinked.json() == {**before, "filename": "moved-key.png"}
    assert client.get(f"{item}/content").content == PNG
    assert not original.exists()


def test_asset_path_tampering_cannot_read_or_delete_an_unmanaged_file(client, tmp_path):
    project = _project(client)
    path = f"/projects/{project}/assets"
    asset = _upload(client, path, "safe.txt", b"Example").json()
    item = f"{path}/{asset['id']}"
    outside = tmp_path / "outside.txt"
    outside.write_text("Private", encoding="utf-8")
    with contextmanager(client.app.dependency_overrides[get_session])() as session:
        session.get(ProjectAsset, asset["id"]).storage_name = str(outside)
        session.commit()
    assert client.get(item).json()["missing"] is True
    assert client.get(f"{item}/content").status_code == 409
    assert client.delete(item).status_code == 204
    assert outside.read_text(encoding="utf-8") == "Private"
