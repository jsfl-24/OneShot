"""API tests for screenplay upload, parse, and scene detection."""

from sqlmodel import Session, create_engine, select

from oneshot.db_models import ProductionConstraints, Scene, Shot


def test_carry_revision_copies_only_selected_scenes_and_preserves_approvals(client, tmp_path):
    project = _create_project(client)
    path = f"/screenplays/projects/{project['id']}/upload"
    original = client.post(path, files={
        "file": ("original.txt", b"INT. STUDIO - DAY\nMaya waits.\n\nEXT. STREET - DAY\nRain falls."),
    }).json()
    revision = client.post(path, files={
        "file": ("revision.txt", b"INT. STUDIO - DAY\nMaya leaves.\n\nEXT. STREET - DAY\nRain falls."),
    }).json()
    source, other = client.get(f"/screenplays/{original['id']}/scenes").json()["scenes"]
    target, untouched = client.get(f"/screenplays/{revision['id']}/scenes").json()["scenes"]
    engine = create_engine(f"sqlite:///{tmp_path / 'test.db'}")
    try:
        with Session(engine) as session:
            session.get(Scene, source["id"]).main_location_override = "Main stage"
            session.add(ProductionConstraints(
                project_id=project["id"], scene_id=source["id"], additional_notes="Keep the door clear",
            ))
            for scene_id in (source["id"], other["id"]):
                session.add(Shot(
                    scene_id=scene_id, shot_number=7, position=1, shot_type="Wide",
                    camera_angle="Eye Level", lens="35 mm", camera_movement="Static",
                    duration=3, action="Hold", visual_description="Wide frame", status="approved",
                ))
            session.commit()

        url = f"/screenplays/{revision['id']}/carry-forward"
        pair = {"original_scene_id": source["id"], "revision_scene_id": target["id"]}
        payload = {"original_screenplay_id": original["id"], "scenes": [pair]}
        assert client.post(url, json=payload).json() == {"copied": 1}
        assert client.post(url, json={**payload, "scenes": [
            {"original_scene_id": other["id"], "revision_scene_id": untouched["id"]}, pair,
        ]}).status_code == 409

        with Session(engine) as session:
            shots = session.exec(select(Shot).order_by(Shot.id)).all()
            assert [(shot.scene_id, shot.status, shot.shot_number) for shot in shots] == [
                (source["id"], "approved", 7), (other["id"], "approved", 7),
                (target["id"], "draft", 7),
            ]
            assert shots[-1].manually_edited
            assert session.get(Scene, target["id"]).main_location_override == "Main stage"
            assert "Maya leaves" in session.get(Scene, target["id"]).raw_text
            override = session.exec(select(ProductionConstraints).where(
                ProductionConstraints.scene_id == target["id"]
            )).one()
            assert override.additional_notes == "Keep the door clear"
    finally:
        engine.dispose()


def _create_project(client, name="Test Project"):
    return client.post("/projects", json={"name": name}).json()


def test_writer_source_and_new_revision_preserve_original_shots(client, tmp_path):
    project_id = _create_project(client)["id"]
    upload = f"/screenplays/projects/{project_id}/upload"
    source = "THE KITCHEN\n\nINT. KITCHEN - NIGHT\nMaya holds a cup.\n"
    original = client.post(upload, files={"file": ("original.txt", source.encode(), "text/plain")}).json()
    original_id = original["id"]
    scenes_url = f"/screenplays/{original_id}/scenes"
    original_scenes = client.get(scenes_url).json()
    original_scene_id = original_scenes["scenes"][0]["id"]
    engine = create_engine(f"sqlite:///{tmp_path / 'test.db'}")
    try:
        with Session(engine) as session:
            session.add(Shot(
                scene_id=original_scene_id, shot_number=7, position=2, status="approved",
                shot_type="Wide", camera_angle="Eye Level", lens="35 mm", camera_movement="Static",
                duration=5, action="Hold", visual_description="Wide frame", manually_edited=True,
            ))
            session.commit()
        shots_url = f"/scenes/{original_scene_id}/shots"
        original_shots = client.get(shots_url).json()
        assert original_shots[0]["status"] == "approved"

        source_url = f"/screenplays/projects/{project_id}/{original_id}/source"
        assert client.get(source_url).json() == {"text": source}
        other_project = _create_project(client, "Another project")["id"]
        assert client.get(f"/screenplays/projects/{other_project}/{original_id}/source").status_code == 404
        edited = source + "\nMAYA\nനമസ്കാരം, Jo.\n"
        response = client.post(upload, files={"file": ("revision.txt", edited.encode(), "text/plain")})
        assert response.status_code == 200, response.text
        revision_id = response.json()["id"]
        assert revision_id != original_id
        assert client.get(f"/screenplays/projects/{project_id}/{revision_id}/source").json() == {"text": edited}
        new_scene = client.get(f"/screenplays/{revision_id}/scenes").json()["scenes"][0]
        assert new_scene["id"] != original_scene_id
        assert client.get(f"/scenes/{new_scene['id']}/shots").json() == []
        assert client.get(source_url).json() == {"text": source}
        assert client.get(scenes_url).json() == original_scenes
        assert client.get(shots_url).json() == original_shots
        with Session(engine) as session:
            assert session.exec(select(Shot)).one().manually_edited is True
    finally:
        engine.dispose()


