"""Project catalog, archive, duplication and deletion."""

import base64
import logging
from datetime import UTC, datetime
from io import BytesIO
from pathlib import Path

from sqlalchemy import case, delete, func, or_
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, select

from oneshot.config import settings
from oneshot.db_models import (
    AlternateShotPlan,
    AssetLink,
    FilmBibleEntry,
    ProductionConstraints,
    ProductionSchedule,
    Project,
    ProjectAsset,
    Scene,
    SceneElement,
    Screenplay,
    Shot,
)
from oneshot.schemas import (
    AssetBackup,
    AssetLinkBackup,
    CameraAngle,
    CameraMovement,
    FilmBibleEntryBackup,
    FilmBibleEntryBackupV3,
    ProjectBackup,
    ProjectBackupDocument,
    ProjectBackupV2,
    ProjectBackupV3,
    ProjectBackupV4,
    ProjectRead,
    ProjectRename,
    ProjectSummary,
    SceneElementBackup,
    SceneElementBackupV3,
    ShotStatus,
    ShotType,
)
from oneshot.services.assets import (
    asset_path,
    cleanup_asset_file,
    read_asset_file,
    store_asset_file,
)
from oneshot.services.errors import ConflictError, InvalidDataError, NotFoundError
from oneshot.services.screenplay_service import save_source

logger = logging.getLogger(__name__)
BACKUP_LIMIT = 64 * 1024 * 1024


def project_catalog(session: Session) -> list[ProjectSummary]:
    screenplay_stats = (
        select(
            Screenplay.project_id,
            func.count().label("total"),
            func.max(
                Screenplay.created_at, type_=Screenplay.__table__.c.created_at.type
            ).label("latest"),
        )
        .group_by(Screenplay.project_id)
        .subquery()
    )
    scene_stats = (
        select(
            Scene.project_id,
            func.count().label("total"),
            func.sum(case((Scene.analyzed.is_(True), 1), else_=0)).label("analyzed"),
            func.max(Scene.created_at, type_=Scene.__table__.c.created_at.type).label("latest"),
        )
        .join(Screenplay, Screenplay.id == Scene.screenplay_id)
        .where(Screenplay.project_id == Scene.project_id)
        .group_by(Scene.project_id)
        .subquery()
    )
    shot_stats = (
        select(
            Scene.project_id,
            func.count().label("total"),
            func.count(func.distinct(Shot.scene_id)).label("covered"),
            func.max(Shot.updated_at, type_=Shot.__table__.c.updated_at.type).label("latest"),
        )
        .select_from(Shot)
        .join(Scene, Scene.id == Shot.scene_id)
        .join(Screenplay, Screenplay.id == Scene.screenplay_id)
        .where(Screenplay.project_id == Scene.project_id)
        .group_by(Scene.project_id)
        .subquery()
    )
    query = (
        select(
            Project, screenplay_stats.c.total, scene_stats.c.total, scene_stats.c.analyzed,
            shot_stats.c.total, shot_stats.c.covered, screenplay_stats.c.latest,
            scene_stats.c.latest, shot_stats.c.latest,
        )
        .outerjoin(screenplay_stats, screenplay_stats.c.project_id == Project.id)
        .outerjoin(scene_stats, scene_stats.c.project_id == Project.id)
        .outerjoin(shot_stats, shot_stats.c.project_id == Project.id)
    )
    summaries = []
    for project, screenplays, scenes, analyzed, shots, covered, *activity in session.exec(query):
        values = ProjectRead.model_validate(project, from_attributes=True).model_dump()
        timestamps = (timestamp for timestamp in [project.updated_at, *activity] if timestamp)
        values["updated_at"] = max(
            timestamp.replace(tzinfo=UTC) if timestamp.tzinfo is None else timestamp
            for timestamp in timestamps
        )
        summaries.append(ProjectSummary(
            **values,
            screenplay_count=screenplays or 0,
            scene_count=scenes or 0,
            analyzed_scene_count=analyzed or 0,
            shot_count=shots or 0,
            scenes_with_shots=covered or 0,
        ))
    return summaries


