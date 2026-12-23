"""Tests for the screenplay ingestion service."""

import io
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi import UploadFile
from sqlalchemy import event
from sqlmodel import Session, SQLModel, create_engine, select

from oneshot.config import settings
from oneshot.db_models import Project, Scene, Screenplay
from oneshot.services import screenplay_service
from oneshot.services.errors import NotFoundError


def test_ingest_rechecks_missing_project_after_extraction(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "UPLOAD_DIR", tmp_path / "uploads")
    engine = create_engine("sqlite://")
    SQLModel.metadata.create_all(engine)
    upload = UploadFile(filename="script.txt", file=io.BytesIO(b"INT. HOME - DAY\nTest."))
    with Session(engine) as session:
        with pytest.raises(NotFoundError):
            screenplay_service.ingest_screenplay(upload, 11, session)
        assert not session.exec(select(Screenplay)).all()
        assert not session.exec(select(Scene)).all()
    assert not list(settings.UPLOAD_DIR.iterdir())


@pytest.mark.parametrize("stage", ["copy", "extract", "scene_insert", "commit", "collision"])
def test_failed_upload_preserves_existing_rows_and_source(tmp_path, monkeypatch, stage):
    monkeypatch.setattr(settings, "UPLOAD_DIR", tmp_path / "uploads")
    engine = create_engine("sqlite://")
    SQLModel.metadata.create_all(engine)

    def upload(text):
        return UploadFile(filename="script.txt", file=io.BytesIO(text))

    original = b"INT. HOME - DAY\nOld scene."
    with Session(engine) as session:
        session.add(Project(id=1, name="Test"))
        session.commit()
        saved, scenes = screenplay_service.ingest_screenplay(upload(original), 1, session)
        source = Path(saved.source_path)
        saved_id, scene_id = saved.id, scenes[0].id

    def fail(*args):
        raise OSError("Simulated upload failure")

    with Session(engine) as session:
        if stage == "copy":
            def partial_copy(src, dest):
                dest.write(src.read(4))
                fail()

            monkeypatch.setattr(screenplay_service.shutil, "copyfileobj", partial_copy)
        elif stage == "extract":
            monkeypatch.setattr(screenplay_service, "extract", fail)
        elif stage == "scene_insert":
            def after_flush(session, context):
                if any(isinstance(row, Scene) for row in session.new):
                    fail()

            event.listen(session, "after_flush", after_flush)
        elif stage == "commit":
            monkeypatch.setattr(session, "commit", fail)
        else:
            monkeypatch.setattr(
                screenplay_service.uuid, "uuid4", lambda: SimpleNamespace(hex=source.stem)
            )

        with pytest.raises(OSError):
            screenplay_service.ingest_screenplay(upload(b"EXT. LAKE - DAY\nNew."), 1, session)
        transaction_open = session.in_transaction()

    with Session(engine) as session:
        assert session.exec(select(Screenplay.id)).all() == [saved_id]
        assert session.exec(select(Scene.id)).all() == [scene_id]
    assert list(settings.UPLOAD_DIR.iterdir()) == [source]
    assert source.read_bytes() == original
    assert not transaction_open


def test_extract_and_persist_screenplay(sample_screenplay_path):
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}
    )
    SQLModel.metadata.create_all(engine)

    upload = UploadFile(
        filename=sample_screenplay_path.name,
        file=io.BytesIO(sample_screenplay_path.read_bytes()),
    )

    with Session(engine) as session:
        screenplay = screenplay_service.extract_text(
            sample_screenplay_path, upload.filename, project_id=1, session=session
        )

        assert screenplay.id is not None
        assert screenplay.project_id == 1
        assert screenplay.filename == sample_screenplay_path.name
        assert screenplay.format == "txt"
        assert "COFFEE SHOP" in screenplay.extracted_text


def test_detect_and_persist_scenes(sample_screenplay_path):
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False})
    SQLModel.metadata.create_all(engine)

    with Session(engine) as session:
        screenplay = Screenplay(
            project_id=1,
            filename="sample_screenplay.txt",
            format="txt",
            source_path=str(sample_screenplay_path),
            extracted_text=sample_screenplay_path.read_text(encoding="utf-8"),
        )
        session.add(screenplay)
        session.commit()
        session.refresh(screenplay)

        scenes = screenplay_service.detect_and_persist_scenes(screenplay, session)

        assert len(scenes) == 4
        assert scenes[0].scene_number == 1
        assert scenes[0].location == "COFFEE SHOP"
        assert scenes[0].screenplay_id == screenplay.id

        stored = session.exec(select(Scene)).all()
        assert len(stored) == 4


def test_get_screenplay_and_scenes(sample_screenplay_path):
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False})
    SQLModel.metadata.create_all(engine)

    with Session(engine) as session:
        screenplay = Screenplay(
            project_id=1,
            filename="sample_screenplay.txt",
            format="txt",
            source_path=str(sample_screenplay_path),
            extracted_text=sample_screenplay_path.read_text(encoding="utf-8"),
        )
        session.add(screenplay)
        session.commit()
        session.refresh(screenplay)

        screenplay_service.detect_and_persist_scenes(screenplay, session)

        found = screenplay_service.get_screenplay(screenplay.id, session)
        assert found is not None
        assert found.filename == "sample_screenplay.txt"

        scenes = screenplay_service.list_scenes(screenplay.id, session)
        assert len(scenes) == 4
