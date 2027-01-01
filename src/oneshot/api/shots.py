"""Shot API routes."""

from typing import Literal

import httpx
from fastapi import APIRouter, HTTPException
from fastapi.responses import Response

from oneshot.api.deps import DbSession
from oneshot.api.errors import http_error
from oneshot.schemas import (
    SHOT_PRESETS,
    AIShotData,
    ReplacementPreview,
    ReplacementPreviewRequest,
    Shot,
    ShotDraftEditRequest,
    ShotGenerateRequest,
    ShotListResponse,
    ShotPlanName,
    ShotPlanRead,
    ShotPresetRead,
    ShotReorderRequest,
    ShotUndoRequest,
    ShotUpdate,
    StoryboardPrompt,
    StoryboardPromptText,
)
from oneshot.services import shot_plans, shot_service, storyboard_service
from oneshot.services.errors import (
    ConflictError,
    InvalidDataError,
    NotFoundError,
)

router = APIRouter(prefix="/shots", tags=["shots"])


@router.get("/presets", response_model=list[ShotPresetRead])
def list_presets():
    return [ShotPresetRead(key=key, label=label) for key, (label, _) in SHOT_PRESETS.items()]


@router.post("/{shot_id}/storyboard/image", response_class=Response)
async def generate_storyboard_image(shot_id: int, payload: StoryboardPromptText, session: DbSession):
    try:
        image = await storyboard_service.generate_image(shot_id, payload, session)
    except (NotFoundError, ConflictError, ValueError, RuntimeError, httpx.HTTPError) as exc:
        raise http_error(exc)
    return Response(image, media_type="image/png", headers={"Cache-Control": "no-store"})


@router.post("/{shot_id}/storyboard", response_model=StoryboardPrompt)
async def generate_storyboard_prompt(shot_id: int, session: DbSession):
    try:
        return await storyboard_service.generate_prompt(shot_id, session)
    except (NotFoundError, ConflictError, ValueError, RuntimeError, httpx.HTTPError) as exc:
        raise http_error(exc)


@router.post("/scenes/{scene_id}/undo", response_model=list[Shot])
def undo_draft_change(scene_id: int, payload: ShotUndoRequest, session: DbSession):
    try:
        return shot_service.undo_draft_change(scene_id, payload.before, payload.expected, session)
    except (NotFoundError, ConflictError, InvalidDataError) as exc:
        raise http_error(exc)


@router.post("/scenes/{scene_id}", response_model=Shot, status_code=201)
def create_manual_shot(scene_id: int, payload: AIShotData, session: DbSession):
    try:
        return shot_service.create_manual_shot(scene_id, payload, session)
    except (NotFoundError, ConflictError, InvalidDataError) as exc:
        raise http_error(exc)


@router.patch("/scenes/{scene_id}/drafts", response_model=list[Shot])
def edit_drafts(scene_id: int, payload: ShotDraftEditRequest, session: DbSession):
    try:
        return shot_service.edit_drafts(scene_id, payload, session)
    except (NotFoundError, ConflictError, InvalidDataError) as exc:
        raise http_error(exc)


@router.get("/scenes/{scene_id}/plans", response_model=list[ShotPlanRead])
def list_plans(scene_id: int, session: DbSession):
    try:
        return shot_plans.list_plans(scene_id, session)
    except NotFoundError as exc:
        raise http_error(exc)


@router.post("/scenes/{scene_id}/plans", response_model=ShotPlanRead, status_code=201)
def create_plan(scene_id: int, payload: ShotPlanName, session: DbSession):
    try:
        return shot_plans.create_plan(scene_id, payload.name, session)
    except (NotFoundError, ConflictError) as exc:
        raise http_error(exc)


@router.post("/scenes/{scene_id}/plans/refresh", response_model=ShotPlanRead, status_code=201)
async def refresh_plan(scene_id: int, session: DbSession):
    try:
        return await shot_service.generate_shots_for_scene(session, scene_id, refresh_draft=True)
    except (NotFoundError, ConflictError, ValueError, RuntimeError, httpx.HTTPError) as exc:
        raise http_error(exc)


@router.get("/scenes/{scene_id}/plans/{plan_id}", response_model=list[Shot])
def get_plan_shots(scene_id: int, plan_id: int, session: DbSession):
    try:
        return shot_plans.get_shots(scene_id, plan_id, session)
    except NotFoundError as exc:
        raise http_error(exc)


@router.patch("/scenes/{scene_id}/plans/{plan_id}", response_model=ShotPlanRead)
def rename_plan(scene_id: int, plan_id: int, payload: ShotPlanName, session: DbSession):
    try:
        return shot_plans.rename_plan(scene_id, plan_id, payload.name, session)
    except NotFoundError as exc:
        raise http_error(exc)