def update_project(project_id: int, payload: ProjectRename, session: Session) -> Project:
    project = session.get(Project, project_id)
    if project is None:
        raise NotFoundError(f"Project {project_id} not found")
    project.sqlmodel_update(payload.model_dump(exclude_unset=True))
    project.updated_at = datetime.now(UTC)
    session.commit()
    session.refresh(project)
    return project


def set_archived(project_id: int, archived: bool, session: Session) -> Project:
    with session.begin():
        session.connection().exec_driver_sql("BEGIN IMMEDIATE")
        project = session.get(Project, project_id)
        if project is None:
            raise NotFoundError(f"Project {project_id} not found")
        if archived != (project.archived_at is not None):
            now = datetime.now(UTC)
            project.archived_at = now if archived else None
            project.updated_at = now
    session.refresh(project)
    return project


def _copy_name(session: Session, name: str) -> str:
    base = f"{name} (copy"
    names = set(session.exec(select(Project.name).where(Project.name.startswith(
        base, autoescape=True
    ))))
    candidate = f"{base})"
    count = 2
    while candidate in names:
        candidate = f"{base} {count})"
        count += 1
    return candidate


def _local_source(screenplay: Screenplay) -> Path:
    source = Path(screenplay.source_path)
    if (
        source.parent.resolve() != settings.UPLOAD_DIR.resolve()
        or source.is_symlink()
        or not source.is_file()
    ):
        raise ConflictError(f"Screenplay {screenplay.id} has no safe local upload to copy.")
    return source


def _copy_source(screenplay: Screenplay) -> Path:
    try:
        with _local_source(screenplay).open("rb") as handle:
            return save_source(handle, screenplay.filename)
    except ConflictError:
        raise
    except (OSError, RuntimeError, ValueError) as exc:
        raise ConflictError(f"Could not copy the upload for screenplay {screenplay.id}.") from exc


def _bible_backup_rows(
    session: Session, project_id: int
) -> tuple[list[FilmBibleEntryBackupV3], list[SceneElementBackupV3]]:
    entries = select(FilmBibleEntry).where(
        FilmBibleEntry.project_id == project_id
    ).order_by(FilmBibleEntry.id)
    links = (
        select(SceneElement)
        .join(FilmBibleEntry, FilmBibleEntry.id == SceneElement.entry_id)
        .where(FilmBibleEntry.project_id == project_id)
        .order_by(SceneElement.id)
    )
    return (
        [FilmBibleEntryBackupV3.model_validate(row) for row in session.exec(entries)],
        [SceneElementBackupV3.model_validate(row) for row in session.exec(links)],
    )


def _insert_bible_rows(
    session: Session,
    project_id: int,
    scene_ids: dict[int, int],
    entries: list[FilmBibleEntryBackup] | list[FilmBibleEntryBackupV3],
    links: list[SceneElementBackup] | list[SceneElementBackupV3],
) -> dict[int, int]:
    entry_ids: dict[int, int] = {}
    for row in entries:
        entry = FilmBibleEntry(project_id=project_id, **row.model_dump(exclude={"id"}))
        session.add(entry)
        session.flush()
        entry_ids[row.id] = entry.id

    for row in links:
        session.add(SceneElement(
            scene_id=scene_ids[row.scene_id],
            entry_id=entry_ids[row.entry_id],
            **row.model_dump(exclude={"id", "scene_id", "entry_id"}),
        ))
    return entry_ids


def _project_assets(session: Session, project_id: int):
    return session.exec(
        select(ProjectAsset).where(ProjectAsset.project_id == project_id).order_by(ProjectAsset.id)
    ).all()


def _project_asset_links(session: Session, project_id: int):
    return session.exec(
        select(AssetLink)
        .join(ProjectAsset, ProjectAsset.id == AssetLink.asset_id)
        .where(ProjectAsset.project_id == project_id)
        .order_by(AssetLink.id)
    ).all()


