"""Manage project assets and their local, project-scoped references."""

import logging
import re
from io import BytesIO
from pathlib import Path
from typing import BinaryIO
from uuid import uuid4
from zipfile import BadZipFile, ZipFile

from sqlmodel import Session, select

from oneshot.config import settings
from oneshot.db_models import (
    AssetLink,
    FilmBibleEntry,
    Project,
    ProjectAsset,
    Scene,
    Screenplay,
    Shot,
)
from oneshot.schemas import AssetLinkCreate, AssetLinkRead, AssetRead
from oneshot.services.errors import ConflictError, InvalidDataError, NotFoundError

logger = logging.getLogger(__name__)
ASSET_LIMIT = 16 * 1024 * 1024
_MEDIA_TYPES = {
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".webp": "image/webp",
    ".gif": "image/gif",
    ".mp3": "audio/mpeg",
    ".wav": "audio/wav",
    ".ogg": "audio/ogg",
    ".flac": "audio/flac",
    ".pdf": "application/pdf",
    ".txt": "text/plain",
    ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
}
_SIGNATURES = {
    "image/png": (b"\x89PNG\r\n\x1a\n",),
    "image/jpeg": (b"\xff\xd8\xff",),
    "image/gif": (b"GIF87a", b"GIF89a"),
    "audio/ogg": (b"OggS",),
    "audio/flac": (b"fLaC",),
    "application/pdf": (b"%PDF-",),
}


class AssetTooLarge(InvalidDataError):
    """The upload would exceed the managed per-file limit."""


def _filename(name: str | None) -> str:
    name = (name or "").replace("\\", "/").rsplit("/", 1)[-1].strip()
    if not name or len(name) > 200 or any(ord(char) < 32 for char in name):
        raise InvalidDataError("Choose an asset file with a valid name.")
    return name


def _matches_header(media_type: str, data: bytes) -> bool:
    if media_type in _SIGNATURES:
        return data.startswith(_SIGNATURES[media_type])
    if media_type == "image/webp":
        return data.startswith(b"RIFF") and data[8:12] == b"WEBP"
    if media_type == "audio/wav":
        return data.startswith(b"RIFF") and data[8:12] == b"WAVE"
    if media_type == "audio/mpeg":
        return data.startswith(b"ID3") or (
            len(data) > 2 and data[0] == 255 and data[1] & 0xE0 == 0xE0
        )
    if media_type == _MEDIA_TYPES[".docx"]:
        return data.startswith(b"PK\x03\x04")
    return media_type == "text/plain" and b"\x00" not in data


def _media_type(filename: str, data: bytes) -> str:
    media_type = _MEDIA_TYPES.get(Path(filename).suffix.lower())
    if media_type is None:
        raise InvalidDataError(
            "Choose a PNG, JPEG, WebP, GIF, MP3, WAV, OGG, FLAC, PDF, TXT or DOCX file."
        )
    if not data:
        raise InvalidDataError("Asset files must contain data.")
    valid = _matches_header(media_type, data)
    if valid and media_type == "text/plain":
        try:
            data.decode("utf-8")
        except UnicodeDecodeError:
            valid = False
    elif valid and media_type == _MEDIA_TYPES[".docx"]:
        try:
            with ZipFile(BytesIO(data)) as archive:
                valid = {"[Content_Types].xml", "word/document.xml"}.issubset(archive.namelist())
        except BadZipFile:
            valid = False
    if not valid:
        raise InvalidDataError("The asset contents do not match the file type.")
    return media_type


def asset_path(storage_name: str) -> Path:
    """Resolve a managed file name without following an asset symlink or junction."""
    root = settings.UPLOAD_DIR.resolve() / "assets"
    path = root / storage_name
    if (
        re.fullmatch(r"[0-9a-f]{32}\.[a-z0-9]+", storage_name) is None
        or path.suffix not in _MEDIA_TYPES
        or root.resolve() != root
        or path.resolve() != path
        or path.is_symlink()
    ):
        raise ConflictError("The asset file has an unsafe local path.")
    return path


def _available(asset: ProjectAsset) -> bool:
    try:
        path = asset_path(asset.storage_name)
        if not path.is_file() or path.stat().st_size != asset.byte_size:
            return False
        with path.open("rb") as file:
            return _matches_header(asset.media_type, file.read(12))
    except (ConflictError, OSError, RuntimeError):
        return False


def read_asset_file(asset: ProjectAsset) -> bytes:
    """Read verified bytes for preview, copying, or backup."""
    try:
        with asset_path(asset.storage_name).open("rb") as file:
            data = file.read(ASSET_LIMIT + 1)
        if (
            len(data) <= ASSET_LIMIT
            and len(data) == asset.byte_size
            and _media_type(asset.filename, data) == asset.media_type
        ):
            return data
    except (InvalidDataError, OSError, RuntimeError):
        pass
    raise ConflictError("The asset file is unavailable. Relink it from the asset library.")


