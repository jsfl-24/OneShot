"""Project API routes."""

from fastapi import APIRouter, HTTPException, UploadFile
from fastapi.responses import Response
from pydantic import TypeAdapter, ValidationError
from sqlmodel import select

from oneshot.api.deps import DbSession
from oneshot.api.errors import http_error
from oneshot.db_models import Project
from oneshot.schemas import (
    ProjectBackupDocument,
    ProjectCreate,
    ProjectRead,
    ProjectRename,
    ProjectSummary,
)
from oneshot.services import export_service, project_service
from oneshot.services.errors import ConflictError, InvalidDataError, NotFoundError

router = APIRouter(prefix="/projects", tags=["projects"])
BACKUP_ADAPTER = TypeAdapter(ProjectBackupDocument)


@router.post("", response_model=ProjectRead)
def create_project(project: ProjectCreate, session: DbSession):
    db_project = Project(name=project.name, description=project.description)
    session.add(db_project)
    session.commit()
    session.refresh(db_project)
    return db_project


@router.get("", response_model=list[ProjectRead])
def list_projects(session: DbSession):
    return list(session.exec(select(Project).where(Project.archived_at.is_(None))).all())


@router.get("/catalog", response_model=list[ProjectSummary])
def project_catalog(session: DbSession):
    return project_service.project_catalog(session)


@router.post("/restore-backup", response_model=ProjectRead, status_code=201)
def restore_backup(file: UploadFile, session: DbSession):
    data = file.file.read(project_service.BACKUP_LIMIT + 1)
    if len(data) > project_service.BACKUP_LIMIT:
        raise HTTPException(status_code=413, detail="Project backup exceeds 64 MiB.")
    try:
        backup = BACKUP_ADAPTER.validate_json(data)
        return project_service.restore_backup(backup, session)
    except ValidationError as exc:
        raise HTTPException(status_code=400, detail="Invalid or unsupported OneShot backup.") from exc
    except (ConflictError, InvalidDataError) as exc:
        raise http_error(exc)


@router.get("/{project_id}/backup")
def download_backup(project_id: int, session: DbSession):
    try:
        return Response(
            project_service.export_backup(project_id, session),
            media_type="application/json",
            headers={
                "Content-Disposition": f'attachment; filename="oneshot-project-{project_id}.json"',
                "Cache-Control": "no-store",
            },
        )
    except (NotFoundError, ConflictError, InvalidDataError) as exc:
        raise http_error(exc)


@router.get("/{project_id}/approved-shots.csv")
def download_approved_shots(project_id: int, session: DbSession):
    try:
        return Response(
            export_service.approved_shots_csv(project_id, session),
            media_type="text/csv",
            headers={
                "Content-Disposition": f'attachment; filename="oneshot-project-{project_id}-approved-shots.csv"',
                "Cache-Control": "no-store",
            },
        )
    except NotFoundError as exc:
        raise http_error(exc)


@router.get("/{project_id}/approved-shots.pdf")
def download_approved_shots_pdf(project_id: int, session: DbSession):
    try:
        return Response(
            export_service.approved_shots_pdf(project_id, session),
            media_type="application/pdf",
            headers={
                "Content-Disposition": f'attachment; filename="oneshot-project-{project_id}-approved-shots.pdf"',
                "Cache-Control": "no-store",
            },
        )
    except NotFoundError as exc:
        raise http_error(exc)


@router.get("/{project_id}/approved-shots.xlsx")
def download_approved_shots_xlsx(project_id: int, session: DbSession):
    try:
        return Response(
            export_service.approved_shots_xlsx(project_id, session),
            media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            headers={
                "Content-Disposition": f'attachment; filename="oneshot-project-{project_id}-approved-shots.xlsx"',
                "Cache-Control": "no-store",
            },
        )
    except NotFoundError as exc:
        raise http_error(exc)


@router.get("/{project_id}", response_model=ProjectRead)
def get_project(project_id: int, session: DbSession):
    project = session.get(Project, project_id)
    if project is None:
        raise HTTPException(status_code=404, detail=f"Project {project_id} not found")
    return project


@router.patch("/{project_id}", response_model=ProjectRead)
def rename_project(project_id: int, payload: ProjectRename, session: DbSession):
    try:
        return project_service.update_project(project_id, payload, session)
    except NotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.delete("/{project_id}")
def delete_project(project_id: int, session: DbSession):
    try:
        project_service.delete_project(project_id, session)
    except NotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except ConflictError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return {"id": project_id, "deleted": True}


def _set_archived(project_id: int, archived: bool, session: DbSession):
    try:
        return project_service.set_archived(project_id, archived, session)
    except NotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/{project_id}/archive", response_model=ProjectRead)
def archive_project(project_id: int, session: DbSession):
    return _set_archived(project_id, True, session)


@router.post("/{project_id}/restore", response_model=ProjectRead)
def restore_project(project_id: int, session: DbSession):
    return _set_archived(project_id, False, session)


@router.post("/{project_id}/duplicate", response_model=ProjectRead)
def duplicate_project(project_id: int, session: DbSession):
    try:
        return project_service.duplicate_project(project_id, session)
    except NotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ConflictError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
