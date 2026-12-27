"""Resolve the first visit to each interior and exterior in screenplay order."""

import hashlib
import json
import re
import unicodedata
from dataclasses import dataclass

from sqlmodel import Session, select

from oneshot.db_models import Scene
from oneshot.schemas import LocationUpdate
from oneshot.services.errors import InvalidDataError, NotFoundError

_PREFIX = re.compile(r"^(?P<setting>INT|EXT)\.?\s+(?![/]|-\s*(?:EXT|INT)\b)", re.IGNORECASE)
_MIXED = re.compile(r"^(?:INT\.?|EXT\.?|I\.?|E\.?)\s*[/–—-]\s*(?:INT|EXT|I|E)\b", re.IGNORECASE)
_SEPARATOR = re.compile(r"\s+[-–—]\s+")
_TIME = re.compile(
    r"(?:EARLY |LATE )?(?:DAY|NIGHT|DAWN|DUSK|MORNING|NOON|AFTERNOON|EVENING|"
    r"MIDNIGHT|CONTINUOUS|LATER|MOMENTS LATER|SUNRISE|SUNSET)",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class LocationInfo:
    main_location: str
    setting: str | None
    requires_establishing: bool
    unresolved: bool
    version: str

    def fields(self) -> dict:
        return {
            "main_location": self.main_location,
            "setting": self.setting,
            "requires_establishing": self.requires_establishing,
            "location_unresolved": self.unresolved,
        }


def _key(name: str) -> str:
    text = unicodedata.normalize("NFKC", name).casefold()
    return " ".join(re.findall(r"[^\W_]+", text.replace("’", "").replace("'", "")))


def location_identity(scene) -> tuple[str | None, str]:
    """Resolve one scene's setting and main location, honoring corrections."""
    if scene.main_location_override is not None:
        return scene.setting_override, scene.main_location_override
    heading = scene.heading.strip()
    match = _PREFIX.match(heading)
    if not match or _MIXED.match(heading):
        return None, scene.location.strip()
    parts = _SEPARATOR.split(heading[match.end() :])
    if len(parts) > 1 and _TIME.fullmatch(parts[-1]):
        parts.pop()
    return match["setting"].upper(), " ".join(parts[0].split())


def ordered_map(scenes) -> dict[int, LocationInfo]:
    """Input rows must belong to one screenplay. Include prior visits in the version."""
    seen = set()
    result = {}
    history = hashlib.sha256()
    for scene in sorted(scenes, key=lambda s: (s.scene_number, s.id)):
        setting, name = location_identity(scene)
        key = (setting, _key(name))
        unresolved = setting not in ("INT", "EXT") or not key[1]
        history.update(json.dumps([scene.id, scene.scene_number, setting, name]).encode())
        result[scene.id] = LocationInfo(
            name, setting, not unresolved and key not in seen, unresolved, history.hexdigest()
        )
        if not unresolved:
            seen.add(key)
    return result


def for_screenplay(session: Session, screenplay_id: int) -> dict[int, LocationInfo]:
    rows = session.exec(
        select(
            Scene.id,
            Scene.scene_number,
            Scene.heading,
            Scene.location,
            Scene.main_location_override,
            Scene.setting_override,
        )
        .where(Scene.screenplay_id == screenplay_id)
        .order_by(Scene.scene_number, Scene.id)
    )
    return ordered_map(rows)


def resolve(session: Session, scene: Scene) -> LocationInfo:
    info = for_screenplay(session, scene.screenplay_id).get(scene.id)
    if info is None:
        raise NotFoundError("Scene not found")
    return info


def correct(session: Session, scene_id: int, update: LocationUpdate) -> Scene:
    try:
        session.connection().exec_driver_sql("BEGIN IMMEDIATE")
        scene = session.get(Scene, scene_id, populate_existing=True)
        if scene is None:
            raise NotFoundError("Scene not found")
        if update.main_location is not None and not _key(update.main_location):
            raise InvalidDataError("Enter a main location")
        scene.main_location_override = update.main_location
        scene.setting_override = update.setting
        session.add(scene)
        session.commit()
        return scene
    except Exception:
        session.rollback()
        raise
