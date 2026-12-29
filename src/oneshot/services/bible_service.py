"""Persist Film Bible entries and their scene-specific uses."""

import hashlib
import json
from datetime import UTC, datetime

from sqlmodel import Session, select

from oneshot.ai.bible_suggestions import validated_quantity
from oneshot.db_models import AssetLink, FilmBibleEntry, Project, Scene, SceneElement, Screenplay
from oneshot.schemas import (
    FilmBibleEntryCreate,
    FilmBibleEntryUpdate,
    SceneElementAttach,
    SceneElementConfirm,
    SceneElementUpdate,
)
from oneshot.services.errors import ConflictError, InvalidDataError, NotFoundError
from oneshot.services.locations import location_identity


class EntryInUseError(ConflictError):
    """A project entry cannot be deleted while its scene links exist."""

    def __init__(self, scene_ids: list[int]) -> None:
        super().__init__("Unlink this entry from its scenes before deleting it.")
        self.scene_ids = scene_ids


class StaleBreakdownSuggestion(ConflictError):
    def __init__(self) -> None:
        super().__init__("The scene changed. Rerun suggestions before saving.")


def _get_project(session: Session, project_id: int) -> Project:
    project = session.get(Project, project_id)
    if project is None:
        raise NotFoundError("Project not found.")
    return project


def _get_entry(session: Session, project_id: int, entry_id: int) -> FilmBibleEntry:
    entry = session.get(FilmBibleEntry, entry_id)
    if entry is None or entry.project_id != project_id:
        raise NotFoundError("Film Bible entry not found in project.")
    return entry


def _get_scene(session: Session, project_id: int, scene_id: int) -> Scene:
    scene = session.exec(
        select(Scene)
        .join(Screenplay, Screenplay.id == Scene.screenplay_id)
        .where(Scene.id == scene_id, Scene.project_id == project_id, Screenplay.project_id == project_id)
    ).one_or_none()
    if scene is None:
        raise NotFoundError("Scene not found in project.")
    return scene


def _get_link(
    session: Session, project_id: int, scene_id: int, link_id: int,
) -> tuple[SceneElement, FilmBibleEntry]:
    link = session.get(SceneElement, link_id)
    if link is None or link.scene_id != scene_id:
        raise NotFoundError("Breakdown link not found in scene.")
    entry = _get_entry(session, project_id, link.entry_id)
    return link, entry


def _entry_usage(session: Session, entry: FilmBibleEntry) -> list[tuple[SceneElement, Scene]]:
    rows = session.exec(
        select(SceneElement, Scene, Screenplay.project_id)
        .outerjoin(Scene, Scene.id == SceneElement.scene_id)
        .outerjoin(Screenplay, Screenplay.id == Scene.screenplay_id)
        .where(SceneElement.entry_id == entry.id)
        .order_by(SceneElement.scene_id)
    ).all()
    if any(scene is None or scene.project_id != entry.project_id
           or screenplay_owner != entry.project_id for _, scene, screenplay_owner in rows):
        raise ConflictError("This entry has invalid scene links.")
    return [(link, scene) for link, scene, _ in rows]


def _entry_read(entry: FilmBibleEntry) -> dict:
    return entry.model_dump(exclude={"creation_key", "creation_payload"})


def _entry_detail(session: Session, entry: FilmBibleEntry) -> dict:
    return {
        **_entry_read(entry),
        "usage": [_link_read(link, scene, entry) for link, scene in _entry_usage(session, entry)],
    }


def _check_version(current: int, expected: int) -> None:
    if current != expected:
        raise ConflictError("This record changed. Reload it and retry.")


def _apply_edit(record: FilmBibleEntry | SceneElement, changes: dict) -> None:
    if any(getattr(record, field) != value for field, value in changes.items()):
        record.sqlmodel_update(changes)
        record.version += 1
        record.status = "draft"
        if isinstance(record, SceneElement):
            record.approved_entry_version = None
        record.updated_at = datetime.now(UTC)


def _digest(value: object) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def suggestion_snapshot(scene: Scene) -> str:
    """Identify the scene and source fields read by suggestions."""
    return _digest([
        scene.project_id, scene.screenplay_id, scene.id, scene.heading, scene.raw_text,
        scene.analyzed, scene.characters, location_identity(scene), scene.time_of_day,
    ])


def _check_suggestion_source(
    scene: Scene, expected: str | None, quantity: int | None, evidence: str | None,
    names: list[str],
) -> None:
    if expected is None:
        return
    if suggestion_snapshot(scene) != expected:
        raise StaleBreakdownSuggestion()
    if quantity is not None and not any(
        validated_quantity(quantity, evidence, name=name) is not None for name in names
    ):
        raise InvalidDataError("The suggestion quantity needs support in the scene excerpt.")


def _evidence_valid(scene: Scene, evidence: str | None) -> bool:
    return evidence is None or evidence in scene.raw_text or evidence in scene.heading


