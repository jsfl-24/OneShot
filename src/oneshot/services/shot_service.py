"""Shot generation, validation, continuity, and constraint service.

Owns the shot-generation flow: constraint merging, LLM call, validation,
persistence, and automatic continuity links between adjacent shots.
"""

import re
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime

from sqlalchemy import or_
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlmodel import Session, select

from oneshot.ai.shot_generator import generate_shots
from oneshot.db_models import AlternateShotPlan, AssetLink, Project, Scene, Screenplay, Shot
from oneshot.db_models import (
    ProductionConstraints as ProductionConstraintsModel,
)
from oneshot.rag.retrieval import RetrievalError, retrieve_knowledge
from oneshot.schemas import (
    AIShotData,
    CameraAngle,
    CameraMovement,
    ConstraintsRead,
    ProductionConstraints,
    ShotDraftEditRequest,
    ShotListResponse,
    ShotStatus,
    ShotType,
    ShotUpdate,
    shot_ref,
)
from oneshot.schemas import (
    Shot as ShotSchema,
)
from oneshot.services import bible_context, locations, replacement, scene_service
from oneshot.services.errors import ConflictError, InvalidDataError, NotFoundError

_EMPTY_CHARACTERS: list[str] = []


# --- Queries ---

def get_shot(shot_id: int, session: Session) -> Shot | None:
    return session.get(Shot, shot_id)


def get_shot_schema(shot_id: int, session: Session) -> ShotSchema | None:
    shot = get_shot(shot_id, session)
    if shot is None:
        return None
    scene = session.get(Scene, shot.scene_id)
    if scene is None:
        raise NotFoundError(f"Scene {shot.scene_id} not found")
    return to_schema(shot, scene.scene_number, effective_constraints(session, scene.project_id, scene.id))


def list_shot_schemas(scene: Scene, session: Session) -> list[ShotSchema]:
    """Resolve persisted limits once for all shots in this scene."""
    saved = effective_constraints(session, scene.project_id, scene.id)
    return [to_schema(s, scene.scene_number, saved) for s in list_shots(scene.id, session)]


def list_shots(scene_id: int, session: Session) -> list[Shot]:
    statement = (
        select(Shot).where(Shot.scene_id == scene_id).order_by(Shot.position, Shot.id)
        .execution_options(populate_existing=True)
    )
    return list(session.exec(statement).all())


def _require_unlinked_shots(session: Session, shot_ids: list[int | None]) -> None:
    if shot_ids and session.exec(
        select(AssetLink.target_id)
        .where(AssetLink.target_kind.in_(("shot", "storyboard")), AssetLink.target_id.in_(shot_ids))
        .limit(1)
    ).first() is not None:
        raise ConflictError("Unlink assets from the affected shots before removing them.")


# --- Constraints ---

class IncompleteConstraintsError(ValueError):
    def __init__(self, missing: list[str]):
        super().__init__("Complete the required project constraints before confirming.")
        self.missing_fields = missing


def _missing_fields(row: ProductionConstraintsModel | None) -> list[str]:
    keys = ("available_lenses", "camera_movement_allowed", "high_angle_possible", "low_angle_possible")
    missing = [key for key in keys if row is None or getattr(row, key) is None]
    if row and row.available_lenses and any(not lens.strip() for lens in row.available_lenses):
        missing.append("available_lenses")
    return missing


def _ready(row: ProductionConstraintsModel | None) -> bool:
    return row is not None and row.confirmed_at is not None and not _missing_fields(row)


def _require_ready(project_id: int, row: ProductionConstraintsModel | None) -> None:
    if not _ready(row):
        raise ConflictError(
            f"Project {project_id}: review and confirm production constraints before generating shots."
        )


def require_screenplay_ready(session: Session, screenplay_id: int) -> None:
    project_id = session.exec(select(Screenplay.project_id).where(Screenplay.id == screenplay_id)).first()
    if project_id is None:
        raise NotFoundError(f"Screenplay {screenplay_id} not found")
    _require_ready(project_id, get_constraints(session, project_id))


def _constraint_rows(
    session: Session, project_id: int, scene_id: int | None
) -> dict[int | None, ProductionConstraintsModel]:
    """Check ownership before reading either layer, including inherited defaults."""
    parent = select(Project.id).where(Project.id == project_id)
    row = ProductionConstraintsModel
    scope = (row.project_id == project_id) & row.scene_id.is_(None)
    if scene_id is None:
        if session.exec(parent).first() is None:
            raise NotFoundError(f"Project {project_id} not found")
    else:
        owned = (
            parent.join(Screenplay, Screenplay.project_id == Project.id)
            .join(Scene, Scene.screenplay_id == Screenplay.id)
            .where(Scene.id == scene_id, Scene.project_id == project_id)
        )
        if session.exec(owned).first() is None:
            raise NotFoundError("Scene not found in project")
        scope = or_(scope, row.scene_id == scene_id)

    result = {}
    for item in session.exec(select(row).where(scope).execution_options(populate_existing=True)):
        if item.project_id != project_id or item.scene_id in result:
            raise ConflictError(
                f"Ambiguous production constraints for project {project_id}, scene {item.scene_id}"
            )
        result[item.scene_id] = item
    return result


def get_constraints(
    session: Session, project_id: int, scene_id: int | None = None
) -> ProductionConstraintsModel | None:
    return _constraint_rows(session, project_id, scene_id).get(scene_id)