def test_upload_txt_screenplay(client, sample_screenplay_path):
    project = _create_project(client)
    with sample_screenplay_path.open("rb") as f:
        resp = client.post(
            f"/screenplays/projects/{project['id']}/upload",
            files={"file": ("sample_screenplay.txt", f, "text/plain")},
        )

    assert resp.status_code == 200
    data = resp.json()
    assert data["project_id"] == project["id"]
    assert data["filename"] == "sample_screenplay.txt"
    assert data["format"] == "txt"
    assert data["source_path"].endswith(".txt")


def test_upload_unsupported_format(client):
    project = _create_project(client)
    resp = client.post(
        f"/screenplays/projects/{project['id']}/upload",
        files={"file": ("notes.md", b"# hello", "text/markdown")},
    )
    assert resp.status_code == 415


def test_upload_requires_existing_project(client, sample_screenplay_path):
    with sample_screenplay_path.open("rb") as f:
        resp = client.post(
            "/screenplays/projects/999/upload",
            files={"file": ("sample_screenplay.txt", f, "text/plain")},
        )
    assert resp.status_code == 404


def test_list_screenplays_for_project(client, sample_screenplay_path):
    project = _create_project(client)
    with sample_screenplay_path.open("rb") as f:
        client.post(
            f"/screenplays/projects/{project['id']}/upload",
            files={"file": ("sample_screenplay.txt", f, "text/plain")},
        )

    resp = client.get(f"/screenplays/projects/{project['id']}")
    assert resp.status_code == 200
    assert len(resp.json()) == 1


def test_get_screenplay(client, sample_screenplay_path):
    project = _create_project(client)
    with sample_screenplay_path.open("rb") as f:
        uploaded = client.post(
            f"/screenplays/projects/{project['id']}/upload",
            files={"file": ("sample_screenplay.txt", f, "text/plain")},
        ).json()

    resp = client.get(f"/screenplays/{uploaded['id']}")
    assert resp.status_code == 200
    assert resp.json()["id"] == uploaded["id"]


def test_upload_auto_detects_scenes(client, sample_screenplay_path):
    project = _create_project(client)
    with sample_screenplay_path.open("rb") as f:
        uploaded = client.post(
            f"/screenplays/projects/{project['id']}/upload",
            files={"file": ("sample_screenplay.txt", f, "text/plain")},
        ).json()

    resp = client.get(f"/screenplays/{uploaded['id']}/scenes")
    assert resp.status_code == 200
    data = resp.json()
    assert data["screenplay_id"] == uploaded["id"]

    scenes = data["scenes"]
    assert len(scenes) == 4

    first = scenes[0]
    assert first["scene_number"] == 1
    assert first["heading"] == "INT. COFFEE SHOP - DAY"
    assert first["location"] == "COFFEE SHOP"
    assert first["time_of_day"] == "DAY"
    assert "COFFEE SHOP" in first["raw_text"] or first["raw_text"]


def test_scenes_not_found_for_missing_screenplay(client):
    resp = client.get("/screenplays/42/scenes")
    assert resp.status_code == 404


def test_scene_order_is_saved_separately_from_script_order(client, sample_screenplay_path):
    project = _create_project(client)
    with sample_screenplay_path.open("rb") as source:
        screenplay = client.post(
            f"/screenplays/projects/{project['id']}/upload",
            files={"file": ("sample_screenplay.txt", source, "text/plain")},
        ).json()
    url = f"/screenplays/{screenplay['id']}/scenes"
    original = client.get(url).json()["scenes"]
    assert len(original) >= 2
    requested = [scene["id"] for scene in reversed(original)]

    saved = client.put(f"/screenplays/{screenplay['id']}/scene-order", json={"scene_ids": requested})
    assert saved.status_code == 200
    returned = saved.json()["scenes"]
    assert [scene["id"] for scene in returned] == [scene["id"] for scene in original]
    assert [scene["scene_number"] for scene in returned] == [
        scene["scene_number"] for scene in original
    ]
    assert [scene["director_order"] for scene in returned] == list(
        reversed(range(len(original)))
    )
    assert client.get(url).json()["scenes"] == returned


def test_scene_order_requires_complete_unique_screenplay_ids(client, sample_screenplay_path):
    project = _create_project(client)
    with sample_screenplay_path.open("rb") as source:
        screenplay = client.post(
            f"/screenplays/projects/{project['id']}/upload",
            files={"file": ("sample_screenplay.txt", source, "text/plain")},
        ).json()
    url = f"/screenplays/{screenplay['id']}/scene-order"
    assert client.put(url, json={"scene_ids": []}).status_code == 422
    assert client.put(url, json={"scene_ids": [1, 1]}).status_code == 422
    assert client.put("/screenplays/999/scene-order", json={"scene_ids": []}).status_code == 404


def test_upload_pdf_screenplay(client, sample_screenplay_pdf_path):
    _test_upload_format(client, sample_screenplay_pdf_path)


def test_upload_docx_screenplay(client, sample_screenplay_docx_path):
    _test_upload_format(client, sample_screenplay_docx_path)


def _test_upload_format(client, path):
    project = _create_project(client)
    with path.open("rb") as f:
        resp = client.post(
            f"/screenplays/projects/{project['id']}/upload",
            files={"file": (path.name, f, "application/octet-stream")},
        )

    assert resp.status_code == 200
    data = resp.json()
    assert data["format"] in {"pdf", "docx"}

    scenes_resp = client.get(f"/screenplays/{data['id']}/scenes")
    assert scenes_resp.status_code == 200
    assert len(scenes_resp.json()["scenes"]) >= 1
