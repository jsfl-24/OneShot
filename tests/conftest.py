"""Shared pytest fixtures for OneShot."""

from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session, SQLModel, create_engine

from oneshot.config import settings
from oneshot.db import get_session
from oneshot.main import app

FIXTURES_DIR = Path(__file__).parent / "fixtures"


@pytest.fixture(autouse=True)
def _rag_settings_guard(tmp_path, monkeypatch):
    """Never let tests hit the real knowledge store or run real auto-seeding."""
    monkeypatch.setattr(settings, "RAG_AUTOSEED", False)
    monkeypatch.setattr(settings, "RAG_QDRANT_PATH", tmp_path / "qdrant")


@pytest.fixture(autouse=True)
def _rag_retrieval_stub(monkeypatch):
    """Stub knowledge retrieval so shot generation tests stay offline.

    Retrieval is mandatory in the pipeline (M6.4); a deterministic stub keeps
    existing tests from calling the embedding service or Qdrant. Retrieval
    tests override ``oneshot.services.shot_service.retrieve_knowledge``.
    """

    async def fake_retrieve(scene_id, session, constraints, *, context=None):
        return []

    monkeypatch.setattr(
        "oneshot.services.shot_service.retrieve_knowledge", fake_retrieve
    )


@pytest.fixture()
def client(tmp_path):
    db_path = tmp_path / "test.db"
    engine = create_engine(
        f"sqlite:///{db_path}", connect_args={"check_same_thread": False}
    )
    SQLModel.metadata.create_all(engine)

    def override_get_session():
        with Session(engine) as session:
            yield session

    app.dependency_overrides[get_session] = override_get_session
    settings.UPLOAD_DIR = tmp_path / "uploads"

    client = TestClient(app)
    yield client

    app.dependency_overrides.clear()
    engine.dispose()


@pytest.fixture()
def sample_screenplay_path():
    return FIXTURES_DIR / "sample_screenplay.txt"


@pytest.fixture()
def sample_screenplay_pdf_path():
    return FIXTURES_DIR / "sample_screenplay.pdf"


@pytest.fixture()
def sample_screenplay_docx_path():
    return FIXTURES_DIR / "sample_screenplay.docx"
