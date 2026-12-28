"""Film Bible records follow project lifecycle and backups."""

import json

import pytest
from sqlmodel import Session, create_engine, select

from oneshot.config import settings
from oneshot.db_models import FilmBibleEntry, Scene, SceneElement
from oneshot.services import project_service


@pytest.fixture()
def bible_project(client, tmp_path, sample_screenplay_path):
    project_id = client.post("/projects", json={"name": "Maya's film"}).json()["id"]
    upload = client.post(
        f"/screenplays/projects/{project_id}/upload",
        files={"file": ("script.txt", sample_screenplay_path.read_bytes(), "text/plain")},
    )
    assert upload.status_code == 200
    engine = create_engine(f"sqlite:///{tmp_path / 'test.db'}")
    try:
        with Session(engine) as session:
            scenes = session.exec(
                select(Scene).where(Scene.project_id == project_id).order_by(Scene.scene_number)
            ).all()
            key = FilmBibleEntry(
                project_id=project_id,
                name="Brass key",
                category="prop",
                aliases=["Key"],
                version=3,
                creation_key="create-key",
                creation_payload="retry data",
            )
            maya = FilmBibleEntry(project_id=project_id, name="Maya", category="character")
            session.add_all([key, maya])
            session.flush()
            for scene, note in zip(scenes[:2], ("Left hand", "Inside pocket"), strict=True):
                session.add(SceneElement(
                    scene_id=scene.id, entry_id=key.id, notes=note, quantity=1, version=4,
                    source_kind="manual", evidence="A brass key", source_snapshot="sample-source",
                ))
            session.commit()
        yield project_id, engine
    finally:
        engine.dispose()


def _restore(client, backup):
    return client.post(
        "/projects/restore-backup",
        files={"file": ("backup.json", json.dumps(backup), "application/json")},
    )


@pytest.mark.parametrize("method", ["duplicate", "backup"])
@pytest.mark.parametrize(("entry_status", "approved_versions"), [
    ("draft", [None, None]),
    ("approved", [3, 2]),
    ("draft", [2, 2]),
])
def test_bible_copy_remaps_both_sides_and_preserves_links(
    client, bible_project, method, entry_status, approved_versions,
):
    source_id, engine = bible_project
    with Session(engine) as session:
        key = session.exec(select(FilmBibleEntry).where(FilmBibleEntry.name == "Brass key")).one()
        key.status = entry_status
        links = session.exec(
            select(SceneElement).where(SceneElement.entry_id == key.id).order_by(SceneElement.id)
        ).all()
        for link, approved_version in zip(links, approved_versions, strict=True):
            link.status = "draft" if approved_version is None else "approved"
            link.approved_entry_version = approved_version
        session.commit()

    assert client.post(f"/projects/{source_id}/archive").status_code == 200
    backup = client.get(f"/projects/{source_id}/backup").json()
    if any(version is not None for version in approved_versions):
        assert backup["version"] == 3
        assert [link["approved_entry_version"] for link in backup["scene_elements"]] == (
            approved_versions
        )
    else:
        assert backup["version"] == 2
        assert all("approved_entry_version" not in link for link in backup["scene_elements"])
    assert all("creation_key" not in row and "creation_payload" not in row
               for row in backup["bible_entries"])
    assert client.post(f"/projects/{source_id}/restore").status_code == 200
    assert client.get(f"/projects/{source_id}/backup").json() == backup
    if method == "backup":
        response = _restore(client, backup)
        assert response.status_code == 201, response.json()
    else:
        response = client.post(f"/projects/{source_id}/duplicate")
        assert response.status_code == 200, response.json()
    copy_id = response.json()["id"]
    assert copy_id != source_id

    with Session(engine) as session:
        copied_entries = session.exec(
            select(FilmBibleEntry).where(FilmBibleEntry.project_id == copy_id)
        ).all()
        assert {row.name for row in copied_entries} == {"Maya", "Brass key"}
        copied_key = next(row for row in copied_entries if row.name == "Brass key")
        assert (copied_key.aliases, copied_key.version) == (["Key"], 3)
        assert copied_key.status == entry_status
        assert copied_key.creation_key is None
        assert copied_key.creation_payload is None
        original_key = session.exec(select(FilmBibleEntry).where(
            FilmBibleEntry.project_id == source_id, FilmBibleEntry.name == "Brass key"
        )).one()
        assert original_key.id != copied_key.id
        assert original_key.creation_key == "create-key"
        copied_links = session.exec(
            select(SceneElement, Scene).join(Scene, Scene.id == SceneElement.scene_id)
            .where(SceneElement.entry_id == copied_key.id).order_by(Scene.scene_number)
        ).all()
        assert [(scene.project_id, link.notes) for link, scene in copied_links] == [
            (copy_id, "Left hand"), (copy_id, "Inside pocket"),
        ]
        assert all(link.quantity == 1 and link.version == 4 and link.evidence == "A brass key"
                   and link.source_snapshot == "sample-source" for link, _ in copied_links)
        assert [link.approved_entry_version for link, _ in copied_links] == approved_versions
        assert [link.status for link, _ in copied_links] == [
            "approved" if version is not None else "draft" for version in approved_versions
        ]
        copied_key.name = "Copied key"
        session.add(copied_key)
        session.commit()
        assert original_key.name == "Brass key"

    with engine.begin() as connection:
        for table, reference in (("film_bible_entries", "entry_id"), ("scenes", "scene_id")):
            connection.exec_driver_sql(f"""
                CREATE TRIGGER require_links_removed_{table} BEFORE DELETE ON {table}
                WHEN EXISTS (SELECT 1 FROM scene_elements WHERE {reference} = OLD.id)
                BEGIN SELECT RAISE(ABORT, 'scene links must be deleted first'); END
            """)
    assert client.delete(f"/projects/{copy_id}").status_code == 200
    assert client.get(f"/projects/{source_id}/backup").json() == backup
    with Session(engine) as session:
        assert len(session.exec(select(FilmBibleEntry)).all()) == 2
        assert len(session.exec(select(SceneElement)).all()) == 2