def set_constraints(
    session: Session,
    project_id: int,
    scene_id: int | None,
    data: ProductionConstraints,
    *,
    confirm: bool = False,
) -> ProductionConstraintsModel:
    """Create/replace constraints; only fields explicitly provided are stored.

    Unset fields stay NULL so they inherit from the level below during merge.
    """
    try:
        # With SQLite foreign keys off, deletion must not interleave with this ownership check.
        session.connection().exec_driver_sql("BEGIN IMMEDIATE")
        row = get_constraints(session, project_id, scene_id)
        if row is None:
            row = ProductionConstraintsModel(project_id=project_id, scene_id=scene_id)
        changed = False
        changes = data.model_dump(mode="json", exclude_unset=True, exclude={"confirm"})
        for key, value in changes.items():
            changed |= getattr(row, key) != value
            setattr(row, key, value)
        if confirm:
            if scene_id is not None:
                raise InvalidDataError("Only project constraints can be confirmed")
            missing = _missing_fields(row)
            if missing:
                raise IncompleteConstraintsError(missing)
            row.confirmed_at = datetime.now(UTC)
        elif changed:
            row.confirmed_at = None
        row.updated_at = datetime.now(UTC)
        session.add(row)
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        raise ConflictError("Conflicting production constraints. Reload before retrying.") from exc
    except Exception:
        session.rollback()
        raise
    session.refresh(row)
    return row


def _constraints_to_dict(row: ProductionConstraintsModel | None) -> dict:
    if row is None:
        return {}
    result: dict = {}
    for field in ProductionConstraints.model_fields:
        value = getattr(row, field)
        if value is None:
            continue  # not set at this level; inherit from the level below
        result[field] = list(value) if isinstance(value, list) else value
    return result


def effective_constraints(
    session: Session, project_id: int, scene_id: int | None = None, *, require_ready: bool = False
) -> dict:
    """Inherit only explicitly stored project settings. Scene fields override individually."""
    rows = _constraint_rows(session, project_id, scene_id)
    if require_ready:
        _require_ready(project_id, rows.get(None))
    constraints = _constraints_to_dict(rows.get(None))
    if scene_id is not None:
        constraints.update(_constraints_to_dict(rows.get(scene_id)))
    return constraints


def read_constraints(
    session: Session, project_id: int, scene_id: int | None = None
) -> ConstraintsRead:
    rows = _constraint_rows(session, project_id, scene_id)
    project = rows.get(None)
    overrides = _constraints_to_dict(rows.get(scene_id)) if scene_id is not None else {}
    summaries = []
    if scene_id is None:
        row = ProductionConstraintsModel
        statement = (
            select(row, Scene.scene_number, Scene.screenplay_id)
            .join(Scene, Scene.id == row.scene_id)
            .join(Screenplay, Screenplay.id == Scene.screenplay_id)
            .where(row.project_id == project_id, Scene.project_id == project_id,
                   Screenplay.project_id == project_id)
            .order_by(Scene.screenplay_id, Scene.scene_number, Scene.id)
        )
        for item, number, screenplay_id in session.exec(statement):
            values = _constraints_to_dict(item)
            if values:
                summaries.append({
                    "scene_id": item.scene_id,
                    "scene_number": number,
                    "screenplay_id": screenplay_id,
                    "overrides": values,
                })
    return ConstraintsRead(
        **(_constraints_to_dict(project) | overrides),
        confirmed=_ready(project),
        missing_fields=_missing_fields(project),
        overrides=overrides,
        scene_overrides=summaries,
    )


# --- Validation ---

_CAMERA_DESCRIPTION = re.compile(
    r"\b(high|low)[\s‐‑–-]+angle\s+(?:camera\s+)?(?:view|shot|framing|perspective)\b",
    re.IGNORECASE,
)
_NEGATED_DIRECTION = re.compile(
    r"\b(?:avoid|without|not|no|never|instead of|rather than)\s+(?:(?:a|the|any)\s+)?$",
    re.IGNORECASE,
)


def _described_angles(description: str) -> set[str]:
    """Catch explicit camera directions, not incidental references to light or geometry."""
    return {
        match[1].lower()
        for match in _CAMERA_DESCRIPTION.finditer(description)
        if not _NEGATED_DIRECTION.search(description[:match.start()])
    }


def _limit_violations(
    ai_shot: AIShotData | Shot, constraints: dict, *, include_values: bool = True
) -> list[str]:
    errors: list[str] = []

    available = constraints.get("available_lenses")
    if available and ai_shot.lens not in available:
        errors.append(
            f"lens {ai_shot.lens!r} not in available lenses {available}"
            if include_values else "unavailable lens"
        )

    movements = constraints.get("camera_movement_allowed")
    if movements and ai_shot.camera_movement not in movements:
        errors.append(
            f"camera movement {CameraMovement(ai_shot.camera_movement).value!r} not allowed {movements}"
            if include_values else "disallowed camera movement"
        )

    described = _described_angles(ai_shot.visual_description or "")
    for direction, angle in (("high", CameraAngle.HIGH_ANGLE), ("low", CameraAngle.LOW_ANGLE)):
        field = f"{direction}_angle_possible"
        if constraints.get(field) is False and (
            ai_shot.camera_angle == angle or direction in described
        ):
            errors.append(f"{direction} angle used but {field} is false")
    return errors


def validate_shot(
    ai_shot: AIShotData, scene: Scene, constraints: dict, *, include_values: bool = True
) -> tuple[list[str], list[str]]:
    """Return (hard errors, soft warnings). Hard errors exclude the shot (reported, never silent)."""
    errors = _limit_violations(ai_shot, constraints, include_values=include_values)
    warnings: list[str] = []
    if not 1 <= ai_shot.duration <= 120:
        errors.append(f"duration {ai_shot.duration}s out of range (1-120)")

    scene_characters = list(scene.characters or [])
    # Only warn when there is analyzer data to check against.
    if scene_characters:
        for name in ai_shot.characters:
            if name not in scene_characters:
                warnings.append(
                    f"shot references character {name!r} not present in the scene analysis"
                )
    return errors, warnings


# --- Serialization ---

