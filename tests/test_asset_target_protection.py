"""Prevent routine target edits from dropping attached project assets."""

from contextlib import contextmanager

from oneshot.db import get_session
from oneshot.db_models import AssetLink, ProjectAsset
from tests.test_api_shots import _first_scene, _generate, _mock_shots, _upload


def _link_asset(client, project_id, kind, target_id):
    with contextmanager(client.app.dependency_overrides[get_session])() as session:
        asset = ProjectAsset(
            project_id=project_id, name="Reference", filename="ref.txt",
            media_type="text/plain", byte_size=1, storage_name="test-reference.txt",
        )
        session.add(asset)
        session.flush()
        session.add(AssetLink(asset_id=asset.id, target_kind=kind, target_id=target_id))
        session.commit()


def test_film_bible_entry_with_assets_cannot_be_deleted(client):
    project = client.post("/projects", json={"name": "Example"}).json()
    url = f"/projects/{project['id']}/bible/entries"
    entry = client.post(url, json={"name": "Brass key", "category": "prop"}).json()
    entry_url = f"{url}/{entry['id']}"
    _link_asset(client, project["id"], "bible_entry", entry["id"])
    response = client.delete(entry_url, params={"expected_version": entry["version"]})
    assert response.status_code == 409
    assert "Unlink assets" in response.json()["detail"]
    assert client.get(entry_url).json() == entry


async def test_draft_with_assets_cannot_be_deleted_undone_or_regenerated(client, monkeypatch):
    await _mock_shots(monkeypatch)
    project, script = _upload(client)
    scene = _first_scene(client, script)
    shot = _generate(client, scene)["shots"][0]
    _link_asset(client, project["id"], "shot", shot["id"])
    path = f"/scenes/{scene['id']}/shots"
    before = client.get(path).json()
    assert client.delete(f"/shots/{shot['id']}").status_code == 409
    undo = client.post(f"/shots/scenes/{scene['id']}/undo", json={
        "before": before[1:], "expected": before,
    })
    assert undo.status_code == 409
    assert "Unlink assets" in undo.json()["detail"]

    preview = client.post("/shots/replacement-preview", json={"scene_id": scene["id"]})
    assert preview.is_success, preview.text
    replace = client.post("/shots/generate", json={
        "scene_id": scene["id"], "replace_existing": True,
        "confirmed_snapshot_id": preview.json()["snapshot_id"],
    })
    assert replace.status_code == 409
    assert "Unlink assets" in replace.json()["detail"]
    assert client.get(path).json() == before