@router.delete("/scenes/{scene_id}/plans/{plan_id}", status_code=204)
def delete_plan(scene_id: int, plan_id: int, session: DbSession):
    try:
        shot_plans.delete_plan(scene_id, plan_id, session)
    except NotFoundError as exc:
        raise http_error(exc)


@router.patch("/scenes/{scene_id}/plans/{plan_id}/drafts", response_model=list[Shot])
def edit_plan_drafts(scene_id: int, plan_id: int, payload: ShotDraftEditRequest, session: DbSession):
    try:
        return shot_plans.edit_drafts(scene_id, plan_id, payload, session)
    except (NotFoundError, ConflictError, InvalidDataError) as exc:
        raise http_error(exc)


@router.put("/scenes/{scene_id}/plans/{plan_id}/reorder", response_model=list[Shot])
def reorder_plan_drafts(scene_id: int, plan_id: int, payload: ShotReorderRequest, session: DbSession):
    try:
        return shot_plans.reorder_drafts(scene_id, plan_id, payload.shot_ids, session)
    except (NotFoundError, InvalidDataError) as exc:
        raise http_error(exc)


@router.post("/replacement-preview", response_model=ReplacementPreview)
def replacement_preview(payload: ReplacementPreviewRequest, session: DbSession):
    """Summarize drafts that require confirmation without starting generation."""
    try:
        return shot_service.replacement_preview(session, **payload.model_dump())
    except NotFoundError as exc:
        raise http_error(exc)


@router.post("/generate", response_model=ShotListResponse)
async def generate_shots(
    payload: ShotGenerateRequest,
    session: DbSession,
    provider: Literal["litert"] | None = None,
):
    """Generate and persist a validated shot list for one scene."""
    try:
        return await shot_service.generate_shots_for_scene(
            session,
            payload.scene_id,
            constraints=payload.constraints,
            provider=provider,
            replace_existing=payload.replace_existing,
            confirmed_snapshot_id=payload.confirmed_snapshot_id,
        )
    except (NotFoundError, ConflictError, ValueError, RuntimeError, httpx.RequestError, httpx.HTTPStatusError) as exc:
        raise http_error(exc)


@router.get("/{shot_id}", response_model=Shot)
def get_shot(shot_id: int, session: DbSession):
    """Retrieve a single shot."""
    try:
        shot = shot_service.get_shot_schema(shot_id, session)
    except (ConflictError, NotFoundError) as exc:
        raise http_error(exc)
    if shot is None:
        raise HTTPException(status_code=404, detail=f"Shot {shot_id} not found")
    return shot


@router.patch("/{shot_id}", response_model=Shot)
def update_shot(shot_id: int, payload: ShotUpdate, session: DbSession):
    """Partially update editable shot fields (approval uses its own endpoint)."""
    try:
        return shot_service.update_shot(shot_id, payload, session)
    except (NotFoundError, ConflictError, InvalidDataError) as exc:
        raise http_error(exc)


@router.post("/{shot_id}/split", response_model=list[Shot])
def split_draft(shot_id: int, session: DbSession):
    try:
        return shot_service.split_draft(shot_id, session)
    except (NotFoundError, ConflictError, InvalidDataError) as exc:
        raise http_error(exc)


@router.post("/{shot_id}/duplicate", response_model=Shot, status_code=201)
def duplicate_shot(shot_id: int, session: DbSession):
    try:
        return shot_service.duplicate_shot(shot_id, session)
    except (NotFoundError, ConflictError, InvalidDataError) as exc:
        raise http_error(exc)


@router.delete("/{shot_id}", status_code=204)
def delete_shot(shot_id: int, session: DbSession):
    """Delete a draft shot; approved shots are protected."""
    try:
        shot_service.delete_shot(shot_id, session)
    except (NotFoundError, ConflictError, InvalidDataError) as exc:
        raise http_error(exc)


@router.put("/{shot_id}/reorder", response_model=list[Shot])
def reorder_shots(shot_id: int, payload: ShotReorderRequest, session: DbSession):
    """Reorder the draft shots of the scene that ``shot_id`` belongs to."""
    try:
        return shot_service.reorder_shots(shot_id, payload.shot_ids, session)
    except (NotFoundError, ConflictError, InvalidDataError) as exc:
        raise http_error(exc)


@router.post("/{shot_id}/approve", response_model=Shot)
def approve_shot(shot_id: int, session: DbSession):
    """Validate and approve a draft shot."""
    try:
        return shot_service.approve_shot(shot_id, session)
    except (NotFoundError, ConflictError, InvalidDataError) as exc:
        raise http_error(exc)