def _insert_asset(
    session: Session, project_id: int, asset: ProjectAsset | AssetBackup, data: bytes,
    staged_files: list[Path],
) -> int:
    path, media_type, byte_size = store_asset_file(BytesIO(data), asset.filename)
    staged_files.append(path)
    if (media_type, byte_size) != (asset.media_type, asset.byte_size):
        raise InvalidDataError("Project asset data does not match its metadata.")
    copy = ProjectAsset(
        project_id=project_id,
        name=asset.name,
        filename=asset.filename,
        media_type=media_type,
        byte_size=byte_size,
        storage_name=path.name,
        created_at=asset.created_at,
    )
    session.add(copy)
    session.flush()
    return copy.id


def _insert_asset_link(
    session: Session, link: AssetLink | AssetLinkBackup, asset_ids: dict[int, int],
    entry_ids: dict[int, int], shot_ids: dict[int, int],
) -> None:
    targets = entry_ids if link.target_kind == "bible_entry" else shot_ids
    session.add(AssetLink(
        asset_id=asset_ids[link.asset_id],
        target_kind=link.target_kind,
        target_id=targets[link.target_id],
    ))


def _copy_project_rows(
    session: Session, source_id: int, copy_id: int, copied_files: list[Path],
    copied_assets: list[Path],
) -> None:
    screenplay_ids: dict[int, int] = {}
    for screenplay in session.exec(select(Screenplay).where(Screenplay.project_id == source_id)):
        path = _copy_source(screenplay)
        copied_files.append(path)
        copy = Screenplay(
            **screenplay.model_dump(exclude={"id", "project_id", "source_path"}),
            project_id=copy_id,
            source_path=str(path),
        )
        session.add(copy)
        session.flush()
        screenplay_ids[screenplay.id] = copy.id

    scene_ids: dict[int, int] = {}
    for scene in session.exec(select(Scene).where(Scene.project_id == source_id)):
        copy = Scene(
            **scene.model_dump(exclude={"id", "project_id", "screenplay_id"}),
            project_id=copy_id,
            screenplay_id=screenplay_ids[scene.screenplay_id],
        )
        session.add(copy)
        session.flush()
        scene_ids[scene.id] = copy.id

    source_shots = select(Shot).join(Scene, Scene.id == Shot.scene_id).where(
        Scene.project_id == source_id
    )
    shots = {
        shot.id: Shot(**shot.model_dump(exclude={"id", "scene_id"}), scene_id=scene_ids[shot.scene_id])
        for shot in session.exec(source_shots)
    }
    session.add_all(shots.values())

    constraints = select(ProductionConstraints).where(
        ProductionConstraints.project_id == source_id
    )
    for row in session.exec(constraints):
        session.add(ProductionConstraints(
            **row.model_dump(exclude={"id", "project_id", "scene_id"}),
            project_id=copy_id,
            scene_id=scene_ids[row.scene_id] if row.scene_id is not None else None,
        ))

    entry_ids = _insert_bible_rows(session, copy_id, scene_ids, *_bible_backup_rows(session, source_id))
    assets = _project_assets(session, source_id)
    if assets:
        session.flush()
        asset_ids = {
            asset.id: _insert_asset(session, copy_id, asset, read_asset_file(asset), copied_assets)
            for asset in assets
        }
        shot_ids = {old_id: shot.id for old_id, shot in shots.items()}
        for link in _project_asset_links(session, source_id):
            _insert_asset_link(session, link, asset_ids, entry_ids, shot_ids)


def duplicate_project(project_id: int, session: Session) -> Project:
    """Copy saved project data and independent uploads, without rerunning inference."""
    copied_files: list[Path] = []
    copied_assets: list[Path] = []
    try:
        with session.begin():
            session.connection().exec_driver_sql("BEGIN IMMEDIATE")
            source = session.get(Project, project_id)
            if source is None:
                raise NotFoundError(f"Project {project_id} not found")
            _check_ownership(session, project_id)
            copy = Project(name=_copy_name(session, source.name), description=source.description)
            session.add(copy)
            session.flush()
            _copy_project_rows(session, project_id, copy.id, copied_files, copied_assets)
    except Exception:
        for path in copied_assets:
            cleanup_asset_file(path)
        for path in copied_files:
            try:
                path.unlink(missing_ok=True)
            except OSError:
                logger.warning(
                    "Could not remove an incomplete duplicate upload for project %s.", project_id
                )
        raise
    session.refresh(copy)
    return copy


