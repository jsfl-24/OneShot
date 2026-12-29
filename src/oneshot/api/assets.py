"""Project asset library endpoints."""

from contextlib import contextmanager
from typing import Annotated
from urllib.parse import quote

from fastapi import APIRouter, HTTPException, Path, Response, UploadFile

from oneshot.api.deps import DbSession
from oneshot.api.errors import http_error
from oneshot.schemas import AssetLinkCreate, AssetRead, AssetRename
from oneshot.services import assets
from oneshot.services.errors import ConflictError, InvalidDataError, NotFoundError

router = APIRouter(prefix="/projects/{project_id}/assets", tags=["assets"])
Identifier = Annotated[int, Path(ge=1, le=2**63 - 1)]


@contextmanager
def _translate_errors():
    try:
        yield
    except assets.AssetTooLarge as exc:
        raise HTTPException(status_code=413, detail=str(exc)) from exc
    except InvalidDataError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except (ConflictError, NotFoundError) as exc:
        raise http_error(exc) from exc


@router.get("", response_model=list[AssetRead])
def list_assets(project_id: Identifier, session: DbSession):
    with _translate_errors():
        return assets.list_assets(session, project_id)


@router.post("", response_model=AssetRead, status_code=201)
def import_asset(project_id: Identifier, file: UploadFile, session: DbSession):
    with _translate_errors():
        return assets.import_asset(session, project_id, file.filename, file.file)


@router.get("/{asset_id}", response_model=AssetRead)
def get_asset(project_id: Identifier, asset_id: Identifier, session: DbSession):
    with _translate_errors():
        return assets.get_asset(session, project_id, asset_id)


@router.patch("/{asset_id}", response_model=AssetRead)
def rename_asset(
    project_id: Identifier, asset_id: Identifier, payload: AssetRename, session: DbSession,
):
    with _translate_errors():
        return assets.rename_asset(session, project_id, asset_id, payload.name)


@router.get("/{asset_id}/content", response_class=Response)
def get_asset_content(project_id: Identifier, asset_id: Identifier, session: DbSession):
    with _translate_errors():
        filename, media_type, data = assets.asset_content(session, project_id, asset_id)
    disposition = "attachment" if filename.lower().endswith(".docx") else "inline"
    return Response(data, media_type=media_type, headers={
        "Content-Disposition": f"{disposition}; filename*=UTF-8''{quote(filename, safe='')}",
        "X-Content-Type-Options": "nosniff",
        "Cache-Control": "private, no-store",
        "Cross-Origin-Resource-Policy": "same-origin",
    })


@router.post("/{asset_id}/relink", response_model=AssetRead)
def relink_asset(
    project_id: Identifier, asset_id: Identifier, file: UploadFile, session: DbSession,
):
    with _translate_errors():
        return assets.relink_asset(session, project_id, asset_id, file.filename, file.file)


@router.post("/{asset_id}/links", response_model=AssetRead, status_code=201)
def link_asset(
    project_id: Identifier, asset_id: Identifier, payload: AssetLinkCreate, session: DbSession,
    draft_only: bool = False,
):
    with _translate_errors():
        return assets.link_asset(session, project_id, asset_id, payload, draft_only=draft_only)


@router.delete("/{asset_id}/links/{link_id}", status_code=204, response_class=Response)
def unlink_asset(
    project_id: Identifier, asset_id: Identifier, link_id: Identifier, session: DbSession,
    draft_only: bool = False,
):
    with _translate_errors():
        assets.unlink_asset(session, project_id, asset_id, link_id, draft_only=draft_only)


@router.delete("/{asset_id}", status_code=204, response_class=Response)
def delete_asset(project_id: Identifier, asset_id: Identifier, session: DbSession):
    with _translate_errors():
        assets.delete_asset(session, project_id, asset_id)