def to_schema(shot: Shot, scene_number: int, saved: dict | None = None) -> ShotSchema:
    created_at = shot.created_at
    if created_at.tzinfo is None:
        created_at = created_at.replace(tzinfo=UTC)
    return ShotSchema(
        id=shot.id,
        scene_id=shot.scene_id,
        created_at=created_at,
        scene_number=scene_number,
        shot_number=shot.shot_number,
        position=shot.position,
        is_establishing=shot.is_establishing,
        shot_type=ShotType(shot.shot_type),
        camera_angle=CameraAngle(shot.camera_angle),
        lens=shot.lens,
        camera_movement=CameraMovement(shot.camera_movement),
        duration=shot.duration,
        characters=list(shot.characters or []),
        dialogue=shot.dialogue,
        action=shot.action,
        visual_description=shot.visual_description,
        continuity_notes=shot.continuity_notes,
        director_notes=shot.director_notes,
        lighting_notes=shot.lighting_notes,
        status=ShotStatus(shot.status),
        ref=shot_ref(scene_number, shot.shot_number),
        constraint_warnings=_limit_violations(shot, saved or {}),
    )


# --- Continuity ---

def build_continuity_links(shots: list[Shot], scene_number: int) -> None:
    """Append auto-generated continuity references between adjacent shots."""
    ordered = sorted(shots, key=lambda s: s.position)
    for index in range(1, len(ordered)):
        prev, current = ordered[index - 1], ordered[index]
        if current.status == "approved":
            continue
        shared = set(prev.characters or _EMPTY_CHARACTERS) & set(
            current.characters or _EMPTY_CHARACTERS
        )
        if shared:
            names = ", ".join(sorted(shared))
            note = (
                f"\n[auto] Continuity from {shot_ref(scene_number, prev.shot_number)}: "
                f"preserve eyeline and screen direction for {names}; keep props, "
                "wardrobe, and set dress consistent."
            )
        else:
            note = (
                f"\n[auto] Continuity from {shot_ref(scene_number, prev.shot_number)}: "
                "new subject; keep spatial geography and eyeline consistent "
                "with the previous coverage."
            )
        current.continuity_notes = (current.continuity_notes or "") + note


# --- Scene context ---

def _normalize_name(value: str) -> str:
    return " ".join(value.strip().casefold().split())


def build_scene_context(session: Session, scene: Scene) -> dict:
    """Derive the ``context`` object injected into the shot-generation prompt."""
    # Load only the fields used for continuity, once, in screenplay order.
    earlier = session.exec(
        select(Scene.location, Scene.characters).where(
            Scene.screenplay_id == scene.screenplay_id,
            or_(
                Scene.scene_number < scene.scene_number,
                (Scene.scene_number == scene.scene_number) & (Scene.id < scene.id),
            ),
        )
        .order_by(Scene.scene_number, Scene.id)
    ).all()
    first_scene = not earlier
    location_changed = bool(earlier) and (
        _normalize_name(scene.location) != _normalize_name(earlier[-1].location)
    )
    seen = {
        _normalize_name(name)
        for earlier_scene in earlier
        for name in (earlier_scene.characters or [])
    }
    new_characters: list[str] = []
    for name in scene.characters or []:
        key = _normalize_name(name)
        if key in seen:
            continue
        seen.add(key)
        new_characters.append(name)

    return {
        "first_scene": first_scene,
        "location_changed": location_changed,
        "new_characters": new_characters,
    }


# --- Generation ---

def _to_db(ai_shot: AIShotData, scene_id: int) -> Shot:
    return Shot(
        scene_id=scene_id,
        shot_number=0,  # assigned after validation
        is_establishing=ai_shot.is_establishing,
        shot_type=ai_shot.shot_type.value,
        camera_angle=ai_shot.camera_angle.value,
        lens=ai_shot.lens,
        camera_movement=ai_shot.camera_movement.value,
        duration=ai_shot.duration,
        characters=list(ai_shot.characters),
        dialogue=ai_shot.dialogue,
        action=ai_shot.action,
        visual_description=ai_shot.visual_description,
        continuity_notes=ai_shot.continuity_notes,
        director_notes=ai_shot.director_notes,
        status="draft",
        manually_edited=False,
    )


def replacement_preview(
    session: Session, *, scene_id: int | None = None, screenplay_id: int | None = None
) -> dict:
    state = replacement.capture(session, scene_id=scene_id, screenplay_id=screenplay_id)
    return {"snapshot_id": state.snapshot_id, "scenes": state.affected}


def check_batch_replacement(
    session: Session, screenplay_id: int, confirmed_snapshot_id: str | None
) -> dict[int, str]:
    state = replacement.capture(session, screenplay_id=screenplay_id)
    state.confirm(confirmed_snapshot_id)
    return state.by_scene


def _generation_inputs(
    session: Session, scene_id: int, constraints: ProductionConstraints | None, expected: str | None,
    location: locations.LocationInfo | None = None,
    *, preserve_drafts: bool = False,
) -> tuple[Scene, list[Shot], dict, dict, dict, str]:
    scene = session.get(Scene, scene_id, populate_existing=True)
    stale = f"Scene {scene_id} changed. Refresh the replacement preview before retrying."
    if scene is None:
        if expected is not None:
            raise ConflictError(stale)
        raise NotFoundError(f"Scene {scene_id} not found")

    shots = list_shots(scene_id, session)
    if expected is not None and not preserve_drafts:
        _require_unlinked_shots(session, [shot.id for shot in shots if shot.status != "approved"])
    location = location or locations.resolve(session, scene)
    snapshot = replacement.scene_digest(scene, shots, location.version)
    if expected is not None and snapshot != expected:
        raise ConflictError(stale)
    saved = effective_constraints(session, scene.project_id, scene.id, require_ready=True)
    effective = saved.copy()
    if constraints is not None:
        effective.update(constraints.model_dump(mode="json", exclude_unset=True, exclude_none=True))
    payload = scene_service.to_dict(scene)
    payload["context"] = build_scene_context(session, scene)
    payload["context"]["approved_film_bible_facts"] = bible_context.approved_facts(session, scene)
    if location.unresolved:
        raise ConflictError(f"Scene {scene_id}: confirm the main location and INT/EXT before generation.")
    approved_opening = False
    if location.requires_establishing and shots:
        first = shots[0]
        if first.is_establishing is None:
            raise ConflictError(f"Scene {scene_id}: review the legacy opening shot before replacement.")
        if first.status == "approved":
            issue = _opening_issue(first, effective)
            if issue:
                raise ConflictError(f"Scene {scene_id}: review the approved opening shot. {issue}")
            approved_opening = True
    payload["context"].update(
        main_location=location.main_location,
        setting=location.setting,
        requires_establishing=location.requires_establishing and not approved_opening,
        approved_establishing=approved_opening,
    )
    return scene, shots, saved, effective, payload, snapshot


