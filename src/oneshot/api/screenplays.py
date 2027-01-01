"""Screenplay API routes."""

import asyncio
import json
import re
from typing import Annotated, Literal

import httpx
from fastapi import APIRouter, File, HTTPException, UploadFile
from fastapi.responses import Response, StreamingResponse

from oneshot.api.deps import DbSession
from oneshot.api.errors import http_error
from oneshot.schemas import (
    CallSheetRequest,
    ProductionState,
    RevisionCarryRequest,
    SceneListResponse,
    SceneOrderUpdate,
    SceneRead,
    ScreenplayResponse,
    ShotBatchGenerateRequest,
    ShotListResponse,
)
from oneshot.services import (
    locations,
    pipeline_service,
    production,
    scene_service,
    screenplay_service,
    shot_service,
)
from oneshot.services.errors import ConflictError, InvalidDataError, NotFoundError

router = APIRouter(prefix="/screenplays", tags=["screenplays"])


@router.get("/{screenplay_id}/production", response_model=ProductionState)
def get_production_schedule(screenplay_id: int, session: DbSession):
    try:
        return production.get_schedule(screenplay_id, session)
    except NotFoundError as exc:
        raise http_error(exc) from exc


@router.put("/{screenplay_id}/production", response_model=ProductionState)
def save_production_schedule(screenplay_id: int, payload: ProductionState, session: DbSession):
    try:
        return production.save_schedule(screenplay_id, payload, session)
    except (ConflictError, InvalidDataError, NotFoundError) as exc:
        raise http_error(exc) from exc


@router.post("/{screenplay_id}/production/call-sheet.pdf", response_class=Response)
def download_call_sheet(screenplay_id: int, payload: CallSheetRequest, session: DbSession):
    try:
        document, project_id, day_name = production.call_sheet_pdf(screenplay_id, payload, session)
    except (ConflictError, InvalidDataError, NotFoundError) as exc:
        raise http_error(exc) from exc
    label = re.sub(r"[^a-zA-Z0-9_-]+", "-", day_name).strip("-") or "shoot-day"
    filename = f"oneshot-project-{project_id}-{label}-call-sheet.pdf"
    return Response(document, media_type="application/pdf", headers={
        "Content-Disposition": f'attachment; filename="{filename}"',
    })


@router.post("/{screenplay_id}/carry-forward")
def carry_revision_scenes(screenplay_id: int, payload: RevisionCarryRequest, session: DbSession):
    try:
        screenplay_service.carry_revision_scenes(screenplay_id, payload, session)
    except (ConflictError, InvalidDataError, NotFoundError) as exc:
        raise http_error(exc)
    return {"copied": len(payload.scenes)}


def _screenplay_response(s) -> ScreenplayResponse:
    chars = list(s.characters or [])
    return ScreenplayResponse(
        id=s.id,
        project_id=s.project_id,
        filename=s.filename,
        format=s.format,
        source_path=s.source_path,
        one_liner=s.one_liner,
        genre=s.genre,
        story_abstract=s.story_abstract,
        characters=chars,
        analyzed=s.analyzed,
        created_at=s.created_at,
    )


def _scene_list_response(screenplay_id: int, scenes) -> SceneListResponse:
    info = locations.ordered_map(scenes)
    return SceneListResponse(
        screenplay_id=screenplay_id,
        total_scenes=len(scenes),
        scenes=[SceneRead(**scene_service.to_dict(s), **info[s.id].fields()) for s in scenes],
    )


@router.post("/projects/{project_id}/upload", response_model=ScreenplayResponse)
async def upload_screenplay(
    project_id: int,
    file: Annotated[UploadFile, File()],
    session: DbSession,
):
    if screenplay_service.get_project(project_id, session) is None:
        raise HTTPException(status_code=404, detail=f"Project {project_id} not found")

    extension = (file.filename or "").split(".")[-1].lower()
    if extension not in {"pdf", "docx", "txt"}:
        raise HTTPException(
            status_code=415, detail=f"Unsupported file format: .{extension}"
        )

    try:
        screenplay, _scenes = screenplay_service.ingest_screenplay(file, project_id, session)
    except NotFoundError as exc:
        raise http_error(exc) from exc
    return _screenplay_response(screenplay)


@router.get("/projects/{project_id}", response_model=list[ScreenplayResponse])
def list_screenplays(project_id: int, session: DbSession):
    if screenplay_service.get_project(project_id, session) is None:
        raise HTTPException(status_code=404, detail=f"Project {project_id} not found")
    return [
        _screenplay_response(s)
        for s in screenplay_service.list_screenplays(project_id, session)
    ]


