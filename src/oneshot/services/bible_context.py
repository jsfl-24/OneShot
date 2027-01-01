"""Assemble a read-only snapshot of the approved facts for one or two scenes."""

from sqlmodel import Session, select

from oneshot.db_models import AlternateShotPlan, FilmBibleEntry, Scene, SceneElement, Shot
from oneshot.schemas import (
    BreakdownAffectedShot,
    BreakdownChangeReview,
    BreakdownContext,
    BreakdownContextLocation,
    BreakdownExclusion,
    BreakdownExclusionReason,
    BreakdownFact,
    BreakdownSceneContext,
    GenerationReview,
    shot_ref,
)
from oneshot.services.bible_service import _get_project, _get_scene, _link_read, _scene_links
from oneshot.services.errors import InvalidDataError, NotFoundError
from oneshot.services.locations import _key as _location_key
from oneshot.services.locations import location_identity

_GUIDANCE = ("visual_style", "cinematography")
_FACT_LIMIT = 40
_EXCLUSION_LIMIT = 40
_FACT_BYTES = 12_000


def _fact(entry: FilmBibleEntry, link: SceneElement | None) -> BreakdownFact:
    return BreakdownFact(
        entry_id=entry.id, entry_version=entry.version, category=entry.category,
        name=entry.name, description=entry.description,
        link_id=link.id if link else None, link_version=link.version if link else None,
        quantity=link.quantity if link else None, notes=link.notes if link else None,
        evidence=link.evidence if link else None,
    )


def _scene_exclusion(
    entry: FilmBibleEntry, link: SceneElement, scene: Scene, location_key: str,
) -> BreakdownExclusionReason | None:
    if _link_read(link, scene, entry)["needs_review"]:
        return "needs_review"
    if entry.status != "approved":
        return "entry_draft"
    if link.status != "approved":
        return "link_draft"
    if entry.category == "location" and location_key and not any(
        _location_key(name) == location_key for name in [entry.name, *entry.aliases]
    ):
        return "location_conflict"
    return None


def _scene_context(
    session: Session, scene: Scene, guidance: list[FilmBibleEntry],
) -> BreakdownSceneContext:
    setting, name = location_identity(scene)
    location_key = _location_key(name)
    resolved = setting in ("INT", "EXT") and bool(location_key)
    included: list[BreakdownFact] = []
    excluded: list[BreakdownExclusion] = []
    confirmed_guidance = set()
    linked_ids = set()
    remaining_bytes = _FACT_BYTES
    truncated = False

    def record(
        entry: FilmBibleEntry, link: SceneElement | None, reason: BreakdownExclusionReason | None,
    ) -> None:
        nonlocal remaining_bytes, truncated
        if reason is None:
            fact = _fact(entry, link)
            size = len(fact.model_dump_json().encode()) + 1
            if len(included) < _FACT_LIMIT and size <= remaining_bytes:
                included.append(fact)
                remaining_bytes -= size
                return
            reason = "context_limit"
            truncated = True
        if len(excluded) == _EXCLUSION_LIMIT:
            truncated = True
            return
        excluded.append(BreakdownExclusion(
            entry_id=entry.id, link_id=link.id if link else None,
            category=entry.category, name=entry.name, reason=reason,
        ))

    for link, entry in _scene_links(session, scene):
        linked_ids.add(entry.id)
        reason = _scene_exclusion(entry, link, scene, location_key if resolved else "")
        if reason is None and entry.category in _GUIDANCE:
            confirmed_guidance.add(entry.category)
        record(entry, link, reason)

    for entry in guidance:
        # An approved default can still apply when its use in this scene awaits review.
        if entry.category in confirmed_guidance:
            if entry.id not in linked_ids:
                record(entry, None, "scene_override")
        elif entry.status == "approved":
            record(entry, None, None)
        elif entry.id not in linked_ids:
            record(entry, None, "entry_draft")

    return BreakdownSceneContext(
        scene_id=scene.id, screenplay_id=scene.screenplay_id, scene_number=scene.scene_number,
        heading=scene.heading,
        location=BreakdownContextLocation(
            name=name if resolved else None, setting=setting if resolved else None,
            time_of_day=scene.time_of_day,
        ),
        facts=included, excluded=excluded, truncated=truncated,
    )


def _comparison_scene(
    session: Session, project_id: int, scene_id: int, compare_scene_id: int | None,
) -> Scene | None:
    if compare_scene_id is None:
        return None
    if compare_scene_id == scene_id:
        raise InvalidDataError("Choose a different scene to compare.")
    return _get_scene(session, project_id, compare_scene_id)


def _guidance(session: Session, project_id: int) -> list[FilmBibleEntry]:
    return list(session.exec(
        select(FilmBibleEntry)
        .where(FilmBibleEntry.project_id == project_id, FilmBibleEntry.category.in_(_GUIDANCE))
        .order_by(FilmBibleEntry.category, FilmBibleEntry.id)
    ).all())


def approved_facts(session: Session, scene: Scene) -> list[dict]:
    return [
        fact.model_dump(mode="json")
        for fact in _scene_context(session, scene, _guidance(session, scene.project_id)).facts
    ]