def export_backup(project_id: int, session: Session) -> bytes:
    with session.begin():
        session.connection().exec_driver_sql("BEGIN IMMEDIATE")
        project = session.get(Project, project_id)
        if project is None:
            raise NotFoundError(f"Project {project_id} not found")
        _check_ownership(session, project_id)
        scripts = []
        remaining = BACKUP_LIMIT * 3 // 4
        for script in session.exec(select(Screenplay).where(Screenplay.project_id == project_id)):
            try:
                with _local_source(script).open("rb") as handle:
                    data = handle.read(remaining + 1)
            except OSError as exc:
                raise ConflictError(f"Could not read screenplay {script.id}.") from exc
            remaining -= len(data)
            if remaining < 0:
                raise InvalidDataError("Project backup exceeds 64 MiB.")
            scripts.append({
                **script.model_dump(mode="json", exclude={"source_path", "project_id"}),
                "source": base64.b64encode(data).decode("ascii"),
            })
        scenes = select(Scene).where(Scene.project_id == project_id).order_by(Scene.id)
        shots = select(Shot).join(Scene, Scene.id == Shot.scene_id).where(
            Scene.project_id == project_id
        ).order_by(Shot.id)
        constraints = select(ProductionConstraints).where(
            ProductionConstraints.project_id == project_id
        )
        assets = _project_assets(session, project_id)
        rows = {
            "project": {"name": project.name, "description": project.description},
            "screenplays": scripts,
            "scenes": [
                row.model_dump(mode="json", exclude={"project_id"}) for row in session.exec(scenes)
            ],
            "shots": [
                row.model_dump(mode="json", exclude=set() if assets else {"id"})
                for row in session.exec(shots)
            ],
            "constraints": [
                row.model_dump(mode="json", exclude={"id", "project_id"})
                for row in session.exec(constraints)
            ],
        }
        entries, links = _bible_backup_rows(session, project_id)
        document: ProjectBackupDocument
        if assets:
            asset_rows = []
            for asset in assets:
                remaining -= asset.byte_size
                if remaining < 0:
                    raise InvalidDataError("Project backup exceeds 64 MiB.")
                asset_rows.append(AssetBackup(
                    id=asset.id, name=asset.name, filename=asset.filename,
                    media_type=asset.media_type, byte_size=asset.byte_size,
                    created_at=asset.created_at,
                    source=base64.b64encode(read_asset_file(asset)).decode("ascii"),
                ))
            document = ProjectBackupV4(
                version=4, bible_entries=entries, scene_elements=links, assets=asset_rows,
                asset_links=[
                    AssetLinkBackup(
                        asset_id=link.asset_id, target_kind=link.target_kind, target_id=link.target_id,
                    )
                    for link in _project_asset_links(session, project_id)
                ],
                **rows,
            )
        elif not entries:
            document = ProjectBackup(version=1, **rows)
        elif any(row.status == "approved" for row in entries) or any(
            row.approved_entry_version is not None for row in links
        ):
            document = ProjectBackupV3(version=3, bible_entries=entries, scene_elements=links, **rows)
        else:
            document = ProjectBackupV2(
                version=2,
                bible_entries=[row.model_dump() for row in entries],
                scene_elements=[row.model_dump(exclude={"approved_entry_version"}) for row in links],
                **rows,
            )
        backup = document.model_dump_json().encode()
        if len(backup) > BACKUP_LIMIT:
            raise InvalidDataError("Project backup exceeds 64 MiB.")
        return backup


def _backup_id(row: dict, key: str = "id") -> int:
    value = row[key]
    if type(value) is not int or value < 1:
        raise ValueError("Invalid backup reference")
    return value


