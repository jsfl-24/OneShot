"""Preview and carry existing scene links to matching revision scenes."""

from sqlmodel import Session, select

from oneshot.db_models import FilmBibleEntry, SceneElement, Screenplay
from oneshot.schemas import (
    BreakdownCarryPreview,
    BreakdownCarryPreviewRequest,
    BreakdownCarryRequest,
    CarryLinkPreview,
    CarryScenePreview,
)
from oneshot.services.bible_service import _digest, _get_project, _get_scene, _new_link, _snapshot
from oneshot.services.errors import ConflictError, InvalidDataError, NotFoundError


def _preview(
    session: Session, project_id: int, request: BreakdownCarryPreviewRequest
) -> BreakdownCarryPreview:
    _get_project(session, project_id)
    original = session.get(Screenplay, request.original_screenplay_id)
    revision = session.get(Screenplay, request.revision_screenplay_id)
    if (
        original is None or revision is None
        or original.project_id != project_id or revision.project_id != project_id
    ):
        raise NotFoundError("Screenplay pair not found in the project.")
    if original.id == revision.id:
        raise InvalidDataError("Choose two different screenplays.")
    if (
        len({pair.original_scene_id for pair in request.scenes}) != len(request.scenes)
        or len({pair.revision_scene_id for pair in request.scenes}) != len(request.scenes)
    ):
        raise InvalidDataError("Each scene can be selected only once.")

    scenes: list[CarryScenePreview] = []
    snapshots = []
    for pair in request.scenes:
        source = _get_scene(session, project_id, pair.original_scene_id)
        target = _get_scene(session, project_id, pair.revision_scene_id)
        if source.screenplay_id != original.id or target.screenplay_id != revision.id:
            raise NotFoundError("Selected scene does not belong to the screenplay pair.")
        if source.heading.upper().split() != target.heading.upper().split():
            raise ConflictError("Selected scenes must have matching headings. Compare them again.")
        occupied = session.exec(
            select(SceneElement.id).where(SceneElement.scene_id == target.id).limit(1)
        ).first() is not None
        rows = session.exec(
            select(SceneElement, FilmBibleEntry)
            .outerjoin(FilmBibleEntry, FilmBibleEntry.id == SceneElement.entry_id)
            .where(SceneElement.scene_id == source.id)
            .order_by(SceneElement.id)
        ).all()
        links = []
        versions = []
        for link, entry in rows:
            if entry is None or entry.project_id != project_id:
                raise ConflictError("The original scene has invalid Film Bible links.")
            evidence = link.evidence
            if evidence and evidence not in target.raw_text and evidence not in target.heading:
                evidence = None
            links.append(CarryLinkPreview(
                id=link.id, entry_id=entry.id, name=entry.name, notes=link.notes,
                quantity=link.quantity, evidence=evidence, evidence_lost=evidence != link.evidence,
            ))
            versions.append([link.id, link.version, entry.id, entry.version])
        scenes.append(CarryScenePreview(
            **pair.model_dump(),
            changed=(source.heading, source.raw_text) != (target.heading, target.raw_text),
            occupied=occupied,
            links=links,
        ))
        snapshots.append([
            source.id, target.id, occupied, versions,
            _snapshot(source, "location", "analysis", None),
            _snapshot(target, "location", "analysis", None),
        ])

    return BreakdownCarryPreview(
        snapshot=_digest([project_id, original.id, revision.id, snapshots]), scenes=scenes
    )


def preview(
    session: Session, project_id: int, request: BreakdownCarryPreviewRequest
) -> BreakdownCarryPreview:
    with session.begin():
        session.connection().exec_driver_sql("BEGIN")
        return _preview(session, project_id, request)


def carry(session: Session, project_id: int, request: BreakdownCarryRequest) -> int:
    selected = set(request.link_ids)
    if len(selected) != len(request.link_ids):
        raise InvalidDataError("Each link can be selected only once.")
    with session.begin():
        session.connection().exec_driver_sql("BEGIN IMMEDIATE")
        current = _preview(session, project_id, request)
        if current.snapshot != request.snapshot:
            raise ConflictError("The screenplay or Breakdown changed. Preview the copy again.")
        if not selected.issubset(link.id for scene in current.scenes for link in scene.links):
            raise InvalidDataError("A selected link is outside the preview.")
        for scene in current.scenes:
            links = [link for link in scene.links if link.id in selected]
            if not links:
                continue
            target = _get_scene(session, project_id, scene.revision_scene_id)
            if scene.occupied:
                raise ConflictError(f"Revision scene {target.scene_number} already has Breakdown links.")
            for link in links:
                entry = session.get(FilmBibleEntry, link.entry_id)
                session.add(_new_link(target, entry, {
                    "quantity": link.quantity,
                    "notes": link.notes,
                    "source_kind": "screenplay" if link.evidence else "manual",
                    "evidence": link.evidence,
                }))
        return len(selected)
