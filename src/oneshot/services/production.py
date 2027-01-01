"""Persist the shoot schedule independently from screenplay and shot order."""

from datetime import timedelta

from sqlmodel import Session, select

from oneshot.db_models import ProductionSchedule, Project, Scene, Screenplay
from oneshot.schemas import CallSheetRequest, ProductionDocument, ProductionState
from oneshot.services.errors import ConflictError, InvalidDataError, NotFoundError
from oneshot.services.export_service import render_call_sheet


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
        referenced.update(progress.scene_id for progress in payload.schedule.scene_progress)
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


def call_sheet_pdf(screenplay_id: int, payload: CallSheetRequest, session: Session) -> tuple[bytes, int, str]:
    with session.begin():
        session.connection().exec_driver_sql("BEGIN")
        screenplay = _screenplay(screenplay_id, session)
        saved = session.get(ProductionSchedule, screenplay_id)
        if saved is None or saved.version != payload.version:
            raise ConflictError("This schedule changed elsewhere. Reload it before exporting.")
        schedule = ProductionDocument.model_validate(saved.data)
        day = next((item for item in schedule.days if item.id == payload.day_id), None)
        if day is None or not day.confirmed:
            raise ConflictError("Save and confirm this shoot day before exporting.")
        if [row.scene_id for row in payload.scenes] != day.scene_ids:
            raise ConflictError("The call sheet no longer matches the saved shooting order.")
        if payload.call != day.call or payload.wrap - payload.call != timedelta(hours=12):
            raise InvalidDataError("Call and wrap must match the saved 12-hour shoot day.")
        start = payload.call
        for row in payload.scenes:
            if row.start != start or not row.start < row.end <= payload.wrap:
                raise InvalidDataError("Scene slots must be in shooting order and within call and wrap.")
            start = row.end
        if any(not payload.call <= actor.time < payload.wrap for actor in payload.actor_calls):
            raise InvalidDataError("Actor calls must be within the shoot day.")

        project = session.get(Project, screenplay.project_id)
        rows = session.exec(select(Scene).where(
            Scene.screenplay_id == screenplay_id, Scene.project_id == screenplay.project_id,
            Scene.id.in_(day.scene_ids),
        ))
        scenes = {scene.id: (scene.scene_number, scene.heading) for scene in rows}
        if project is None or scenes.keys() != set(day.scene_ids):
            raise ConflictError("The saved schedule references missing project data.")
        title = (project.name, screenplay.filename, day.name)
        project_id = screenplay.project_id

    return render_call_sheet(*title, scenes, payload), project_id, day.name
