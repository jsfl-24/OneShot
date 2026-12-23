"""Read-only replacement previews and optimistic concurrency checks."""

import hashlib
import json
from dataclasses import dataclass

from sqlmodel import Session, select

from oneshot.db_models import Scene, Screenplay, Shot
from oneshot.services import locations
from oneshot.services.errors import ConflictError, InvalidDataError, NotFoundError


def digest(value: object) -> str:
    encoded = json.dumps(value, sort_keys=True, separators=(",", ":")).encode()
    return hashlib.sha256(encoded).hexdigest()


def scene_digest(scene: Scene, shots: list[Shot], location_version: str) -> str:
    return digest(
        [scene.id, scene.scene_number, location_version, [s.model_dump(mode="json") for s in shots]]
    )


@dataclass
class Snapshot:
    snapshot_id: str
    affected: list[dict]
    by_scene: dict[int, str]
    review_required: list[int]

    def confirm(self, supplied: str | None) -> None:
        if self.review_required:
            raise ConflictError(
                f"Scene {self.review_required[0]}: review the legacy opening shot before replacement."
            )
        if supplied is None and self.affected:
            raise ConflictError("Confirmation required. Refresh the replacement preview.")
        if supplied is not None and supplied != self.snapshot_id:
            raise ConflictError("Replacement preview is stale. Refresh it and confirm again.")


def capture(
    session: Session, *, scene_id: int | None = None, screenplay_id: int | None = None
) -> Snapshot:
    if (scene_id is None) == (screenplay_id is None):
        raise InvalidDataError("Specify exactly one scene or screenplay")
    if scene_id is not None:
        scene = session.get(Scene, scene_id, populate_existing=True)
        if scene is None:
            raise NotFoundError(f"Scene {scene_id} not found")
        scenes = [scene]
        scope = ("scene", scene_id)
    else:
        if session.get(Screenplay, screenplay_id, populate_existing=True) is None:
            raise NotFoundError(f"Screenplay {screenplay_id} not found")
        scenes = session.exec(
            select(Scene)
            .where(Scene.screenplay_id == screenplay_id)
            .order_by(Scene.scene_number, Scene.id)
            .execution_options(populate_existing=True)
        ).all()
        scope = ("screenplay", screenplay_id)

    grouped = {scene.id: [] for scene in scenes}
    for shot in session.exec(
        select(Shot)
        .where(Shot.scene_id.in_(grouped.keys()))
        .order_by(Shot.position, Shot.id)
        .execution_options(populate_existing=True)
    ):
        grouped[shot.scene_id].append(shot)

    affected = []
    by_scene = {}
    review_required = []
    location_map = locations.for_screenplay(session, scenes[0].screenplay_id) if scenes else {}
    for scene in scenes:
        shots = grouped[scene.id]
        by_scene[scene.id] = scene_digest(scene, shots, location_map[scene.id].version)
        if shots and shots[0].is_establishing is None and location_map[scene.id].requires_establishing:
            review_required.append(scene.id)
        drafts = [s for s in shots if s.status != "approved"]
        edited = sum(s.manually_edited is True for s in drafts)
        unknown = sum(s.manually_edited is None for s in drafts)
        if edited or unknown:
            affected.append(
                {
                    "scene_id": scene.id,
                    "scene_number": scene.scene_number,
                    "edited_count": edited,
                    "unknown_count": unknown,
                }
            )
    return Snapshot(digest([scope, list(by_scene.items())]), affected, by_scene, review_required)
