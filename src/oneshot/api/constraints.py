"""Production constraints API routes.

Project-level defaults and per-scene overrides. ``GET .../scenes/{scene_id}/constraints``
returns the merged (effective) constraints for that scene.
"""

from fastapi import APIRouter, HTTPException

from oneshot.api.deps import DbSession
from oneshot.api.errors import http_error
from oneshot.schemas import ConstraintsRead, ProductionConstraints, ProjectConstraintsUpdate
from oneshot.services import shot_service
from oneshot.services.errors import ConflictError, NotFoundError

router = APIRouter(prefix="/projects", tags=["constraints"])


def _constraints(
    session: DbSession,
    project_id: int,
    scene_id: int | None = None,
    data: ProductionConstraints | None = None,
):
    try:
        if data is not None:
            confirm = isinstance(data, ProjectConstraintsUpdate) and data.confirm
            shot_service.set_constraints(session, project_id, scene_id, data, confirm=confirm)
        return shot_service.read_constraints(session, project_id, scene_id)
    except shot_service.IncompleteConstraintsError as exc:
        raise HTTPException(
            status_code=422,
            detail={"message": str(exc), "missing_fields": exc.missing_fields},
        ) from exc
    except (ConflictError, NotFoundError) as exc:
        raise http_error(exc) from exc


@router.put("/{project_id}/constraints", response_model=ConstraintsRead)
def set_project_constraints(project_id: int, data: ProjectConstraintsUpdate, session: DbSession):
    return _constraints(session, project_id, data=data)


@router.get("/{project_id}/constraints", response_model=ConstraintsRead)
def get_project_constraints(project_id: int, session: DbSession):
    return _constraints(session, project_id)


@router.put(
    "/{project_id}/scenes/{scene_id}/constraints",
    response_model=ConstraintsRead,
)
def set_scene_constraints(
    project_id: int, scene_id: int, data: ProductionConstraints, session: DbSession
):
    return _constraints(session, project_id, scene_id, data)


@router.get(
    "/{project_id}/scenes/{scene_id}/constraints",
    response_model=ConstraintsRead,
)
def get_scene_constraints(project_id: int, scene_id: int, session: DbSession):
    """Return the effective (merged) constraints for a scene."""
    return _constraints(session, project_id, scene_id)