def generation_inputs(scene: Scene, facts: list[dict]) -> dict:
    return {
        "screenplay_id": scene.screenplay_id,
        "heading": scene.heading,
        "source": scene.raw_text,
        "facts": facts,
    }


def generation_review(
    session: Session, scene: Scene, current: dict,
) -> list[GenerationReview]:
    def review(plan_id: int | None, name: str, snapshots: list[dict | None]) -> GenerationReview:
        known = [snapshot for snapshot in snapshots if snapshot is not None]
        reasons = []
        if any(snapshot["screenplay_id"] != current["screenplay_id"] for snapshot in known):
            reasons.append("Screenplay revision changed.")
        if any(
            (snapshot["heading"], snapshot["source"]) != (current["heading"], current["source"])
            for snapshot in known
        ):
            reasons.append("Scene text changed.")
        facts = {fact["entry_id"]: fact for fact in current["facts"]}
        changed_names = set()
        for snapshot in known:
            previous = {fact["entry_id"]: fact for fact in snapshot["facts"]}
            for key in previous.keys() | facts.keys():
                if previous.get(key) != facts.get(key):
                    changed_names.add((facts.get(key) or previous[key])["name"])
        reasons.extend(f"Approved Film Bible fact changed: {name}" for name in sorted(changed_names))
        status = "stale" if reasons else "unknown" if len(known) != len(snapshots) else "current"
        return GenerationReview(scene_id=scene.id, plan_id=plan_id, plan_name=name, status=status, reasons=reasons)

    snapshots = list(session.exec(select(Shot.generation_inputs).where(Shot.scene_id == scene.id)).all())
    result = [review(None, "Main plan", snapshots)] if snapshots else []
    plans = session.exec(
        select(AlternateShotPlan).where(AlternateShotPlan.scene_id == scene.id).order_by(AlternateShotPlan.id)
    ).all()
    result.extend(review(plan.id, plan.name, [plan.generation_inputs]) for plan in plans)
    return result


def preview_context(
    session: Session, project_id: int, scene_id: int, compare_scene_id: int | None = None,
) -> BreakdownContext:
    with session.begin():
        session.connection().exec_driver_sql("BEGIN")
        _get_project(session, project_id)
        scene = _get_scene(session, project_id, scene_id)
        comparison = _comparison_scene(session, project_id, scene_id, compare_scene_id)
        if comparison is not None and comparison.screenplay_id != scene.screenplay_id:
            raise NotFoundError("Comparison scene not found in the selected screenplay.")
        guidance = _guidance(session, project_id)
        return BreakdownContext(
            scene=_scene_context(session, scene, guidance),
            comparison=_scene_context(session, comparison, guidance) if comparison else None,
        )


def _facts_differ(left: BreakdownSceneContext, right: BreakdownSceneContext) -> bool:
    first = {fact.entry_id: (fact.quantity, fact.notes) for fact in left.facts}
    second = {fact.entry_id: (fact.quantity, fact.notes) for fact in right.facts}
    return any(first[entry_id] != second[entry_id] for entry_id in first.keys() & second.keys())


def preview_change_review(
    session: Session, project_id: int, scene_id: int, compare_scene_id: int | None = None,
) -> BreakdownChangeReview:
    with session.begin():
        session.connection().exec_driver_sql("BEGIN")
        _get_project(session, project_id)
        scene = _get_scene(session, project_id, scene_id)
        comparison = _comparison_scene(session, project_id, scene_id, compare_scene_id)
        cross_revision = comparison is not None and comparison.screenplay_id != scene.screenplay_id
        script_changed = comparison is not None and (
            scene.heading != comparison.heading or scene.raw_text != comparison.raw_text
        )
        guidance = _guidance(session, project_id)
        current = _scene_context(session, scene, guidance)
        other = _scene_context(session, comparison, guidance) if comparison is not None else None
        contexts = [current, other] if other is not None else [current]
        pair_needs_review = other is not None and (
            (cross_revision and script_changed) or _facts_differ(current, other)
        )
        affected_shots = []
        history = generation_review(session, scene, generation_inputs(
            scene, [fact.model_dump(mode="json") for fact in current.facts],
        ))
        if comparison is not None:
            history.extend(generation_review(session, comparison, generation_inputs(
                comparison, [fact.model_dump(mode="json") for fact in other.facts],
            )))
        for context in contexts:
            stale_main = any(row.scene_id == context.scene_id and row.plan_id is None
                             and row.status == "stale" for row in history)
            if not stale_main and not pair_needs_review and not any(
                item.reason in {"needs_review", "location_conflict"} for item in context.excluded
            ):
                continue
            shots = session.exec(
                select(Shot).where(Shot.scene_id == context.scene_id).order_by(Shot.position, Shot.id)
            ).all()
            affected_shots.extend(
                BreakdownAffectedShot(
                    id=shot.id, scene_id=shot.scene_id,
                    ref=shot_ref(context.scene_number, shot.shot_number), status=shot.status,
                    storyboard=shot.status == "approved",
                )
                for shot in shots
            )
        return BreakdownChangeReview(
            scene=current, comparison=other, cross_revision=cross_revision,
            script_changed=script_changed, affected_shots=affected_shots,
            generation_review=history,
        )