def _snapshot(
    scene: Scene, category: str, source_kind: str, evidence: str | None, *,
    validate_evidence: bool = True,
) -> str | None:
    if validate_evidence and not _evidence_valid(scene, evidence):
        raise InvalidDataError("Evidence must appear in the scene's screenplay text.")
    if source_kind == "manual" and evidence is None:
        return None
    source = [scene.heading, scene.raw_text]
    if category == "location":
        source.extend([*location_identity(scene), scene.time_of_day])
    if source_kind == "analysis":
        source.extend([scene.characters, scene.actions, scene.dialogue, scene.narrative_context])
    return _digest(source)


def _link_read(link: SceneElement, scene: Scene, entry: FilmBibleEntry) -> dict:
    snapshot = _snapshot(
        scene, entry.category, link.source_kind, link.evidence, validate_evidence=False
    )
    evidence_valid = _evidence_valid(scene, link.evidence)
    return {
        **link.model_dump(),
        "screenplay_id": scene.screenplay_id,
        "scene_number": scene.scene_number,
        "scene_heading": scene.heading,
        "evidence_valid": evidence_valid,
        "current_source_snapshot": snapshot,
        "needs_review": link.status == "approved" and (
            entry.status != "approved"
            or link.approved_entry_version != entry.version
            or link.source_snapshot != snapshot
            or not evidence_valid
        ),
    }


def _new_link(
    scene: Scene, entry: FilmBibleEntry, fields: dict,
) -> SceneElement:
    return SceneElement(
        scene_id=scene.id,
        entry_id=entry.id,
        **fields,
        source_snapshot=_snapshot(scene, entry.category, fields["source_kind"], fields["evidence"]),
    )


def list_entries(
    session: Session, project_id: int, category: str | None, query: str | None,
) -> list[dict]:
    _get_project(session, project_id)
    statement = select(FilmBibleEntry).where(FilmBibleEntry.project_id == project_id)
    if category is not None:
        statement = statement.where(FilmBibleEntry.category == category)
    needle = (query or "").strip().casefold()
    return [
        _entry_read(entry)
        for entry in session.exec(statement.order_by(FilmBibleEntry.name, FilmBibleEntry.id))
        if any(needle in label.casefold() for label in [entry.name, *entry.aliases])
    ]


def create_entry(session: Session, project_id: int, payload: FilmBibleEntryCreate) -> dict:
    data = payload.model_dump(exclude={"first_link", "retry_key"})
    request_digest = _digest(payload.model_dump(mode="json", exclude={"retry_key"}))
    with session.begin():
        session.connection().exec_driver_sql("BEGIN IMMEDIATE")
        _get_project(session, project_id)
        if payload.retry_key is not None:
            existing = session.exec(
                select(FilmBibleEntry).where(
                    FilmBibleEntry.project_id == project_id,
                    FilmBibleEntry.creation_key == payload.retry_key,
                )
            ).one_or_none()
            if existing is not None:
                if existing.creation_payload != request_digest:
                    raise ConflictError("This retry key was already used with different inputs.")
                return _entry_detail(session, existing)

        entry = FilmBibleEntry(
            project_id=project_id,
            **data,
            creation_key=payload.retry_key,
            creation_payload=request_digest if payload.retry_key is not None else None,
        )
        session.add(entry)
        session.flush()
        if payload.first_link is not None:
            first_link = payload.first_link
            scene = _get_scene(session, project_id, first_link.scene_id)
            _check_suggestion_source(
                scene, first_link.expected_source_snapshot, first_link.quantity, first_link.evidence,
                [entry.name, *entry.aliases],
            )
            session.add(_new_link(scene, entry, first_link.model_dump(exclude={"scene_id"})))
            session.flush()
        return _entry_detail(session, entry)


def get_entry(session: Session, project_id: int, entry_id: int) -> dict:
    _get_project(session, project_id)
    return _entry_detail(session, _get_entry(session, project_id, entry_id))


def update_entry(
    session: Session, project_id: int, entry_id: int, payload: FilmBibleEntryUpdate,
) -> dict:
    with session.begin():
        session.connection().exec_driver_sql("BEGIN IMMEDIATE")
        _get_project(session, project_id)
        entry = _get_entry(session, project_id, entry_id)
        _check_version(entry.version, payload.expected_version)
        _apply_edit(entry, payload.model_dump(exclude={"expected_version"}, exclude_unset=True))
        return _entry_detail(session, entry)


def approve_entry(session: Session, project_id: int, entry_id: int, expected_version: int) -> dict:
    with session.begin():
        session.connection().exec_driver_sql("BEGIN IMMEDIATE")
        _get_project(session, project_id)
        entry = _get_entry(session, project_id, entry_id)
        _check_version(entry.version, expected_version)
        if entry.status != "approved":
            entry.status = "approved"
            entry.updated_at = datetime.now(UTC)
        return _entry_detail(session, entry)


