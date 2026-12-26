"""Screenplay ingestion and parsing service."""

import shutil
import uuid
from pathlib import Path
from typing import BinaryIO

from fastapi import UploadFile
from sqlmodel import Session, select

from oneshot.ai.screenplay_analyzer import analyze_screenplay as analyze_screenplay_ai
from oneshot.config import settings
from oneshot.db_models import ProductionConstraints, Project, Scene, Screenplay, Shot
from oneshot.parsers.document import extract
from oneshot.parsers.scene_detector import detect_scenes
from oneshot.schemas import RevisionCarryRequest
from oneshot.services.errors import ConflictError, InvalidDataError, NotFoundError


def carry_revision_scenes(revision_id: int, request: RevisionCarryRequest, session: Session) -> None:
    with session.begin():
        session.connection().exec_driver_sql("BEGIN IMMEDIATE")
        original = session.get(Screenplay, request.original_screenplay_id)
        revision = session.get(Screenplay, revision_id)
        if original is None or revision is None or original.project_id != revision.project_id:
            raise NotFoundError("Screenplay pair not found in the same project.")
        if original.id == revision.id:
            raise InvalidDataError("Choose two different screenplays.")
        if (
            len({pair.original_scene_id for pair in request.scenes}) != len(request.scenes)
            or len({pair.revision_scene_id for pair in request.scenes}) != len(request.scenes)
        ):
            raise InvalidDataError("Each scene can be selected only once.")

        for pair in request.scenes:
            source = session.get(Scene, pair.original_scene_id)
            target = session.get(Scene, pair.revision_scene_id)
            if (
                source is None or target is None
                or source.screenplay_id != original.id or target.screenplay_id != revision.id
                or source.project_id != original.project_id or target.project_id != revision.project_id
            ):
                raise NotFoundError("Selected scene does not belong to the screenplay pair.")
            if " ".join(source.heading.upper().split()) != " ".join(target.heading.upper().split()):
                raise InvalidDataError("Selected scenes must have matching headings.")

            target_shots = select(Shot.id).where(Shot.scene_id == target.id).limit(1)
            target_override = select(ProductionConstraints.id).where(
                ProductionConstraints.scene_id == target.id
            ).limit(1)
            if (
                target.main_location_override is not None or target.setting_override is not None
                or session.exec(target_shots).first() is not None
                or session.exec(target_override).first() is not None
            ):
                raise ConflictError(f"Revision scene {target.scene_number} already has shots or overrides.")

            target.main_location_override = source.main_location_override
            target.setting_override = source.setting_override
            source_shots = select(Shot).where(Shot.scene_id == source.id).order_by(Shot.position, Shot.id)
            for shot in session.exec(source_shots):
                session.add(Shot(
                    **shot.model_dump(exclude={
                        "id", "scene_id", "status", "manually_edited", "created_at", "updated_at",
                    }),
                    scene_id=target.id,
                    status="draft",
                    manually_edited=True,
                ))
            override = session.exec(select(ProductionConstraints).where(
                ProductionConstraints.project_id == original.project_id,
                ProductionConstraints.scene_id == source.id,
            )).first()
            if override is not None:
                session.add(ProductionConstraints(
                    **override.model_dump(exclude={
                        "id", "scene_id", "confirmed_at", "created_at", "updated_at",
                    }),
                    scene_id=target.id,
                ))


def save_source(source: BinaryIO, filename: str) -> Path:
    """Create an independent file in the uploads directory."""
    suffix = Path(filename).suffix
    destination = settings.UPLOAD_DIR / f"{uuid.uuid4().hex}{suffix}"
    destination.parent.mkdir(parents=True, exist_ok=True)
    # Acquire ownership before entering cleanup so a collision cannot remove another file.
    output = destination.open("xb")
    try:
        with output:
            shutil.copyfileobj(source, output)
    except Exception:
        destination.unlink(missing_ok=True)
        raise
    return destination


def save_upload(upload: UploadFile) -> Path:
    return save_source(upload.file, upload.filename or "file")


