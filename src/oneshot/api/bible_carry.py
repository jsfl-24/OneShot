"""Preview and confirm revision Breakdown carry operations."""

from typing import Annotated

from fastapi import APIRouter, HTTPException, Path

from oneshot.api.deps import DbSession
from oneshot.api.errors import http_error
from oneshot.schemas import (
    BreakdownCarryPreview,
    BreakdownCarryPreviewRequest,
    BreakdownCarryRequest,
)
from oneshot.services import bible_carry
from oneshot.services.errors import ConflictError, InvalidDataError, NotFoundError

router = APIRouter(prefix="/projects/{project_id}/breakdown", tags=["film bible"])
ProjectId = Annotated[int, Path(ge=1, le=2**63 - 1)]


@router.post("/carry-preview", response_model=BreakdownCarryPreview)
def preview_breakdown(project_id: ProjectId, payload: BreakdownCarryPreviewRequest, session: DbSession):
    try:
        return bible_carry.preview(session, project_id, payload)
    except InvalidDataError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except (ConflictError, NotFoundError) as exc:
        raise http_error(exc) from exc


@router.post("/carry")
def carry_breakdown(project_id: ProjectId, payload: BreakdownCarryRequest, session: DbSession):
    try:
        return {"copied": bible_carry.carry(session, project_id, payload)}
    except InvalidDataError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except (ConflictError, NotFoundError) as exc:
        raise http_error(exc) from exc
