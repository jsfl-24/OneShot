from __future__ import annotations

import json
import logging
from typing import Any

from qdrant_client import models
from sqlmodel import Session

from oneshot.config import settings
from oneshot.db_models import Scene, Screenplay
from oneshot.rag.embeddings import embed_text
from oneshot.rag.knowledge import KnowledgeCategory, KnowledgeChunk
from oneshot.rag.store import open_store
from oneshot.schemas import CameraMovement

logger = logging.getLogger(__name__)

__all__ = ["RetrievalError", "retrieve_knowledge"]


class RetrievalError(RuntimeError):
    """Raised when cinematic knowledge retrieval fails."""


def build_query_text(
    screenplay: Screenplay, scene: Scene, constraints: dict[str, Any],
    *, context: dict | None = None,
) -> str:
    """Concatenate screenplay and scene context into a retrieval query string."""
    limits = {
        name: constraints[name]
        for name in ("available_lenses", "camera_movement_allowed",
                     "high_angle_possible", "low_angle_possible", "additional_notes")
        if constraints.get(name) is not None
    }
    parts = [f"Director limits: {json.dumps(limits, ensure_ascii=False)}"] if limits else []
    if context:
        parts.insert(0, f"Setting: {context['setting']} {context['main_location']}")
        if context["requires_establishing"]:
            parts.insert(0, "Establishing shot: wide framing, environment and spatial geography")
    if screenplay.genre:
        parts.append(f"Genre: {screenplay.genre}")
    if screenplay.story_abstract:
        parts.append(f"Story: {screenplay.story_abstract}")

    parts.append(f"Scene Heading: {scene.heading}")
    if scene.narrative_context:
        parts.append(f"Context: {scene.narrative_context}")

    # Add relevant constraints to the query
    if constraints.get("location_constraints"):
        parts.append(f"Location Constraints: {constraints['location_constraints']}")
    if constraints.get("equipment_constraints"):
        parts.append(f"Equipment: {constraints['equipment_constraints']}")
    if constraints.get("director_preferences"):
        parts.append(f"Preferences: {constraints['director_preferences']}")

    query = ". ".join(parts)
    return query[: settings.RAG_QUERY_MAX_LENGTH]


async def retrieve_knowledge(
    scene_id: int, session: Session, constraints: dict[str, Any] | None = None,
    *, context: dict | None = None,
) -> list[KnowledgeChunk]:
    """Retrieve cinematic knowledge chunks relevant to a scene and its constraints.

    Retrieval is mandatory for shot generation: any failure raises
    :class:`RetrievalError` instead of degrading to a knowledge-free prompt.
    """
    # Imported lazily: the shot service imports this module, so a top-level
    # import of the services would create an import cycle.
    from oneshot.services import scene_service, screenplay_service, shot_service

    scene = scene_service.get_scene(scene_id, session)
    if scene is None:
        raise RetrievalError(f"Scene {scene_id} not found")

    screenplay = screenplay_service.get_screenplay(scene.screenplay_id, session)
    if screenplay is None:
        raise RetrievalError(f"Screenplay {scene.screenplay_id} not found")

    if constraints is None:
        constraints = shot_service.effective_constraints(session, scene.project_id, scene.id)

    query_text = build_query_text(screenplay, scene, constraints, context=context)

    try:
        vector = await embed_text(query_text)
    except Exception as exc:
        raise RetrievalError(f"Could not embed retrieval query: {exc}") from exc

    # Constraint-aware metadata filter: when only static camera work is allowed,
    # movement knowledge is not actionable for this scene.
    must_not = []
    movements = constraints.get("camera_movement_allowed")
    if isinstance(movements, list):
        move_values = [getattr(movement, "value", movement) for movement in movements]
        if move_values == [CameraMovement.STATIC.value]:
            must_not.append(
                models.FieldCondition(
                    key="category",
                    match=models.MatchValue(value=KnowledgeCategory.MOVEMENT.value),
                )
            )

    query_filter = models.Filter(must_not=must_not) if must_not else None

    try:
        store = open_store()
        try:
            payloads = store.search(
                vector, limit=settings.RAG_RETRIEVAL_TOP_K, query_filter=query_filter
            )
        finally:
            store.close()
    except Exception as exc:
        raise RetrievalError(f"Knowledge store search failed: {exc}") from exc

    try:
        return [KnowledgeChunk(**payload) for payload in payloads]
    except Exception as exc:
        raise RetrievalError(
            f"Stored knowledge payload failed validation: {exc}"
        ) from exc