def test_empty_bible_uses_and_restores_v1_backup(client):
    project_id = client.post("/projects", json={"name": "Empty"}).json()["id"]
    backup = client.get(f"/projects/{project_id}/backup").json()
    assert backup["version"] == 1
    assert "bible_entries" not in backup
    assert "scene_elements" not in backup
    response = _restore(client, backup)
    assert response.status_code == 201
    assert client.get(f"/projects/{response.json()['id']}/backup").json() == backup | {
        "project": {"name": "Empty (copy)", "description": None},
    }


def test_v3_backup_with_only_approved_entry(client, bible_project):
    project_id, engine = bible_project
    with Session(engine) as session:
        maya = session.exec(select(FilmBibleEntry).where(FilmBibleEntry.name == "Maya")).one()
        maya.status = "approved"
        session.commit()
    backup = client.get(f"/projects/{project_id}/backup").json()
    assert backup["version"] == 3
    assert all(link["approved_entry_version"] is None for link in backup["scene_elements"])
    restored = _restore(client, backup)
    assert restored.status_code == 201, restored.json()
    copied = client.get(f"/projects/{restored.json()['id']}/backup").json()
    assert next(row for row in copied["bible_entries"] if row["name"] == "Maya")["status"] == (
        "approved"
    )


def test_v3_restore_keeps_confirmed_and_stale_uses_distinct(client, bible_project):
    project_id, _ = bible_project
    catalogue = f"/projects/{project_id}/bible/entries"
    key = next(entry for entry in client.get(catalogue).json() if entry["name"] == "Brass key")
    entry_url = f"{catalogue}/{key['id']}"
    approved = client.post(f"{entry_url}/approve", json={"expected_version": key["version"]})
    assert approved.status_code == 200, approved.json()
    link_urls = []
    confirmations = []
    for link in approved.json()["usage"]:
        url = f"/projects/{project_id}/scenes/{link['scene_id']}/breakdown/{link['id']}"
        saved = client.patch(url, json={
            "expected_version": link["version"], "evidence": link["scene_heading"],
        })
        assert saved.status_code == 200, saved.json()
        updated = saved.json()
        confirmation = {
            "expected_version": updated["version"],
            "expected_entry_version": approved.json()["version"],
            "expected_source_snapshot": updated["current_source_snapshot"],
        }
        confirmed = client.post(f"{url}/confirm", json=confirmation)
        assert confirmed.status_code == 200, confirmed.json()
        assert confirmed.json()["needs_review"] is False
        link_urls.append(url)
        confirmations.append(confirmation | {"expected_version": confirmed.json()["version"]})

    changed = client.patch(entry_url, json={
        "expected_version": approved.json()["version"], "description": "Replacement key",
    })
    assert changed.status_code == 200, changed.json()
    version = changed.json()["version"]
    assert client.post(f"{entry_url}/approve", json={"expected_version": version}).status_code == 200
    confirmed = client.post(
        f"{link_urls[0]}/confirm",
        json=confirmations[0] | {"expected_entry_version": version},
    )
    assert confirmed.status_code == 200, confirmed.json()

    source = client.get(entry_url).json()["usage"]
    backup = client.get(f"/projects/{project_id}/backup").json()
    assert backup["version"] == 3
    restored = _restore(client, backup)
    assert restored.status_code == 201, restored.json()
    copied_catalogue = f"/projects/{restored.json()['id']}/bible/entries"
    copied_key = next(
        entry for entry in client.get(copied_catalogue).json() if entry["name"] == "Brass key"
    )
    copied = client.get(f"{copied_catalogue}/{copied_key['id']}").json()["usage"]
    assert [link["needs_review"] for link in copied] == [False, True]
    for before, after in zip(source, copied, strict=True):
        assert after["id"] != before["id"]
        assert after["scene_id"] != before["scene_id"]
        for field in ("status", "approved_entry_version", "source_snapshot", "evidence", "notes"):
            assert after[field] == before[field]