@router.get("/{screenplay_id}", response_model=ScreenplayResponse)
def get_screenplay(screenplay_id: int, session: DbSession):
    screenplay = screenplay_service.get_screenplay(screenplay_id, session)
    if screenplay is None:
        raise HTTPException(status_code=404, detail=f"Screenplay {screenplay_id} not found")
    return _screenplay_response(screenplay)


@router.get("/projects/{project_id}/{screenplay_id}/source")
def screenplay_source(project_id: int, screenplay_id: int, session: DbSession) -> dict[str, str]:
    screenplay = screenplay_service.get_screenplay(screenplay_id, session)
    if screenplay is None or screenplay.project_id != project_id:
        raise HTTPException(status_code=404, detail=f"Screenplay {screenplay_id} not found")
    return {"text": screenplay.extracted_text}


@router.get("/{screenplay_id}/scenes", response_model=SceneListResponse)
def list_scenes(screenplay_id: int, session: DbSession):
    screenplay = screenplay_service.get_screenplay(screenplay_id, session)
    if screenplay is None:
        raise HTTPException(status_code=404, detail=f"Screenplay {screenplay_id} not found")
    scenes = screenplay_service.list_scenes(screenplay_id, session)
    return _scene_list_response(screenplay_id, scenes)


@router.put("/{screenplay_id}/scene-order", response_model=SceneListResponse)
def reorder_scenes(screenplay_id: int, payload: SceneOrderUpdate, session: DbSession):
    try:
        scenes = screenplay_service.reorder_scenes(screenplay_id, payload.scene_ids, session)
    except NotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return _scene_list_response(screenplay_id, scenes)


@router.post("/{screenplay_id}/detect-scenes", response_model=SceneListResponse)
async def detect_scenes(
    screenplay_id: int, session: DbSession, provider: Literal["litert"] | None = None
):
    """Run LLM scene detection and merge with regex-detected scenes."""
    try:
        scenes = await scene_service.detect_scenes_llm_and_merge(
            screenplay_id, session, provider=provider
        )
    except HTTPException:
        raise
    except (NotFoundError, ValueError, RuntimeError, httpx.RequestError, httpx.HTTPStatusError) as exc:
        raise http_error(exc)
    return _scene_list_response(screenplay_id, scenes)


@router.post("/{screenplay_id}/analyze")
async def analyze_screenplay(
    screenplay_id: int, session: DbSession, provider: Literal["litert"] | None = None
):
    """Analyze the full screenplay and persist film metadata (one-liner, genre, abstract, characters)."""
    try:
        screenplay = await screenplay_service.analyze_screenplay(
            screenplay_id, session, provider=provider
        )
    except HTTPException:
        raise
    except (NotFoundError, ValueError, RuntimeError, httpx.RequestError, httpx.HTTPStatusError) as exc:
        raise http_error(exc)
    return _screenplay_response(screenplay)


@router.post("/{screenplay_id}/full-pipeline-stream")
async def full_pipeline_stream(
    screenplay_id: int,
    session: DbSession,
    provider: Literal["litert"] | None = None,
    generate_shots: bool = False,
):
    """Run the full pipeline and stream progress via Server-Sent Events."""
    if generate_shots:
        try:
            shot_service.require_screenplay_ready(session, screenplay_id)
        except ValueError as exc:
            raise http_error(exc)

    async def event_stream():
        queue: asyncio.Queue = asyncio.Queue()

        async def on_progress(payload: dict):
            await queue.put(f"event: progress\ndata: {json.dumps(payload)}\n\n")

        pipeline_task = asyncio.create_task(
            pipeline_service.run_full_pipeline_stream(
                screenplay_id,
                session,
                provider=provider,
                generate_shots=generate_shots,
                on_progress=on_progress,
            )
        )

        while True:
            while not queue.empty():
                yield await queue.get()

            done, _ = await asyncio.wait({pipeline_task}, timeout=0.25)
            if done:
                while not queue.empty():
                    yield await queue.get()
                try:
                    scenes = pipeline_task.result()
                except Exception as exc:  # noqa: BLE001 - surface provider/validation errors to the UI
                    yield f"event: error\ndata: {json.dumps({'message': str(exc)})}\n\n"
                    break
                screenplay = screenplay_service.get_screenplay(screenplay_id, session)
                final = _scene_list_response(screenplay_id, scenes)
                payload = {
                    "scenes": [s.model_dump(mode="json") for s in final.scenes],
                    "total_scenes": final.total_scenes,
                    "screenplay_id": screenplay_id,
                    "screenplay": _screenplay_response(screenplay).model_dump(mode="json") if screenplay else None,
                }
                yield f"event: complete\ndata: {json.dumps(payload)}\n\n"
                break

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
        },
    )


