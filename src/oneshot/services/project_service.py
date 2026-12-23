"""Project lifecycle service: isolated hard deletion and source cleanup."""

from pathlib import Path

from sqlalchemy import delete, or_
from sqlmodel import Session, select

from oneshot.config import settings
from oneshot.db_models import ProductionConstraints, Project, Scene, Screenplay, Shot
from oneshot.services.errors import ConflictError, NotFoundError


def _check_ownership(session: Session, project_id: int) -> None:
    """Check both directions, including rows pointing at a missing parent."""
    scenes = session.exec(
        select(Scene.id, Scene.screenplay_id)
        .outerjoin(Screenplay, Screenplay.id == Scene.screenplay_id)
        .where(
            or_(Scene.project_id == project_id, Screenplay.project_id == project_id),
            or_(Scene.project_id != project_id, Screenplay.project_id.is_distinct_from(project_id)),
        )
    ).all()
    if scenes:
        raise ConflictError(f"Project {project_id}: conflicting (scene, screenplay) IDs {scenes}")

    row = ProductionConstraints
    constraints = session.exec(
        select(row.id, row.scene_id)
        .outerjoin(Scene, Scene.id == row.scene_id)
        .where(
            row.scene_id.is_not(None),
            or_(row.project_id == project_id, Scene.project_id == project_id),
            or_(row.project_id != project_id, Scene.project_id.is_distinct_from(project_id)),
        )
    ).all()
    if constraints:
        raise ConflictError(
            f"Project {project_id}: conflicting (constraint, scene) IDs {constraints}"
        )


def _sources(session: Session, project_id: int) -> set[Path]:
    """Compare normalized paths without loading screenplay contents or following uploads."""
    root = settings.UPLOAD_DIR.resolve()
    sources = {}
    for source_id, name in session.exec(
        select(Screenplay.id, Screenplay.source_path).where(Screenplay.project_id == project_id)
    ):
        path = Path(name)
        try:
            if path.parent.resolve() == root and not path.is_symlink() and path.is_file():
                sources[path.resolve()] = source_id
        except (OSError, RuntimeError, ValueError):
            continue  # Skip unresolvable paths rather than guessing which file to delete.
    if sources:
        others = select(Screenplay.id, Screenplay.source_path).where(
            Screenplay.project_id != project_id
        )
        for other_id, name in session.exec(others.execution_options(yield_per=100)):
            try:
                owner = sources.get(Path(name).resolve())
            except (OSError, RuntimeError, ValueError):
                continue
            if owner is not None:
                raise ConflictError(f"Shared upload for screenplay IDs {owner} and {other_id}")
    return set(sources)


def delete_project(project_id: int, session: Session) -> bool:
    """Check ownership and remove children before parents under a single writer lock."""
    try:
        session.connection().exec_driver_sql("BEGIN IMMEDIATE")
        if session.get(Project, project_id) is None:
            raise NotFoundError(f"Project {project_id} not found")
        _check_ownership(session, project_id)
        sources = _sources(session, project_id)

        scene_ids = select(Scene.id).where(Scene.project_id == project_id)
        for model, condition in (
            (ProductionConstraints, ProductionConstraints.project_id == project_id),
            (Shot, Shot.scene_id.in_(scene_ids)),
            (Scene, Scene.project_id == project_id),
            (Screenplay, Screenplay.project_id == project_id),
            (Project, Project.id == project_id),
        ):
            session.execute(
                delete(model).where(condition).execution_options(synchronize_session=False)
            )
        session.commit()
    except Exception:
        session.rollback()
        raise

    for path in sources:
        try:
            path.unlink(missing_ok=True)
        except OSError:
            pass  # Database deletion succeeded. File cleanup is best effort.
    return True