def _validate_bible_references(backup: ProjectBackupV2 | ProjectBackupV3 | ProjectBackupV4) -> None:
    entries = {row.id: row for row in backup.bible_entries}
    if len(entries) != len(backup.bible_entries):
        raise ValueError("Duplicate Film Bible entry reference")
    scenes = {_backup_id(row): row for row in backup.scenes}
    if len(scenes) != len(backup.scenes):
        raise ValueError("Duplicate scene reference")
    screenplay_ids = {_backup_id(row) for row in backup.screenplays}
    if len(screenplay_ids) != len(backup.screenplays):
        raise ValueError("Duplicate screenplay reference")
    link_ids: set[int] = set()
    pairs: set[tuple[int, int]] = set()
    for row in backup.scene_elements:
        pair = (row.scene_id, row.entry_id)
        if row.id in link_ids or pair in pairs:
            raise ValueError("Duplicate scene element reference")
        if row.scene_id not in scenes or row.entry_id not in entries:
            raise ValueError("Invalid scene element reference")
        if (
            isinstance(row, SceneElementBackupV3)
            and row.approved_entry_version is not None
            and row.approved_entry_version > entries[row.entry_id].version
        ):
            raise ValueError("Invalid approved Film Bible entry version")
        if _backup_id(scenes[row.scene_id], "screenplay_id") not in screenplay_ids:
            raise ValueError("Invalid screenplay reference")
        link_ids.add(row.id)
        pairs.add(pair)


def _validate_asset_references(backup: ProjectBackupV4) -> None:
    assets = {asset.id for asset in backup.assets}
    shots = {_backup_id(shot) for shot in backup.shots}
    if len(assets) != len(backup.assets) or len(shots) != len(backup.shots):
        raise ValueError("Duplicate asset or shot reference.")
    bible_entries = {entry.id for entry in backup.bible_entries}
    uses = set()
    for link in backup.asset_links:
        use = (link.asset_id, link.target_kind, link.target_id)
        targets = bible_entries if link.target_kind == "bible_entry" else shots
        if use in uses or link.asset_id not in assets or link.target_id not in targets:
            raise ValueError("Invalid asset link reference.")
        uses.add(use)


def restore_backup(backup: ProjectBackupDocument, session: Session) -> Project:
    paths: list[Path] = []
    asset_paths: list[Path] = []
    try:
        if isinstance(backup, (ProjectBackupV2, ProjectBackupV3, ProjectBackupV4)):
            _validate_bible_references(backup)
        if isinstance(backup, ProjectBackupV4):
            _validate_asset_references(backup)
        with session.begin():
            session.connection().exec_driver_sql("BEGIN IMMEDIATE")
            copy = Project(
                name=_copy_name(session, backup.project.name), description=backup.project.description
            )
            session.add(copy)
            session.flush()
            script_ids: dict[int, int] = {}
            for row in backup.screenplays:
                old_id = _backup_id(row)
                if old_id in script_ids:
                    raise ValueError("Duplicate screenplay reference")
                script = Screenplay.model_validate({
                    **row, "id": None, "project_id": copy.id, "source_path": "",
                })
                if Path(script.filename).suffix.lower() not in {".pdf", ".docx", ".txt"}:
                    raise ValueError("Unsupported screenplay file type")
                data = base64.b64decode(row["source"], validate=True)
                path = save_source(BytesIO(data), script.filename)
                paths.append(path)
                script.source_path = str(path)
                session.add(script)
                session.flush()
                script_ids[old_id] = script.id

            scene_ids: dict[int, int] = {}
            for row in backup.scenes:
                old_id = _backup_id(row)
                if old_id in scene_ids:
                    raise ValueError("Duplicate scene reference")
                scene = Scene.model_validate({
                    **row, "id": None, "project_id": copy.id,
                    "screenplay_id": script_ids[_backup_id(row, "screenplay_id")],
                })
                session.add(scene)
                session.flush()
                scene_ids[old_id] = scene.id

            shots: dict[int, Shot] = {}
            for row in backup.shots:
                shot = Shot.model_validate({
                    **row, "id": None, "scene_id": scene_ids[_backup_id(row, "scene_id")],
                })
                ShotType(shot.shot_type)
                CameraAngle(shot.camera_angle)
                CameraMovement(shot.camera_movement)
                ShotStatus(shot.status)
                session.add(shot)
                if isinstance(backup, ProjectBackupV4):
                    shots[_backup_id(row)] = shot
            for row in backup.constraints:
                scene_id = None if row["scene_id"] is None else scene_ids[_backup_id(row, "scene_id")]
                session.add(ProductionConstraints.model_validate({
                    **row, "id": None, "project_id": copy.id, "scene_id": scene_id,
                }))
            if isinstance(backup, (ProjectBackupV2, ProjectBackupV3, ProjectBackupV4)):
                entry_ids = _insert_bible_rows(
                    session, copy.id, scene_ids, backup.bible_entries, backup.scene_elements
                )
            if isinstance(backup, ProjectBackupV4):
                session.flush()
                asset_ids = {}
                for asset in backup.assets:
                    data = base64.b64decode(asset.source, validate=True)
                    asset_ids[asset.id] = _insert_asset(session, copy.id, asset, data, asset_paths)
                shot_ids = {old_id: shot.id for old_id, shot in shots.items()}
                for link in backup.asset_links:
                    _insert_asset_link(session, link, asset_ids, entry_ids, shot_ids)
    except Exception as exc:
        for path in asset_paths:
            cleanup_asset_file(path)
        for path in paths:
            try:
                path.unlink(missing_ok=True)
            except OSError:
                logger.warning("Could not remove an incomplete restored upload.")
        if isinstance(exc, (ValueError, TypeError, KeyError, IntegrityError, OverflowError)):
            raise InvalidDataError("The backup contains invalid project data.") from exc
        if isinstance(exc, OSError):
            raise ConflictError("Could not save a restored screenplay file.") from exc
        raise
    session.refresh(copy)
    return copy