def store_asset_file(stream: BinaryIO, filename: str) -> tuple[Path, str, int]:
    """Write a bounded, validated file under a fresh managed name."""
    try:
        data = stream.read(ASSET_LIMIT + 1)
    except OSError as exc:
        raise InvalidDataError("Could not read the asset upload.") from exc
    if len(data) > ASSET_LIMIT:
        raise AssetTooLarge("Asset files must be at most 16 MiB.")
    filename = _filename(filename)
    media_type = _media_type(filename, data)
    path = asset_path(uuid4().hex + Path(filename).suffix.lower())
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        file = path.open("xb")
    except OSError as exc:
        raise ConflictError("Could not create the local asset file.") from exc
    try:
        with file:
            file.write(data)
    except OSError as exc:
        cleanup_asset_file(path)
        raise ConflictError("Could not save the local asset file.") from exc
    return path, media_type, len(data)


def cleanup_asset_file(path: Path) -> None:
    """Remove only matching, managed files."""
    try:
        if path == asset_path(path.name):
            path.unlink(missing_ok=True)
    except (ConflictError, OSError, RuntimeError):
        logger.warning("Could not remove a managed asset file.")


def _project(session: Session, project_id: int) -> None:
    if session.get(Project, project_id) is None:
        raise NotFoundError("Project not found.")


def _asset(session: Session, project_id: int, asset_id: int) -> ProjectAsset:
    asset = session.get(ProjectAsset, asset_id)
    if asset is None or asset.project_id != project_id:
        raise NotFoundError("Asset not found in this project.")
    return asset


def _target_label(
    session: Session, project_id: int, kind: str, target_id: int, *, new: bool = False,
    draft_only: bool = False,
) -> str:
    if draft_only and kind != "shot":
        raise ConflictError("Only draft shot references can be changed in Shot Planning.")
    if kind == "bible_entry":
        entry = session.get(FilmBibleEntry, target_id)
        if entry is not None and entry.project_id == project_id:
            return entry.name
    elif kind in ("shot", "storyboard"):
        row = session.exec(
            select(Shot, Scene.scene_number)
            .join(Scene, Scene.id == Shot.scene_id)
            .join(Screenplay, Screenplay.id == Scene.screenplay_id)
            .where(
                Shot.id == target_id, Scene.project_id == project_id,
                Screenplay.project_id == project_id,
            )
        ).first()
        if row is not None:
            shot, scene_number = row
            if draft_only and shot.status == "approved":
                raise ConflictError("Approved shot references are read-only in Shot Planning.")
            if new and kind == "storyboard" and shot.status != "approved":
                raise ConflictError("Approve the shot before linking a storyboard reference.")
            return f"Scene {scene_number} · Shot {shot.shot_number}"
    raise NotFoundError("The link target was not found in this project.")


def _link_read(link: AssetLink, label: str) -> AssetLinkRead:
    return AssetLinkRead(
        id=link.id, target_kind=link.target_kind, target_id=link.target_id, label=label,
    )


def _asset_read(asset: ProjectAsset, links: list[AssetLinkRead]) -> AssetRead:
    return AssetRead(
        id=asset.id, project_id=asset.project_id, name=asset.name, filename=asset.filename,
        media_type=asset.media_type, byte_size=asset.byte_size, missing=not _available(asset),
        links=links,
    )


def _detail(session: Session, asset: ProjectAsset) -> AssetRead:
    links = session.exec(
        select(AssetLink).where(AssetLink.asset_id == asset.id).order_by(AssetLink.id)
    )
    return _asset_read(asset, [
        _link_read(link, _target_label(session, asset.project_id, link.target_kind, link.target_id))
        for link in links
    ])


def _catalogue(session: Session, project_id: int) -> list[AssetRead]:
    _project(session, project_id)
    assets = session.exec(
        select(ProjectAsset).where(ProjectAsset.project_id == project_id).order_by(ProjectAsset.id)
    ).all()
    usages: dict[int, list[AssetLinkRead]] = {asset.id: [] for asset in assets}
    labels: dict[tuple[str, int], str] = {}
    for link in session.exec(
        select(AssetLink).join(ProjectAsset, ProjectAsset.id == AssetLink.asset_id)
        .where(ProjectAsset.project_id == project_id).order_by(AssetLink.id)
    ):
        key = (link.target_kind, link.target_id)
        if key not in labels:
            labels[key] = _target_label(session, project_id, *key)
        if link.asset_id in usages:
            usages[link.asset_id].append(_link_read(link, labels[key]))
    return [_asset_read(asset, usages[asset.id]) for asset in assets]


def list_assets(session: Session, project_id: int) -> list[AssetRead]:
    with session.begin():
        session.connection().exec_driver_sql("BEGIN")
        return _catalogue(session, project_id)


