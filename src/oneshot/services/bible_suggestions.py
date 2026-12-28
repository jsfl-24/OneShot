"""Build transient Breakdown suggestions for a selected scene."""

import re

import httpx
from sqlmodel import Session

from oneshot.ai.bible_suggestions import extract_elements, validated_quantity
from oneshot.db_models import Scene
from oneshot.schemas import BibleSuggestion, BibleSuggestions
from oneshot.services.bible_service import (
    StaleBreakdownSuggestion,
    _get_project,
    _get_scene,
    suggestion_snapshot,
)
from oneshot.services.locations import location_identity


class SuggestionGenerationError(RuntimeError):
    """The local model did not return usable production suggestions."""


def _quote(name: str, text: str) -> str | None:
    match = re.search(rf"(?<!\w){re.escape(name)}(?!\w)", text, re.IGNORECASE)
    return match.group() if match else None


def _known_elements(scene: Scene) -> list[BibleSuggestion]:
    candidates = []
    for name in scene.characters if scene.analyzed else []:
        name = name.strip()
        if not name or len(name) > 200:
            continue
        evidence = _quote(name, scene.raw_text)
        candidates.append(BibleSuggestion(
            category="character", name=name, quantity=None, evidence=evidence,
            source_kind="analysis", inferred=evidence is None,
        ))

    setting, location = location_identity(scene)
    location = location.strip()
    if setting in {"INT", "EXT"} and 0 < len(location) <= 200:
        evidence = _quote(location, scene.heading)
        candidates.append(BibleSuggestion(
            category="location", name=location, quantity=None, evidence=evidence,
            source_kind="analysis", inferred=False,
        ))
    return candidates


async def suggest_scene_elements(
    session: Session, project_id: int, scene_id: int,
) -> BibleSuggestions:
    with session.begin():
        _get_project(session, project_id)
        scene = _get_scene(session, project_id, scene_id)
        source_snapshot = suggestion_snapshot(scene)
        candidates = _known_elements(scene)
        heading, text = scene.heading, scene.raw_text

    try:
        extracted = await extract_elements(heading, text)
    except httpx.TimeoutException as exc:
        raise SuggestionGenerationError("The local model timed out. Try again.") from exc
    except httpx.HTTPError as exc:
        raise SuggestionGenerationError("The local model is unavailable. Try again.") from exc
    except (httpx.InvalidURL, ValueError) as exc:
        raise SuggestionGenerationError(
            "The local model could not return valid Breakdown suggestions. Try again."
        ) from exc

    with session.begin():
        _get_project(session, project_id)
        scene = _get_scene(session, project_id, scene_id)
        if suggestion_snapshot(scene) != source_snapshot:
            raise StaleBreakdownSuggestion()

    for item in extracted.candidates:
        if item.evidence not in heading and item.evidence not in text:
            raise SuggestionGenerationError(
                "The local model quoted evidence missing from this scene. Try again."
            )
        candidates.append(BibleSuggestion(
            category=item.category,
            name=item.name,
            quantity=validated_quantity(item.quantity, item.evidence, name=item.name),
            evidence=item.evidence,
            source_kind="screenplay",
            inferred=item.inferred,
        ))

    unique = {}
    for candidate in candidates:
        key = (candidate.category, " ".join(candidate.name.casefold().split()))
        unique.setdefault(key, candidate)
    return BibleSuggestions(source_snapshot=source_snapshot, candidates=list(unique.values()))