def delete_entry(session: Session, project_id: int, entry_id: int, expected_version: int) -> None:
    with session.begin():
        session.connection().exec_driver_sql("BEGIN IMMEDIATE")
        _get_project(session, project_id)
        entry = _get_entry(session, project_id, entry_id)
        _check_version(entry.version, expected_version)
        links = _entry_usage(session, entry)
        if links:
            raise EntryInUseError([link.scene_id for link, _ in links])
        if session.exec(select(AssetLink.id).where(
            AssetLink.target_kind == "bible_entry", AssetLink.target_id == entry_id,
        ).limit(1)).first() is not None:
            raise ConflictError("Unlink assets from this Film Bible entry before deleting it.")
        session.delete(entry)


def _scene_links(session: Session, scene: Scene) -> list[tuple[SceneElement, FilmBibleEntry]]:
    rows = session.exec(
        select(SceneElement, FilmBibleEntry)
        .outerjoin(FilmBibleEntry, FilmBibleEntry.id == SceneElement.entry_id)
        .where(SceneElement.scene_id == scene.id)
        .order_by(SceneElement.id)
    ).all()
    if any(entry is None or entry.project_id != scene.project_id for _, entry in rows):
        raise ConflictError("This scene has invalid Film Bible links.")
    return [(link, entry) for link, entry in rows]


def list_links(session: Session, project_id: int, scene_id: int) -> list[dict]:
    _get_project(session, project_id)
    scene = _get_scene(session, project_id, scene_id)
    return [_link_read(link, scene, entry) for link, entry in _scene_links(session, scene)]


def attach_entry(
    session: Session, project_id: int, scene_id: int, payload: SceneElementAttach,
) -> dict:
    with session.begin():
        session.connection().exec_driver_sql("BEGIN IMMEDIATE")
        _get_project(session, project_id)
        scene = _get_scene(session, project_id, scene_id)
        entry = _get_entry(session, project_id, payload.entry_id)
        _check_suggestion_source(
            scene, payload.expected_source_snapshot, payload.quantity, payload.evidence,
            [entry.name, *entry.aliases],
        )
        existing = session.exec(
            select(SceneElement).where(
                SceneElement.scene_id == scene_id,
                SceneElement.entry_id == entry.id,
            )
        ).one_or_none()
        if existing is not None:
            return _link_read(existing, scene, entry)

        link = _new_link(scene, entry, payload.model_dump(exclude={"entry_id"}))
        session.add(link)
        session.flush()
        return _link_read(link, scene, entry)


def update_link(
    session: Session, project_id: int, scene_id: int, link_id: int, payload: SceneElementUpdate,
) -> dict:
    with session.begin():
        session.connection().exec_driver_sql("BEGIN IMMEDIATE")
        _get_project(session, project_id)
        scene = _get_scene(session, project_id, scene_id)
        link, entry = _get_link(session, project_id, scene_id, link_id)
        _check_version(link.version, payload.expected_version)
        changes = payload.model_dump(exclude={"expected_version"}, exclude_unset=True)
        source_kind = changes.get("source_kind", link.source_kind)
        evidence = changes.get("evidence", link.evidence)
        if (source_kind, evidence) != (link.source_kind, link.evidence):
            changes["source_snapshot"] = _snapshot(scene, entry.category, source_kind, evidence)
        _apply_edit(link, changes)
        return _link_read(link, scene, entry)


def confirm_link(
    session: Session, project_id: int, scene_id: int, link_id: int, payload: SceneElementConfirm,
) -> dict:
    with session.begin():
        session.connection().exec_driver_sql("BEGIN IMMEDIATE")
        _get_project(session, project_id)
        scene = _get_scene(session, project_id, scene_id)
        link, entry = _get_link(session, project_id, scene_id, link_id)
        _check_version(link.version, payload.expected_version)
        _check_version(entry.version, payload.expected_entry_version)
        if entry.status != "approved":
            raise ConflictError("Approve the Film Bible entry before confirming this scene use.")
        snapshot = _snapshot(
            scene, entry.category, link.source_kind, link.evidence, validate_evidence=False
        )
        if snapshot != payload.expected_source_snapshot:
            raise ConflictError("The scene source changed. Reload it and review the evidence.")
        if not _evidence_valid(scene, link.evidence):
            raise InvalidDataError("Update the evidence before confirming this scene use.")
        if (link.status, link.approved_entry_version, link.source_snapshot) != (
            "approved", entry.version, snapshot
        ):
            link.status = "approved"
            link.approved_entry_version = entry.version
            link.source_snapshot = snapshot
            link.updated_at = datetime.now(UTC)
        return _link_read(link, scene, entry)


def delete_link(
    session: Session, project_id: int, scene_id: int, link_id: int, expected_version: int,
) -> None:
    with session.begin():
        session.connection().exec_driver_sql("BEGIN IMMEDIATE")
        _get_project(session, project_id)
        _get_scene(session, project_id, scene_id)
        link, _ = _get_link(session, project_id, scene_id, link_id)
        _check_version(link.version, expected_version)
        session.delete(link)