async def generate_shots_for_scene(
    session: Session,
    scene_id: int,
    constraints: ProductionConstraints | None = None,
    provider: str | None = None,
    model: str | None = None,
    replace_existing: bool = False,
    *,
    confirmed_snapshot_id: str | None = None,
    expected_scene: str | None = None,
    location: locations.LocationInfo | None = None,
    refresh_draft: bool = False,
) -> ShotListResponse | AlternateShotPlan:
    """Validate in memory, then recheck and replace drafts in one short transaction."""
    if replace_existing and expected_scene is None:
        state = replacement.capture(session, scene_id=scene_id)
        state.confirm(confirmed_snapshot_id)
        expected_scene = state.by_scene[scene_id]

    scene, existing, saved, effective, payload, snapshot = _generation_inputs(
        session, scene_id, constraints, expected_scene, location
    )
    inputs = bible_context.generation_inputs(scene, payload["context"]["approved_film_bible_facts"])
    if refresh_draft:
        review = bible_context.generation_review(session, scene, inputs)
        if not any(row.status == "stale" for row in review):
            raise ConflictError("No generated plans have changed inputs for this scene.")
    if existing and not replace_existing and not refresh_draft:
        raise ConflictError(
            f"Scene {scene_id} already has {len(existing)} shot(s); "
            "pass replace_existing=true to regenerate"
        )
    replacing = refresh_draft or any(s.status != "approved" for s in existing)

    try:
        knowledge_chunks = await retrieve_knowledge(
            scene_id, session, effective, context=payload["context"]
        )
    except RetrievalError as exc:
        raise ValueError(f"Cinematic knowledge retrieval failed for scene {scene_id}: {exc}") from exc

    try:
        generated = await generate_shots(
            payload, effective, provider=provider, model=model, knowledge_chunks=knowledge_chunks
        )
    except ValueError as exc:
        # The parser can include raw model output. Only expose the candidate number.
        candidate = re.match(r"Shot ([0-9]+) ", str(exc))
        label = f"Shot {candidate[1]}" if candidate else "shot list"
        raise ValueError(f"Scene {scene_id}: invalid generated {label}") from exc

    if replacing and not generated:
        raise ValueError(f"Scene {scene_id}: empty replacement shot list")
    warnings: list[str] = []
    new_shots: list[Shot] = []
    rejected: list[str] = []
    for index, ai_shot in enumerate(generated, start=1):
        hard_errors, soft = validate_shot(ai_shot, scene, effective, include_values=not replacing)
        candidate = _to_db(ai_shot, scene_id)
        if replacing:
            hard_errors.extend(_structural_errors(candidate))
        if hard_errors:
            rejected.append(f"Shot {index} rejected: {'; '.join(hard_errors)}")
            warnings.append(rejected[-1])
            continue
        warnings.extend(f"Shot {index}: {message}" for message in soft)
        new_shots.append(candidate)
    if replacing and rejected:
        raise ValueError(f"Scene {scene_id}: replacement failed validation for {', '.join(rejected)}")
    context = payload["context"]
    if context["requires_establishing"]:
        issue = _opening_issue(new_shots[0] if new_shots else None, effective)
        if issue:
            raise ValueError(f"Scene {scene_id}: {issue}")
    if context["approved_establishing"] and any(s.is_establishing for s in new_shots):
        raise ValueError(f"Scene {scene_id}: do not duplicate the approved establishing shot.")

    # End the read transaction and expire cached rows before reserving SQLite's writer.
    session.rollback()
    try:
        session.connection().exec_driver_sql("BEGIN IMMEDIATE")
        current, shots, latest_saved, latest_constraints, latest_payload, _ = _generation_inputs(
            session, scene_id, constraints, snapshot, preserve_drafts=refresh_draft,
        )
        if latest_saved != saved or latest_constraints != effective or latest_payload != payload:
            raise ConflictError(f"Scene {scene_id} inputs changed. Refresh and retry.")

        approved = [s for s in shots if s.status == "approved"]
        if refresh_draft:
            # Keep the same draft slots the main plan would use, without touching its rows.
            approved_slots = {shot.position for shot in approved}
            position = 0
            for index, draft in enumerate(new_shots, 1):
                position += 1
                if not (context["requires_establishing"] and index == 1):
                    position = max(position, max(approved_slots, default=0) + 1)
                draft.id = -index
                draft.shot_number = index
                draft.position = position
            plan = AlternateShotPlan(
                scene_id=scene_id, name="Refreshed drafts", generation_inputs=inputs,
                drafts=[to_schema(draft, current.scene_number).model_dump(mode="json") for draft in new_shots],
            )
            session.add(plan)
            session.commit()
            return plan

        for shot in shots:
            if shot.status != "approved":
                session.delete(shot)
        session.flush()
        first_number = max((s.shot_number for s in approved), default=0)
        for number, shot in enumerate(new_shots, start=first_number + 1):
            shot.shot_number = number
            shot.generation_inputs = inputs
            session.add(shot)

        if context["requires_establishing"]:
            ordered = [new_shots[0], *approved, *new_shots[1:]]
        else:
            ordered = approved + new_shots
        for position, shot in enumerate(ordered, 1):
            shot.position = position
        build_continuity_links(ordered, current.scene_number)
        session.flush()
        result = ShotListResponse(
            shots=[to_schema(shot, current.scene_number, saved) for shot in ordered],
            scene_id=current.id,
            scene_number=current.scene_number,
            scene_heading=current.heading,
            warnings=warnings,
        )
        session.commit()
        return result
    except SQLAlchemyError as exc:
        session.rollback()
        raise RuntimeError(f"Scene {scene_id}: unable to save the shot plan") from exc
    except Exception:
        session.rollback()
        raise