def _check_ownership(session: Session, project_id: int) -> None:
    """Check both directions, including rows pointing at a missing parent."""
    scenes = session.exec(
        select(Scene.id, Scene.screenplay_id)
        .outerjoin(Screenplay, Screenplay.id == Scene.screenplay_id)
        .where(
            or_(Scene.project_id == project_id, Screenplay.project_id == project_id),
            or_(Scene.project_id != project_id, Screenplay.project_id.is_distinct_from(project_id)),
        )
    ).all()
    if scenes:
        raise ConflictError(f"Project {project_id}: conflicting (scene, screenplay) IDs {scenes}")

    row = ProductionConstraints
    constraints = session.exec(
        select(row.id, row.scene_id)
        .outerjoin(Scene, Scene.id == row.scene_id)
        .where(
            row.scene_id.is_not(None),
            or_(row.project_id == project_id, Scene.project_id == project_id),
            or_(row.project_id != project_id, Scene.project_id.is_distinct_from(project_id)),
        )
    ).all()
    if constraints:
        raise ConflictError(
            f"Project {project_id}: conflicting (constraint, scene) IDs {constraints}"
        )

    links = session.exec(
        select(SceneElement.id, SceneElement.scene_id, SceneElement.entry_id)
        .outerjoin(Scene, Scene.id == SceneElement.scene_id)
        .outerjoin(Screenplay, Screenplay.id == Scene.screenplay_id)
        .outerjoin(FilmBibleEntry, FilmBibleEntry.id == SceneElement.entry_id)
        .where(
            or_(
                Scene.project_id == project_id,
                Screenplay.project_id == project_id,
                FilmBibleEntry.project_id == project_id,
            ),
            or_(
                Scene.project_id.is_distinct_from(project_id),
                Screenplay.project_id.is_distinct_from(project_id),
                FilmBibleEntry.project_id.is_distinct_from(project_id),
            ),
        )
    ).all()
    if links:
        raise ConflictError(f"Project {project_id}: conflicting (link, scene, entry) IDs {links}")

    target_project = case(
        (AssetLink.target_kind == "bible_entry", FilmBibleEntry.project_id),
        (AssetLink.target_kind.in_(("shot", "storyboard")), Scene.project_id),
    )
    assets = session.exec(
        select(AssetLink.id)
        .outerjoin(ProjectAsset, ProjectAsset.id == AssetLink.asset_id)
        .outerjoin(
            FilmBibleEntry,
            (AssetLink.target_kind == "bible_entry") & (FilmBibleEntry.id == AssetLink.target_id),
        )
        .outerjoin(
            Shot, AssetLink.target_kind.in_(("shot", "storyboard")) & (Shot.id == AssetLink.target_id)
        )
        .outerjoin(Scene, Scene.id == Shot.scene_id)
        .where(
            or_(ProjectAsset.project_id == project_id, target_project == project_id),
            or_(
                ProjectAsset.project_id.is_distinct_from(project_id),
                target_project.is_distinct_from(project_id),
            ),
        )
    ).all()
    if assets:
        raise ConflictError(f"Project {project_id}: conflicting asset link IDs {assets}")