@pytest.mark.parametrize(("status", "approved_version"), [
    ("approved", 4),
    ("approved", None),
    ("draft", 3),
])
def test_invalid_v3_approval_fails_before_upload(
    client, bible_project, monkeypatch, status, approved_version,
):
    project_id, _ = bible_project
    backup = client.get(f"/projects/{project_id}/backup").json()
    backup["version"] = 3
    for link in backup["scene_elements"]:
        link["approved_entry_version"] = None
    backup["scene_elements"][0].update(
        status=status, approved_entry_version=approved_version
    )

    def fail_if_saved(*args, **kwargs):
        pytest.fail("Invalid approval staged an upload")

    monkeypatch.setattr(project_service, "save_source", fail_if_saved)
    assert _restore(client, backup).status_code == 400
    assert [row["id"] for row in client.get("/projects").json()] == [project_id]


@pytest.mark.parametrize("invalid", ["entry", "scene", "duplicate_link", "invalid_status"])
def test_invalid_v2_bible_backup_fails_before_upload(client, bible_project, monkeypatch, invalid):
    project_id, _ = bible_project
    backup = client.get(f"/projects/{project_id}/backup").json()
    link = backup["scene_elements"][0]
    if invalid == "entry":
        link["entry_id"] = 999
    elif invalid == "scene":
        link["scene_id"] = 999
    elif invalid == "duplicate_link":
        backup["scene_elements"].append(link | {"id": 999})
    else:
        link["status"] = "unknown"

    def fail_if_saved(*args, **kwargs):
        pytest.fail("Invalid backup staged an upload")

    monkeypatch.setattr(project_service, "save_source", fail_if_saved)
    assert _restore(client, backup).status_code == 400
    assert [row["id"] for row in client.get("/projects").json()] == [project_id]


def test_v2_restore_failure_rolls_back_rows_and_files(client, bible_project, monkeypatch):
    project_id, engine = bible_project
    backup = client.get(f"/projects/{project_id}/backup").json()
    paths = set(settings.UPLOAD_DIR.iterdir())
    insert = project_service._insert_bible_rows

    def fail_after_insert(session, *args):
        insert(session, *args)
        session.flush()
        raise ValueError("Restore failed after catalogue insert")

    monkeypatch.setattr(project_service, "_insert_bible_rows", fail_after_insert)
    assert _restore(client, backup).status_code == 400
    assert set(settings.UPLOAD_DIR.iterdir()) == paths
    assert [row["id"] for row in client.get("/projects").json()] == [project_id]
    with Session(engine) as session:
        assert len(session.exec(select(FilmBibleEntry)).all()) == 2
        assert len(session.exec(select(SceneElement)).all()) == 2


@pytest.mark.parametrize("orphan", ["entry", "scene", None])
def test_project_lifecycle_rejects_dangling_and_cross_project_links(
    client, bible_project, orphan,
):
    project_id, engine = bible_project
    foreign_id = client.post("/projects", json={"name": "Other film"}).json()["id"]
    with Session(engine) as session:
        entry = FilmBibleEntry(project_id=foreign_id, name="Other key", category="prop")
        session.add(entry)
        session.flush()
        scene = session.exec(select(Scene).where(Scene.project_id == project_id)).first()
        scene_id, entry_id = scene.id, entry.id
        if orphan == "entry":
            entry_id = 999
        elif orphan == "scene":
            scene_id = 999
            entry_id = session.exec(
                select(FilmBibleEntry.id).where(FilmBibleEntry.project_id == project_id)
            ).first()
        session.add(SceneElement(
            scene_id=scene_id, entry_id=entry_id,
            source_kind="manual",
        ))
        session.commit()

    projects = [project_id] if orphan else [project_id, foreign_id]
    for invalid_id in projects:
        assert client.get(f"/projects/{invalid_id}/backup").status_code == 409
        assert client.post(f"/projects/{invalid_id}/duplicate").status_code == 409
        assert client.delete(f"/projects/{invalid_id}").status_code == 409
        assert client.get(f"/projects/{invalid_id}").status_code == 200