async def generate_shots_for_screenplay(
    session: Session,
    screenplay_id: int,
    constraints: ProductionConstraints | None = None,
    provider: str | None = None,
    model: str | None = None,
    replace_existing: bool = False,
    on_progress: Callable[[dict], Awaitable[None]] | None = None,
    *,
    confirmed_snapshot_id: str | None = None,
    checked_scenes: dict[int, str] | None = None,
) -> list[ShotListResponse]:
    """Preflight all scenes once. Earlier successful scene commits survive a later failure."""
    require_screenplay_ready(session, screenplay_id)
    location_map = locations.for_screenplay(session, screenplay_id)
    if replace_existing and checked_scenes is None:
        checked_scenes = check_batch_replacement(session, screenplay_id, confirmed_snapshot_id)
    pending: list[tuple[int, str | None]]
    if checked_scenes is None:
        pending = [(scene_id, None) for scene_id in location_map]
    else:
        pending = list(checked_scenes.items())
    total = len(pending)
    results: list[ShotListResponse] = []
    for index, (scene_id, expected) in enumerate(pending, start=1):
        if on_progress is not None:
            await on_progress(
                {
                    "step": "retrieving_knowledge",
                    "percent": int((index - 1) / total * 100),
                    "detail": f"Retrieving cinematic knowledge for scene {index}/{total}",
                }
            )
        try:
            result = await generate_shots_for_scene(
                session,
                scene_id,
                constraints=constraints,
                provider=provider,
                model=model,
                replace_existing=replace_existing,
                expected_scene=expected,
                location=location_map.get(scene_id),
            )
        except (ValueError, RuntimeError):
            raise  # Scene-specific validation, conflict, retrieval or persistence error.
        except Exception as exc:
            if on_progress is None:
                raise  # Preserve HTTP mappings, including provider timeouts.
            raise RuntimeError(f"Scene {scene_id}: shot generation failed") from exc
        results.append(result)
        if on_progress is not None:
            await on_progress(
                {
                    "step": "generating_shots",
                    "percent": int(index / total * 100),
                    "detail": f"Generating shots for scene {index}/{total}",
                }
            )
    return results


# --- Editing, deletion, reordering, approval ---

_AUTO_CONTINUITY_MARKER = "[auto] Continuity from "


def _structural_errors(shot: Shot) -> list[str]:
    """Data-integrity problems that make a shot invalid regardless of constraints."""
    errors: list[str] = []
    if not (shot.lens or "").strip():
        errors.append("lens must not be empty")
    if not 1 <= shot.duration <= 120:
        errors.append(f"duration {shot.duration}s out of range (1-120)")
    if not (shot.action or "").strip():
        errors.append("action must not be empty")
    if not (shot.visual_description or "").strip():
        errors.append("visual_description must not be empty")
    return errors


def _constraint_errors(shot: Shot, scene: Scene, session: Session) -> list[str]:
    """Validate edits and approvals against saved, never temporary, limits."""
    return _limit_violations(shot, effective_constraints(session, scene.project_id, scene.id))


def _strip_auto_continuity(shot: Shot) -> None:
    """Remove previously generated ``[auto]`` notes before rebuilding them."""
    notes = shot.continuity_notes or ""
    lines = [line for line in notes.splitlines() if not line.startswith(_AUTO_CONTINUITY_MARKER)]
    shot.continuity_notes = "\n".join(lines).strip() or None


def _scene_for_shot(shot: Shot, session: Session) -> Scene:
    scene = session.get(Scene, shot.scene_id)
    if scene is None:
        raise NotFoundError(f"Scene {shot.scene_id} for shot {shot.id} not found")
    return scene


def _rebuild_scene_continuity(shots: list[Shot], scene: Scene, session: Session) -> None:
    """Strip stale auto notes, rebuild them in shot order, and renumber refs implicitly."""
    drafts = [shot for shot in shots if shot.status != "approved"]
    for shot in drafts:
        _strip_auto_continuity(shot)
    build_continuity_links(shots, scene.scene_number)
    for shot in drafts:
        shot.updated_at = datetime.now(UTC)
        session.add(shot)


def _renumber_drafts(shots: list[Shot], session: Session) -> None:
    """Renumber drafts contiguously after the highest approved shot number."""
    approved = [shot for shot in shots if shot.status == "approved"]
    for position, shot in enumerate(shots, 1):
        shot.position = position
    drafts = [shot for shot in shots if shot.status != "approved"]
    next_number = max((shot.shot_number for shot in approved), default=0) + 1
    for offset, shot in enumerate(drafts):
        shot.shot_number = next_number + offset
        shot.updated_at = datetime.now(UTC)
        session.add(shot)


