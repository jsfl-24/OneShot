"""Persist the shoot schedule independently from screenplay and shot order."""

from sqlmodel import Session, select

from oneshot.db_models import ProductionSchedule, Project, Scene, Screenplay
from oneshot.schemas import ProductionDocument, ProductionState
from oneshot.services.errors import ConflictError, InvalidDataError, NotFoundError


def _screenplay(screenplay_id: int, session: Session) -> Screenplay:
    screenplay = session.exec(
        select(Screenplay).join(Project).where(Screenplay.id == screenplay_id)
    ).first()
    if screenplay is None:
        raise NotFoundError(f"Screenplay {screenplay_id} not found.")
    return screenplay


def get_schedule(screenplay_id: int, session: Session) -> ProductionState:
    _screenplay(screenplay_id, session)
    saved = session.get(ProductionSchedule, screenplay_id)
    if saved is None:
        return ProductionState(version=0, schedule=ProductionDocument())
    return ProductionState(version=saved.version, schedule=ProductionDocument.model_validate(saved.data))


def save_schedule(screenplay_id: int, payload: ProductionState, session: Session) -> ProductionState:
    with session.begin():
        session.connection().exec_driver_sql("BEGIN IMMEDIATE")
        screenplay = _screenplay(screenplay_id, session)
        saved = session.get(ProductionSchedule, screenplay_id)
        version = saved.version if saved is not None else 0
        if version != payload.version:
            raise ConflictError("This schedule changed elsewhere. Reload it before editing again.")

        referenced = {scene.scene_id for scene in payload.schedule.scenes}
        referenced.update(scene_id for day in payload.schedule.days for scene_id in day.scene_ids)
        if referenced and not referenced.issubset(session.exec(select(Scene.id).where(
            Scene.screenplay_id == screenplay_id, Scene.project_id == screenplay.project_id,
        ))):
            raise InvalidDataError("Every scheduled scene must belong to this screenplay revision.")

        data = payload.schedule.model_dump(mode="json")
        if saved is None:
            session.add(ProductionSchedule(screenplay_id=screenplay_id, data=data, version=version + 1))
        else:
            saved.data = data
            saved.version = version + 1
    return ProductionState(version=version + 1, schedule=payload.schedule)