def _sources(session: Session, project_id: int) -> set[Path]:
    """Compare normalized paths without loading screenplay contents or following uploads."""
    root = settings.UPLOAD_DIR.resolve()
    sources = {}
    for source_id, name in session.exec(
        select(Screenplay.id, Screenplay.source_path).where(Screenplay.project_id == project_id)
    ):
        path = Path(name)
        try:
            if path.parent.resolve() == root and not path.is_symlink() and path.is_file():
                sources[path.resolve()] = source_id
        except (OSError, RuntimeError, ValueError):
            continue  # Skip unresolvable paths rather than guessing which file to delete.
    if sources:
        others = select(Screenplay.id, Screenplay.source_path).where(
            Screenplay.project_id != project_id
        )
        for other_id, name in session.exec(others.execution_options(yield_per=100)):
            try:
                owner = sources.get(Path(name).resolve())
            except (OSError, RuntimeError, ValueError):
                continue
            if owner is not None:
                raise ConflictError(f"Shared upload for screenplay IDs {owner} and {other_id}")
    return set(sources)


def delete_project(project_id: int, session: Session) -> bool:
    """Check ownership and remove children before parents under a single writer lock."""
    try:
        session.connection().exec_driver_sql("BEGIN IMMEDIATE")
        if session.get(Project, project_id) is None:
            raise NotFoundError(f"Project {project_id} not found")
        _check_ownership(session, project_id)
        sources = _sources(session, project_id)
        assets = _project_assets(session, project_id)
        managed_paths = []
        for asset in assets:
            try:
                managed_paths.append(asset_path(asset.storage_name))
            except ConflictError:
                logger.warning("Skipped cleanup for an unsafe project asset path.")

        scene_ids = select(Scene.id).where(Scene.project_id == project_id)
        screenplay_ids = select(Screenplay.id).where(Screenplay.project_id == project_id)
        asset_ids = select(ProjectAsset.id).where(ProjectAsset.project_id == project_id)
        for model, condition in (
            (AssetLink, AssetLink.asset_id.in_(asset_ids)),
            (ProjectAsset, ProjectAsset.project_id == project_id),
            (SceneElement, SceneElement.scene_id.in_(scene_ids)),
            (AlternateShotPlan, AlternateShotPlan.scene_id.in_(scene_ids)),
            (ProductionSchedule, ProductionSchedule.screenplay_id.in_(screenplay_ids)),
            (FilmBibleEntry, FilmBibleEntry.project_id == project_id),
            (ProductionConstraints, ProductionConstraints.project_id == project_id),
            (Shot, Shot.scene_id.in_(scene_ids)),
            (Scene, Scene.project_id == project_id),
            (Screenplay, Screenplay.project_id == project_id),
            (Project, Project.id == project_id),
        ):
            session.execute(
                delete(model).where(condition).execution_options(synchronize_session=False)
            )
        session.commit()
    except Exception:
        session.rollback()
        raise

    for path in sources:
        try:
            path.unlink(missing_ok=True)
        except OSError:
            pass  # Database deletion succeeded. File cleanup is best effort.
    for path in managed_paths:
        cleanup_asset_file(path)
    return True