def update_shot(
    shot_id: int,
    data: ShotUpdate,
    session: Session,
) -> ShotSchema:
    """Save actual edits as drafts. Only the approval endpoint can grant approval."""
    shot = get_shot(shot_id, session)
    if shot is None:
        raise NotFoundError(f"Shot {shot_id} not found")

    changes = data.model_dump(exclude_unset=True)
    changes.pop("status", None)  # approval is a separate, validated operation
    scene = _scene_for_shot(shot, session)
    saved = effective_constraints(session, scene.project_id, scene.id)
    try:
        if _apply_shot_changes(shot, changes, saved):
            session.commit()
            session.refresh(shot)
            return to_schema(shot, scene.scene_number)
    except (InvalidDataError, ConflictError):
        session.rollback()
        raise
    return to_schema(shot, scene.scene_number, saved)


def _apply_shot_changes(shot: Shot, changes: dict, saved: dict, *, validate_unchanged: bool = False) -> bool:
    changes = {key: value for key, value in changes.items() if getattr(shot, key) != value}
    nullable = {"dialogue", "director_notes", "continuity_notes", "lighting_notes"}
    for key, value in changes.items():
        if value is None and key not in nullable:
            raise InvalidDataError(f"{key} cannot be null")
    if not changes and not validate_unchanged:
        return False

    for key, value in changes.items():
        setattr(shot, key, value)

    if changes.keys() not in ({"lighting_notes"}, {"director_notes"}):
        if structural := _structural_errors(shot):
            raise InvalidDataError(f"Shot {shot.id} is invalid: {'; '.join(structural)}")
        if conflict := _limit_violations(shot, saved):
            raise ConflictError(
                f"Shot {shot.id} violates production constraints: {'; '.join(conflict)}"
            )

    if not changes:
        return False
    shot.manually_edited = True
    shot.status = "draft"
    shot.updated_at = datetime.now(UTC)
    return True


def edit_drafts(scene_id: int, payload: ShotDraftEditRequest, session: Session) -> list[ShotSchema]:
    try:
        session.connection().exec_driver_sql("BEGIN IMMEDIATE")
        scene = session.get(Scene, scene_id)
        if scene is None:
            raise NotFoundError(f"Scene {scene_id} not found")
        shots = list_shots(scene_id, session)
        selected = set(payload.shot_ids)
        targets = [shot for shot in shots if shot.id in selected]
        if len(payload.shot_ids) != len(targets):
            raise InvalidDataError("Select distinct shots from the current scene.")
        if any(shot.status == "approved" for shot in targets):
            raise ConflictError("Approved shots cannot be edited in the shot table.")
        changes = payload.shot_changes()
        saved = effective_constraints(session, scene.project_id, scene.id)
        for shot in targets:
            _apply_shot_changes(shot, changes, saved, validate_unchanged=payload.preset is not None)
        result = [to_schema(shot, scene.scene_number, saved) for shot in shots]
        session.commit()
        return result
    except Exception:
        session.rollback()
        raise


def _append_manual_draft(draft: Shot, scene: Scene, session: Session) -> ShotSchema:
    shots = list_shots(draft.scene_id, session)
    draft.shot_number = max((shot.shot_number for shot in shots), default=0) + 1
    draft.position = max((shot.position for shot in shots), default=0) + 1
    draft.manually_edited = True
    if errors := _structural_errors(draft):
        raise InvalidDataError("; ".join(errors))
    if conflicts := _constraint_errors(draft, scene, session):
        raise ConflictError("; ".join(conflicts))
    session.add(draft)
    session.flush()
    result = to_schema(draft, scene.scene_number)
    session.commit()
    return result


def create_manual_shot(scene_id: int, data: AIShotData, session: Session) -> ShotSchema:
    try:
        session.connection().exec_driver_sql("BEGIN IMMEDIATE")
        scene = session.get(Scene, scene_id)
        if scene is None:
            raise NotFoundError(f"Scene {scene_id} not found")
        return _append_manual_draft(_to_db(data, scene_id), scene, session)
    except Exception:
        session.rollback()
        raise


def _copy_draft(source: Shot) -> Shot:
    draft = Shot(
        **source.model_dump(exclude={
            "id", "shot_number", "position", "status", "created_at", "updated_at",
            "manually_edited", "is_establishing",
        }),
        shot_number=0,
        is_establishing=False,
        manually_edited=True,
    )
    _strip_auto_continuity(draft)
    return draft


def undo_draft_change(
    scene_id: int, before: list[ShotSchema], expected: list[ShotSchema], session: Session
) -> list[ShotSchema]:
    try:
        session.connection().exec_driver_sql("BEGIN IMMEDIATE")
        scene = session.get(Scene, scene_id)
        if scene is None:
            raise NotFoundError(f"Scene {scene_id} not found")
        shots = list_shots(scene_id, session)
        current = [to_schema(shot, scene.scene_number) for shot in shots]
        if len(current) != len(expected) or any(
            actual.model_dump(exclude={"constraint_warnings"})
            != seen.model_dump(exclude={"constraint_warnings"})
            for actual, seen in zip(current, expected)
        ):
            raise ConflictError("The shot list changed. Refresh before making another edit.")

        previous = {shot.id: shot for shot in before}
        if len(previous) != len(before) or any(shot.scene_id != scene_id for shot in before):
            raise InvalidDataError("Invalid scene undo state.")
        approved = {shot.id for shot in shots if shot.status == "approved"}
        if approved != {shot.id for shot in before if shot.status == "approved"}:
            raise ConflictError("Undo cannot change shot approvals.")
        if [shot.id for shot in shots if shot.id in approved] != [
            shot.id for shot in sorted(before, key=lambda shot: (shot.position, shot.id))
            if shot.id in approved
        ]:
            raise ConflictError("Undo cannot change the relative order of approved shots.")

        existing = {shot.id: shot for shot in shots}
        _require_unlinked_shots(session, [shot.id for shot in shots if shot.id not in previous])
        for record in before:
            shot = existing.get(record.id)
            if record.id in approved:
                shot.position = record.position
                continue
            fields = record.model_dump(mode="json", exclude={
                "id", "scene_id", "scene_number", "created_at", "ref", "status",
                "constraint_warnings",
            })
            if shot is None:
                if session.get(Shot, record.id) is not None:
                    raise ConflictError("The deleted shot ID is already in use.")
                shot = Shot(id=record.id, scene_id=scene_id, **fields)
                if record.created_at is not None:
                    shot.created_at = record.created_at
                session.add(shot)
            elif to_schema(shot, scene.scene_number).created_at != record.created_at:
                raise ConflictError("The original shot was replaced.")
            else:
                if all(getattr(shot, field) == value for field, value in fields.items()):
                    continue
                for field, value in fields.items():
                    setattr(shot, field, value)
            if errors := _structural_errors(shot):
                raise InvalidDataError("; ".join(errors))
            shot.manually_edited = True
            shot.updated_at = datetime.now(UTC)
        for shot in shots:
            if shot.id not in previous:
                session.delete(shot)
        session.flush()
        result = list_shot_schemas(scene, session)
        session.commit()
        return result
    except Exception:
        session.rollback()
        raise


