"""Named scene alternatives keep draft snapshots separate from canonical shots."""

from sqlmodel import Session, select

from oneshot.db_models import AlternateShotPlan, Scene, Shot
from oneshot.schemas import Shot as ShotRead
from oneshot.schemas import ShotDraftEditRequest
from oneshot.services import shot_service
from oneshot.services.errors import ConflictError, InvalidDataError, NotFoundError


def _scene(scene_id: int, session: Session) -> Scene:
    scene = session.get(Scene, scene_id)
    if scene is None:
        raise NotFoundError(f"Scene {scene_id} not found")
    return scene


def _plan(scene_id: int, plan_id: int, session: Session) -> AlternateShotPlan:
    plan = session.get(AlternateShotPlan, plan_id)
    if plan is None or plan.scene_id != scene_id:
        raise NotFoundError("Alternate shot plan not found in this scene.")
    return plan


def list_plans(scene_id: int, session: Session) -> list[AlternateShotPlan]:
    _scene(scene_id, session)
    return list(session.exec(
        select(AlternateShotPlan).where(AlternateShotPlan.scene_id == scene_id).order_by(AlternateShotPlan.id)
    ).all())


def create_plan(scene_id: int, name: str, session: Session) -> AlternateShotPlan:
    with session.begin():
        session.connection().exec_driver_sql("BEGIN IMMEDIATE")
        scene = _scene(scene_id, session)
        drafts = [
            shot.model_copy(update={"id": -shot.id}).model_dump(mode="json")
            for shot in shot_service.list_shot_schemas(scene, session)
            if shot.status != "approved"
        ]
        if not drafts:
            raise ConflictError("Add a draft to the main plan before creating an alternate.")
        plan = AlternateShotPlan(scene_id=scene_id, name=name, drafts=drafts)
        session.add(plan)
    return plan


def rename_plan(scene_id: int, plan_id: int, name: str, session: Session) -> AlternateShotPlan:
    with session.begin():
        session.connection().exec_driver_sql("BEGIN IMMEDIATE")
        plan = _plan(scene_id, plan_id, session)
        plan.name = name
    return plan


def delete_plan(scene_id: int, plan_id: int, session: Session) -> None:
    with session.begin():
        session.connection().exec_driver_sql("BEGIN IMMEDIATE")
        session.delete(_plan(scene_id, plan_id, session))


def _drafts(plan: AlternateShotPlan) -> list[Shot]:
    return [Shot.model_validate(draft) for draft in plan.drafts]


def _combined(drafts: list[Shot], scene: Scene, session: Session, limits: dict) -> list[ShotRead]:
    approved = [shot for shot in shot_service.list_shots(scene.id, session) if shot.status == "approved"]
    occupied = {shot.position for shot in approved}
    next_number = max((shot.shot_number for shot in approved), default=0) + 1
    position = 0
    for offset, draft in enumerate(drafts):
        position = max(draft.position, position + 1)
        # New main approvals may occupy slots captured by an older alternate.
        while position in occupied:
            position += 1
        draft.position = position
        draft.shot_number = next_number + offset
        shot_service._strip_auto_continuity(draft)
    ordered = sorted([*approved, *drafts], key=lambda shot: (shot.position, shot.id))
    shot_service.build_continuity_links(ordered, scene.scene_number)
    return [shot_service.to_schema(shot, scene.scene_number, limits) for shot in ordered]


def _limits(scene: Scene, session: Session) -> dict:
    return shot_service.effective_constraints(session, scene.project_id, scene.id)


def get_shots(scene_id: int, plan_id: int, session: Session) -> list[ShotRead]:
    with session.begin():
        session.connection().exec_driver_sql("BEGIN")
        scene = _scene(scene_id, session)
        return _combined(_drafts(_plan(scene_id, plan_id, session)), scene, session, _limits(scene, session))


def _save(plan: AlternateShotPlan, drafts: list[Shot], scene: Scene) -> None:
    plan.drafts = [shot_service.to_schema(draft, scene.scene_number).model_dump(mode="json") for draft in drafts]


def edit_drafts(scene_id: int, plan_id: int, payload: ShotDraftEditRequest, session: Session) -> list[ShotRead]:
    with session.begin():
        session.connection().exec_driver_sql("BEGIN IMMEDIATE")
        scene = _scene(scene_id, session)
        plan = _plan(scene_id, plan_id, session)
        drafts = _drafts(plan)
        requested = set(payload.shot_ids)
        targets = [draft for draft in drafts if draft.id in requested]
        if len(targets) != len(payload.shot_ids):
            raise ConflictError("Select distinct drafts from this plan. Approved shots are shared and read-only.")
        limits = _limits(scene, session)
        changes = payload.shot_changes()
        for draft in targets:
            shot_service._apply_shot_changes(draft, changes, limits, validate_unchanged=payload.preset is not None)
        _save(plan, drafts, scene)
        return _combined(drafts, scene, session, limits)


def reorder_drafts(scene_id: int, plan_id: int, shot_ids: list[int], session: Session) -> list[ShotRead]:
    with session.begin():
        session.connection().exec_driver_sql("BEGIN IMMEDIATE")
        scene = _scene(scene_id, session)
        plan = _plan(scene_id, plan_id, session)
        drafts = _drafts(plan)
        by_id = {draft.id: draft for draft in drafts}
        if len(shot_ids) != len(by_id) or set(shot_ids) != by_id.keys():
            raise InvalidDataError("Pass every draft in this plan exactly once.")
        slots = [draft.position for draft in drafts]
        ordered = [by_id[shot_id] for shot_id in shot_ids]
        for draft, position in zip(ordered, slots, strict=True):
            draft.position = position
        _save(plan, ordered, scene)
        return _combined(ordered, scene, session, _limits(scene, session))
