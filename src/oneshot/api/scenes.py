"""Scene API routes."""

from typing import Literal

import httpx
from fastapi import APIRouter, HTTPException

from oneshot.api.deps import DbSession
from oneshot.api.errors import http_error
from oneshot.schemas import LocationUpdate, OpeningReview, OpeningState, SceneRead, Shot
from oneshot.services import locations, scene_service, shot_service
from oneshot.services.errors import ConflictError, InvalidDataError, NotFoundError

router = APIRouter(prefix="/scenes", tags=["scenes"])


def _to_read(scene, session: DbSession) -> SceneRead:
    return SceneRead(**scene_service.to_dict(scene), **locations.resolve(session, scene).fields())


@router.put("/{scene_id}/location", response_model=SceneRead)
def correct_location(scene_id: int, payload: LocationUpdate, session: DbSession):
    try:
        return _to_read(locations.correct(session, scene_id, payload), session)
    except (InvalidDataError, NotFoundError) as exc:
        raise http_error(exc) from exc


@router.get("/{scene_id}/opening", response_model=OpeningState)
def opening_state(scene_id: int, session: DbSession):
    try:
        return shot_service.opening_state(session, scene_id)
    except (ConflictError, InvalidDataError, NotFoundError) as exc:
        raise http_error(exc) from exc


@router.post("/{scene_id}/opening", response_model=OpeningState)
def review_opening(scene_id: int, payload: OpeningReview, session: DbSession):
    try:
        return shot_service.review_opening(
            session, scene_id, version=payload.version, first_shot_id=payload.first_shot_id,
            new_shot=payload.new_shot,
        )
    except (ConflictError, InvalidDataError, NotFoundError) as exc:
        raise http_error(exc) from exc


@router.post("/{scene_id}/analyze", response_model=SceneRead)
async def analyze_scene(
    scene_id: int,
    session: DbSession,
    provider: Literal["litert"] | None = None,
):
    """Analyze a single scene with the LLM and persist structured data."""
    try:
        scene = await scene_service.analyze_scene(scene_id, session, provider=provider)
    except HTTPException:
        raise
    except (NotFoundError, ValueError, RuntimeError, httpx.RequestError, httpx.HTTPStatusError) as exc:
        raise http_error(exc)
    return _to_read(scene, session)


@router.get("/{scene_id}", response_model=SceneRead)
def get_scene(scene_id: int, session: DbSession):
    scene = scene_service.get_scene(scene_id, session)
    if scene is None:
        raise HTTPException(status_code=404, detail=f"Scene {scene_id} not found")
    return _to_read(scene, session)


@router.get("/{scene_id}/shots", response_model=list[Shot])
def list_scene_shots(scene_id: int, session: DbSession):
    scene = scene_service.get_scene(scene_id, session)
    if scene is None:
        raise HTTPException(status_code=404, detail=f"Scene {scene_id} not found")
    try:
        return shot_service.list_shot_schemas(scene, session)
    except (ConflictError, NotFoundError) as exc:
        raise http_error(exc)