def split_draft(shot_id: int, session: Session) -> list[ShotSchema]:
    try:
        session.connection().exec_driver_sql("BEGIN IMMEDIATE")
        source = get_shot(shot_id, session)
        if source is None:
            raise NotFoundError(f"Shot {shot_id} not found")
        if source.status == "approved":
            raise ConflictError("Approved shots cannot be split.")
        if source.duration < 2:
            raise InvalidDataError("A shot must be at least two seconds long to split.")
        scene = _scene_for_shot(source, session)
        shots = list_shots(scene.id, session)
        draft = _copy_draft(source)
        draft.duration = source.duration - source.duration // 2
        if errors := _structural_errors(draft):
            raise InvalidDataError("; ".join(errors))
        if conflicts := _constraint_errors(draft, scene, session):
            raise ConflictError("; ".join(conflicts))
        source.duration //= 2
        source.manually_edited = True
        source.updated_at = datetime.now(UTC)
        draft.shot_number = max(shot.shot_number for shot in shots) + 1
        index = shots.index(source) + 1
        shots.insert(index, draft)
        for position, shot in enumerate(shots[index:], start=source.position + 1):
            shot.position = position
        session.add(draft)
        session.flush()
        saved = effective_constraints(session, scene.project_id, scene.id)
        result = [to_schema(shot, scene.scene_number, saved) for shot in shots]
        session.commit()
        return result
    except Exception:
        session.rollback()
        raise


def duplicate_shot(shot_id: int, session: Session) -> ShotSchema:
    try:
        session.connection().exec_driver_sql("BEGIN IMMEDIATE")
        source = get_shot(shot_id, session)
        if source is None:
            raise NotFoundError(f"Shot {shot_id} not found")
        scene = _scene_for_shot(source, session)
        return _append_manual_draft(_copy_draft(source), scene, session)
    except Exception:
        session.rollback()
        raise


def delete_shot(shot_id: int, session: Session) -> None:
    """Delete a draft shot; approved shots are protected. Renumbers remaining drafts."""
    try:
        session.connection().exec_driver_sql("BEGIN IMMEDIATE")
        shot = get_shot(shot_id, session)
        if shot is None:
            raise NotFoundError(f"Shot {shot_id} not found")
        if shot.status == "approved":
            raise ConflictError(f"Shot {shot_id} is approved and cannot be deleted")
        _require_unlinked_shots(session, [shot_id])

        scene = _scene_for_shot(shot, session)
        session.delete(shot)
        session.flush()
        remaining = list_shots(shot.scene_id, session)
        _renumber_drafts(remaining, session)
        _rebuild_scene_continuity(remaining, scene, session)
        session.commit()
    except Exception:
        session.rollback()
        raise


def reorder_shots(shot_id: int, shot_ids: list[int], session: Session) -> list[ShotSchema]:
    """Reorder the draft shots of the scene that ``shot_id`` belongs to."""
    try:
        session.connection().exec_driver_sql("BEGIN IMMEDIATE")
        result = _reorder_drafts(shot_id, shot_ids, session)
        session.commit()
        return result
    except Exception:
        session.rollback()
        raise


def _reorder_drafts(shot_id: int, shot_ids: list[int], session: Session) -> list[ShotSchema]:
    anchor = get_shot(shot_id, session)
    if anchor is None:
        raise NotFoundError(f"Shot {shot_id} not found")
    scene = _scene_for_shot(anchor, session)

    if len(shot_ids) != len(set(shot_ids)):
        raise InvalidDataError("shot_ids must not contain duplicates")

    all_shots = list_shots(anchor.scene_id, session)
    by_id = {shot.id: shot for shot in all_shots}

    ordered: list[Shot] = []
    for candidate_id in shot_ids:
        candidate = by_id.get(candidate_id)
        if candidate is None:
            if get_shot(candidate_id, session) is None:
                raise NotFoundError(f"Shot {candidate_id} not found")
            raise InvalidDataError(
                f"Shot {candidate_id} does not belong to scene {anchor.scene_id}"
            )
        if candidate.status == "approved":
            raise InvalidDataError("approved shots cannot be reordered")
        ordered.append(candidate)

    draft_ids = [shot.id for shot in all_shots if shot.status != "approved"]
    if set(shot_ids) != set(draft_ids):
        raise InvalidDataError(
            f"shot_ids must contain every draft shot of scene {anchor.scene_id} exactly once"
        )

    saved = effective_constraints(session, scene.project_id, scene.id)
    if shot_ids == draft_ids:
        return [to_schema(shot, scene.scene_number, saved) for shot in all_shots]
    approved = [shot for shot in all_shots if shot.status == "approved"]
    next_number = max((shot.shot_number for shot in approved), default=0) + 1
    slots = [shot.position for shot in all_shots if shot.status != "approved"]
    for offset, shot in enumerate(ordered):
        if shot.id != draft_ids[offset]:
            shot.manually_edited = True
        shot.position = slots[offset]
        shot.shot_number = next_number + offset

    _rebuild_scene_continuity(all_shots, scene, session)
    session.flush()

    result = list_shots(anchor.scene_id, session)
    return [to_schema(shot, scene.scene_number, saved) for shot in result]