@router.post("/{screenplay_id}/full-pipeline", response_model=SceneListResponse)
async def full_pipeline(
    screenplay_id: int,
    session: DbSession,
    provider: Literal["litert"] | None = None,
    generate_shots: bool = False,
):
    """LLM-detect scenes, analyze all scenes, and extract film metadata.

    When ``generate_shots`` is true, a shot plan is also generated for every scene.
    """
    try:
        scenes = await pipeline_service.run_full_pipeline(
            screenplay_id,
            session,
            provider=provider,
            generate_shots=generate_shots,
        )
    except HTTPException:
        raise
    except (NotFoundError, ValueError, RuntimeError, httpx.RequestError, httpx.HTTPStatusError) as exc:
        raise http_error(exc)
    return _scene_list_response(screenplay_id, scenes)


@router.post("/{screenplay_id}/generate-shots", response_model=list[ShotListResponse])
async def generate_shots_for_screenplay(
    screenplay_id: int,
    session: DbSession,
    payload: ShotBatchGenerateRequest | None = None,
    provider: Literal["litert"] | None = None,
):
    """Generate (or regenerate) shot plans for every scene in a screenplay."""
    if screenplay_service.get_screenplay(screenplay_id, session) is None:
        raise HTTPException(status_code=404, detail=f"Screenplay {screenplay_id} not found")
    constraints = payload.constraints if payload else None
    replace_existing = payload.replace_existing if payload else False
    try:
        return await shot_service.generate_shots_for_screenplay(
            session,
            screenplay_id,
            constraints=constraints,
            provider=provider,
            replace_existing=replace_existing,
            confirmed_snapshot_id=payload.confirmed_snapshot_id if payload else None,
        )
    except HTTPException:
        raise
    except (NotFoundError, ValueError, RuntimeError, httpx.RequestError, httpx.HTTPStatusError) as exc:
        raise http_error(exc)


@router.post("/{screenplay_id}/generate-shots-stream")
async def generate_shots_for_screenplay_stream(
    screenplay_id: int,
    session: DbSession,
    payload: ShotBatchGenerateRequest | None = None,
    provider: Literal["litert"] | None = None,
):
    """Batch-generate shot plans for every scene, streaming progress as SSE."""
    if screenplay_service.get_screenplay(screenplay_id, session) is None:
        raise HTTPException(status_code=404, detail=f"Screenplay {screenplay_id} not found")
    constraints = payload.constraints if payload else None
    replace_existing = payload.replace_existing if payload else False
    confirmation = payload.confirmed_snapshot_id if payload else None
    checked_scenes = None
    try:
        shot_service.require_screenplay_ready(session, screenplay_id)
    except ValueError as exc:
        raise http_error(exc)
    if replace_existing:
        # Reject stale confirmations before SSE sends HTTP 200.
        try:
            checked_scenes = shot_service.check_batch_replacement(
                session, screenplay_id, confirmation
            )
        except ValueError as exc:
            raise http_error(exc)

    async def event_stream():
        queue: asyncio.Queue = asyncio.Queue()

        async def on_progress(payload: dict):
            await queue.put(f"event: progress\ndata: {json.dumps(payload)}\n\n")

        task = asyncio.create_task(
            shot_service.generate_shots_for_screenplay(
                session,
                screenplay_id,
                constraints=constraints,
                provider=provider,
                replace_existing=replace_existing,
                confirmed_snapshot_id=confirmation,
                checked_scenes=checked_scenes,
                on_progress=on_progress,
            )
        )

        while True:
            while not queue.empty():
                yield await queue.get()
            done, _ = await asyncio.wait({task}, timeout=0.25)
            if done:
                while not queue.empty():
                    yield await queue.get()
                try:
                    results = task.result()
                except Exception as exc:  # noqa: BLE001 - surface errors to the UI
                    yield f"event: error\ndata: {json.dumps({'message': str(exc)})}\n\n"
                    break
                payload = {
                    "plans": [r.model_dump(mode="json") for r in results],
                    "total_scenes": len(results),
                    "screenplay_id": screenplay_id,
                }
                yield f"event: complete\ndata: {json.dumps(payload)}\n\n"
                break

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
        },
    )