def extract_text(file_path: Path, filename: str, project_id: int, session: Session) -> Screenplay:
    """Flush the screenplay for its ID. The caller owns the transaction."""
    text = extract(str(file_path))
    format_ = Path(filename).suffix.lower().lstrip(".") or "txt"

    screenplay = Screenplay(
        project_id=project_id,
        filename=filename,
        format=format_,
        source_path=str(file_path),
        extracted_text=text,
    )
    session.add(screenplay)
    session.flush()
    return screenplay


def detect_and_persist_scenes(screenplay: Screenplay, session: Session) -> list[Scene]:
    """Stage detected scenes in the caller's transaction."""
    blocks = detect_scenes(screenplay.extracted_text)

    scenes = [
        Scene(
            screenplay_id=screenplay.id,
            project_id=screenplay.project_id,
            scene_number=block.scene_number,
            heading=block.heading,
            location=block.location,
            time_of_day=block.time_of_day,
            raw_text=block.raw_text,
        )
        for block in blocks
    ]
    session.add_all(scenes)
    session.flush()
    return scenes


def ingest_screenplay(
    upload: UploadFile, project_id: int, session: Session
) -> tuple[Screenplay, list[Scene]]:
    """Save, extract, persist, and scene-detect a screenplay file."""
    path = None
    try:
        path = save_upload(upload)
        screenplay = extract_text(path, upload.filename or "untitled", project_id, session)
        # The parent may have been deleted during extraction. Check under the write lock.
        if session.exec(select(Project.id).where(Project.id == project_id)).first() is None:
            raise NotFoundError(f"Project {project_id} not found")
        scenes = detect_and_persist_scenes(screenplay, session)
        session.commit()
    except Exception:
        try:
            session.rollback()
        finally:
            if path is not None:
                path.unlink(missing_ok=True)
        raise
    return screenplay, scenes


def get_project(project_id: int, session: Session) -> Project | None:
    return session.get(Project, project_id)


def list_screenplays(project_id: int, session: Session) -> list[Screenplay]:
    statement = select(Screenplay).where(Screenplay.project_id == project_id)
    return list(session.exec(statement).all())


def get_screenplay(screenplay_id: int, session: Session) -> Screenplay | None:
    return session.get(Screenplay, screenplay_id)


def list_scenes(screenplay_id: int, session: Session) -> list[Scene]:
    statement = (
        select(Scene)
        .where(Scene.screenplay_id == screenplay_id)
        .order_by(Scene.scene_number)
    )
    return list(session.exec(statement).all())


def reorder_scenes(screenplay_id: int, scene_ids: list[int], session: Session) -> list[Scene]:
    screenplay = get_screenplay(screenplay_id, session)
    if screenplay is None:
        raise NotFoundError(f"Screenplay {screenplay_id} not found")
    scenes = list_scenes(screenplay_id, session)
    existing = {scene.id for scene in scenes}
    if len(scene_ids) != len(existing) or set(scene_ids) != existing or len(set(scene_ids)) != len(scene_ids):
        raise ValueError("Scene order must contain every scene from this screenplay exactly once")
    by_id = {scene.id: scene for scene in scenes}
    for position, scene_id in enumerate(scene_ids):
        by_id[scene_id].director_order = position
    session.commit()
    return scenes


async def analyze_screenplay(
    screenplay_id: int,
    session: Session,
    provider: str | None = None,
) -> Screenplay:
    """Run LLM analysis on a screenplay and persist the structured metadata."""
    screenplay = session.get(Screenplay, screenplay_id)
    if screenplay is None:
        raise NotFoundError(f"Screenplay {screenplay_id} not found")

    result = await analyze_screenplay_ai(screenplay.extracted_text, provider=provider)
    screenplay.one_liner = result.one_liner
    screenplay.genre = result.genre
    screenplay.story_abstract = result.story_abstract
    screenplay.characters = list(result.characters)
    screenplay.analyzed = True
    session.add(screenplay)
    session.commit()
    session.refresh(screenplay)
    return screenplay
