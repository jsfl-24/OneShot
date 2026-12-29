"""Project Film Bible catalogue and per-scene links."""

import asyncio
from contextlib import contextmanager, suppress
from typing import Annotated

from fastapi import APIRouter, HTTPException, Path, Query, Request, Response

from oneshot.api.deps import DbSession
from oneshot.api.errors import http_error
from oneshot.schemas import (
    BibleCategory,
    BibleSuggestions,
    BreakdownChangeReview,
    BreakdownContext,
    FilmBibleApprove,
    FilmBibleEntryCreate,
    FilmBibleEntryDetail,
    FilmBibleEntryRead,
    FilmBibleEntryUpdate,
    SceneElementAttach,
    SceneElementConfirm,
    SceneElementRead,
    SceneElementUpdate,
)
from oneshot.services import bible_context, bible_service, bible_suggestions
from oneshot.services.errors import ConflictError, InvalidDataError, NotFoundError

router = APIRouter(prefix="/projects/{project_id}", tags=["film bible"])

Version = Annotated[int, Query(ge=1, le=2**63 - 1)]
Identifier = Annotated[int, Path(ge=1, le=2**63 - 1)]


@contextmanager
def _translate_errors():
    try:
        yield
    except bible_service.StaleBreakdownSuggestion as exc:
        raise HTTPException(
            status_code=409,
            detail={"code": "stale_breakdown_suggestion", "message": str(exc)},
        ) from exc
    except bible_service.EntryInUseError as exc:
        raise HTTPException(
            status_code=409, detail={"message": str(exc), "scene_ids": exc.scene_ids}
        ) from exc
    except InvalidDataError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except (ConflictError, NotFoundError) as exc:
        raise http_error(exc) from exc


@router.get("/bible/entries", response_model=list[FilmBibleEntryRead])
def list_entries(
    project_id: Identifier,
    session: DbSession,
    category: BibleCategory | None = None,
    query: Annotated[str | None, Query(max_length=200)] = None,
):
    with _translate_errors():
        return bible_service.list_entries(session, project_id, category, query)


@router.post("/bible/entries", response_model=FilmBibleEntryDetail, status_code=201)
def create_entry(project_id: Identifier, payload: FilmBibleEntryCreate, session: DbSession):
    with _translate_errors():
        return bible_service.create_entry(session, project_id, payload)


@router.get("/bible/entries/{entry_id}", response_model=FilmBibleEntryDetail)
def get_entry(project_id: Identifier, entry_id: Identifier, session: DbSession):
    with _translate_errors():
        return bible_service.get_entry(session, project_id, entry_id)


@router.patch("/bible/entries/{entry_id}", response_model=FilmBibleEntryDetail)
def update_entry(
    project_id: Identifier, entry_id: Identifier, payload: FilmBibleEntryUpdate, session: DbSession
):
    with _translate_errors():
        return bible_service.update_entry(session, project_id, entry_id, payload)


@router.delete("/bible/entries/{entry_id}", status_code=204, response_class=Response)
def delete_entry(
    project_id: Identifier, entry_id: Identifier, expected_version: Version, session: DbSession
):
    with _translate_errors():
        bible_service.delete_entry(session, project_id, entry_id, expected_version)


@router.post("/bible/entries/{entry_id}/approve", response_model=FilmBibleEntryDetail)
def approve_entry(
    project_id: Identifier, entry_id: Identifier, payload: FilmBibleApprove, session: DbSession,
):
    with _translate_errors():
        return bible_service.approve_entry(session, project_id, entry_id, payload.expected_version)


@router.get("/scenes/{scene_id}/breakdown", response_model=list[SceneElementRead])
def list_links(project_id: Identifier, scene_id: Identifier, session: DbSession):
    with _translate_errors():
        return bible_service.list_links(session, project_id, scene_id)


@router.get("/scenes/{scene_id}/breakdown/context", response_model=BreakdownContext)
def context_preview(
    project_id: Identifier,
    scene_id: Identifier,
    session: DbSession,
    compare_scene_id: Annotated[int | None, Query(ge=1, le=2**63 - 1)] = None,
):
    with _translate_errors():
        return bible_context.preview_context(session, project_id, scene_id, compare_scene_id)


@router.get("/scenes/{scene_id}/breakdown/change-review", response_model=BreakdownChangeReview)
def change_review(
    project_id: Identifier,
    scene_id: Identifier,
    session: DbSession,
    compare_scene_id: Annotated[int | None, Query(ge=1, le=2**63 - 1)] = None,
):
    with _translate_errors():
        return bible_context.preview_change_review(session, project_id, scene_id, compare_scene_id)


@router.post("/scenes/{scene_id}/breakdown/suggestions", response_model=BibleSuggestions)
async def suggest_scene_elements(
    project_id: Identifier, scene_id: Identifier, session: DbSession, request: Request,
):
    with _translate_errors():
        generation = asyncio.create_task(
            bible_suggestions.suggest_scene_elements(session, project_id, scene_id)
        )
        try:
            while not generation.done():
                await asyncio.wait({generation}, timeout=0.25)
                if not generation.done() and await request.is_disconnected():
                    return Response(status_code=499)
            return generation.result()
        except bible_suggestions.SuggestionGenerationError as exc:
            raise HTTPException(status_code=502, detail=str(exc)) from exc
        finally:
            if not generation.done():
                generation.cancel()
                with suppress(asyncio.CancelledError):
                    await generation


@router.post("/scenes/{scene_id}/breakdown", response_model=SceneElementRead, status_code=201)
def attach_entry(
    project_id: Identifier, scene_id: Identifier, payload: SceneElementAttach, session: DbSession
):
    with _translate_errors():
        return bible_service.attach_entry(session, project_id, scene_id, payload)


@router.patch("/scenes/{scene_id}/breakdown/{link_id}", response_model=SceneElementRead)
def update_link(
    project_id: Identifier, scene_id: Identifier, link_id: Identifier,
    payload: SceneElementUpdate, session: DbSession,
):
    with _translate_errors():
        return bible_service.update_link(session, project_id, scene_id, link_id, payload)


@router.delete(
    "/scenes/{scene_id}/breakdown/{link_id}", status_code=204, response_class=Response
)
def delete_link(
    project_id: Identifier, scene_id: Identifier, link_id: Identifier,
    expected_version: Version, session: DbSession,
):
    with _translate_errors():
        bible_service.delete_link(session, project_id, scene_id, link_id, expected_version)


@router.post("/scenes/{scene_id}/breakdown/{link_id}/confirm", response_model=SceneElementRead)
def confirm_link(
    project_id: Identifier, scene_id: Identifier, link_id: Identifier,
    payload: SceneElementConfirm, session: DbSession,
):
    with _translate_errors():
        return bible_service.confirm_link(session, project_id, scene_id, link_id, payload)