def _opening_issue(shot: Shot | None, limits: dict, *, classify: bool = False) -> str | None:
    if shot is None:
        return "Add an establishing shot first."
    if not classify and not shot.is_establishing:
        return "Mark the first shot as establishing or insert an establishing shot."
    if shot.shot_type not in (ShotType.WIDE, ShotType.EXTREME_WIDE):
        return "Use Wide or Extreme Wide framing for the establishing shot."
    if not (shot.visual_description or "").strip():
        return "Describe the environment in the establishing shot."
    errors = _structural_errors(shot) + _limit_violations(shot, limits)
    if errors:
        return f"Correct the establishing shot: {'; '.join(errors)}"
    return None


def _opening_status(scene: Scene, shots: list[Shot], info: locations.LocationInfo, limits: dict) -> dict:
    first = shots[0] if shots else None
    reason = None
    if info.unresolved:
        reason = "Confirm the main location and INT/EXT before approval."
    elif info.requires_establishing and first:
        reason = _opening_issue(first, limits)
        if not reason and first.status != "approved":
            reason = "Approve the establishing shot before later shots."
    return {
        "version": replacement.digest([replacement.scene_digest(scene, shots, info.version), limits]),
        "first_shot_id": first.id if first else None,
        "reason": reason,
        "approved": bool(first and first.status == "approved" and first.is_establishing and not reason),
    }


def _opening_inputs(session: Session, scene_id: int):
    scene = session.get(Scene, scene_id, populate_existing=True)
    if scene is None:
        raise NotFoundError(f"Scene {scene_id} not found")
    shots = list_shots(scene_id, session)
    info = locations.resolve(session, scene)
    limits = effective_constraints(session, scene.project_id, scene.id)
    return scene, shots, info, limits


def opening_state(session: Session, scene_id: int) -> dict:
    """Report the current opener and bind review to its plan, location and saved limits."""
    return _opening_status(*_opening_inputs(session, scene_id))


def review_opening(
    session: Session,
    scene_id: int,
    *,
    version: str,
    first_shot_id: int | None,
    new_shot: AIShotData | None,
) -> dict:
    """Classify an existing first shot or prepend a manual draft without changing approvals."""
    try:
        session.connection().exec_driver_sql("BEGIN IMMEDIATE")
        scene, shots, info, limits = _opening_inputs(session, scene_id)
        state = _opening_status(scene, shots, info, limits)
        if version != state["version"] or first_shot_id != state["first_shot_id"]:
            raise ConflictError("Opening review is stale. Refresh this scene.")
        if info.unresolved or not info.requires_establishing:
            raise ConflictError("Resolve a required establishing location before opening review.")
        if new_shot is None:
            first = shots[0] if shots else None
            issue = _opening_issue(first, limits, classify=True)
            if issue:
                raise ConflictError(issue)
            if first.is_establishing is not True:
                first.is_establishing = True
                if first.status != "approved":
                    first.manually_edited = True
                first.updated_at = datetime.now(UTC)
        else:
            if shots and not _opening_issue(shots[0], limits):
                raise ConflictError("The scene already has a valid establishing shot.")
            opening = _to_db(new_shot, scene_id)
            issue = _opening_issue(opening, limits)
            if issue:
                raise ConflictError(issue)
            opening.shot_number = max((shot.shot_number for shot in shots), default=0) + 1
            opening.position = 1
            opening.manually_edited = True
            session.add(opening)
            for position, shot in enumerate(shots, 2):
                shot.position = position
            _rebuild_scene_continuity([opening, *shots], scene, session)
        session.flush()
        # Read SQLite's persisted timestamp representation before computing the next version.
        updated = _opening_status(scene, list_shots(scene_id, session), info, limits)
        session.commit()
        return updated
    except Exception:
        session.rollback()
        raise


def approve_shot(shot_id: int, session: Session) -> ShotSchema:
    try:
        session.connection().exec_driver_sql("BEGIN IMMEDIATE")
        return _approve_current(shot_id, session)
    except Exception:
        session.rollback()
        raise


def _approve_current(shot_id: int, session: Session) -> ShotSchema:
    """Validate a draft shot against structural rules and constraints, then approve it."""
    shot = session.get(Shot, shot_id, populate_existing=True)
    if shot is None:
        raise NotFoundError(f"Shot {shot_id} not found")
    if shot.status == "approved":
        raise ConflictError(f"Shot {shot_id} is already approved")

    scene, shots, info, limits = _opening_inputs(session, shot.scene_id)
    if info.unresolved:
        raise ConflictError("Confirm the main location and INT/EXT before approval.")
    if info.requires_establishing:
        first = shots[0]
        issue = _opening_issue(first, limits)
        if issue:
            raise ConflictError(issue)
        if first.id != shot_id and first.status != "approved":
            raise ConflictError("Approve the establishing shot before later shots.")
    errors = _structural_errors(shot)
    if not errors:
        errors = _limit_violations(shot, limits)
    if errors:
        raise ConflictError(
            f"Shot {shot_id} cannot be approved: {'; '.join(errors)}"
        )

    shot.status = "approved"
    shot.updated_at = datetime.now(UTC)
    session.add(shot)
    session.commit()
    session.refresh(shot)
    return to_schema(shot, scene.scene_number)