def get_asset(session: Session, project_id: int, asset_id: int) -> AssetRead:
    with session.begin():
        session.connection().exec_driver_sql("BEGIN")
        _project(session, project_id)
        return _detail(session, _asset(session, project_id, asset_id))


def asset_content(session: Session, project_id: int, asset_id: int) -> tuple[str, str, bytes]:
    with session.begin():
        session.connection().exec_driver_sql("BEGIN")
        _project(session, project_id)
        asset = _asset(session, project_id, asset_id)
        return asset.filename, asset.media_type, read_asset_file(asset)


def import_asset(
    session: Session, project_id: int, filename: str | None, stream: BinaryIO,
) -> AssetRead:
    filename = _filename(filename)
    path, media_type, byte_size = store_asset_file(stream, filename)
    try:
        with session.begin():
            session.connection().exec_driver_sql("BEGIN IMMEDIATE")
            _project(session, project_id)
            asset = ProjectAsset(
                project_id=project_id, name=Path(filename).stem.strip(), filename=filename,
                media_type=media_type, byte_size=byte_size, storage_name=path.name,
            )
            session.add(asset)
            session.flush()
            return _asset_read(asset, [])
    except Exception:
        cleanup_asset_file(path)
        raise


def rename_asset(session: Session, project_id: int, asset_id: int, name: str) -> AssetRead:
    with session.begin():
        session.connection().exec_driver_sql("BEGIN IMMEDIATE")
        _project(session, project_id)
        asset = _asset(session, project_id, asset_id)
        asset.name = name
        return _detail(session, asset)


def relink_asset(
    session: Session, project_id: int, asset_id: int, filename: str | None, stream: BinaryIO,
) -> AssetRead:
    filename = _filename(filename)
    path, media_type, byte_size = store_asset_file(stream, filename)
    old_path = None
    try:
        with session.begin():
            session.connection().exec_driver_sql("BEGIN IMMEDIATE")
            _project(session, project_id)
            asset = _asset(session, project_id, asset_id)
            try:
                read_asset_file(asset)
            except ConflictError:
                pass
            else:
                raise ConflictError("Relinking is available when an asset file is missing.")
            if asset.media_type != media_type:
                raise InvalidDataError("Choose a replacement of the same media type.")
            try:
                old_path = asset_path(asset.storage_name)
            except (ConflictError, OSError, RuntimeError):
                pass
            asset.filename = filename
            asset.storage_name = path.name
            asset.byte_size = byte_size
            result = _detail(session, asset)
    except Exception:
        cleanup_asset_file(path)
        raise
    if old_path is not None:
        cleanup_asset_file(old_path)
    return result


def link_asset(
    session: Session, project_id: int, asset_id: int, payload: AssetLinkCreate, *, draft_only: bool = False,
) -> AssetRead:
    with session.begin():
        session.connection().exec_driver_sql("BEGIN IMMEDIATE")
        _project(session, project_id)
        asset = _asset(session, project_id, asset_id)
        existing = session.exec(select(AssetLink).where(
            AssetLink.asset_id == asset_id, AssetLink.target_kind == payload.target_kind,
            AssetLink.target_id == payload.target_id,
        )).first()
        if existing is None or draft_only:
            _target_label(
                session, project_id, payload.target_kind, payload.target_id, new=True, draft_only=draft_only,
            )
        if existing is None:
            if payload.target_kind == "storyboard" and not asset.media_type.startswith("image/"):
                raise InvalidDataError("Choose an image for the storyboard frame.")
            session.add(AssetLink(asset_id=asset_id, **payload.model_dump()))
        return _detail(session, asset)


def unlink_asset(
    session: Session, project_id: int, asset_id: int, link_id: int, *, draft_only: bool = False,
) -> None:
    with session.begin():
        session.connection().exec_driver_sql("BEGIN IMMEDIATE")
        _project(session, project_id)
        _asset(session, project_id, asset_id)
        link = session.get(AssetLink, link_id)
        if link is None or link.asset_id != asset_id:
            raise NotFoundError("Link not found on this asset.")
        if draft_only:
            _target_label(session, project_id, link.target_kind, link.target_id, draft_only=True)
        session.delete(link)


def delete_asset(session: Session, project_id: int, asset_id: int) -> None:
    with session.begin():
        session.connection().exec_driver_sql("BEGIN IMMEDIATE")
        _project(session, project_id)
        asset = _asset(session, project_id, asset_id)
        if session.exec(select(AssetLink.id).where(AssetLink.asset_id == asset_id)).first() is not None:
            raise ConflictError("Remove the asset's links before deleting it.")
        storage_name = asset.storage_name
        session.delete(asset)
    try:
        cleanup_asset_file(asset_path(storage_name))
    except (ConflictError, OSError, RuntimeError):
        logger.warning("Could not clean up the file for asset %s.", asset_id)
