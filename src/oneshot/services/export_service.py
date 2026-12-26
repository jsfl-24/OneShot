"""Export service for production plans."""

import csv
import json
from io import StringIO

from sqlalchemy import func
from sqlmodel import Session, select

from oneshot.db_models import Project, Scene, Screenplay, Shot
from oneshot.services.errors import NotFoundError


def _spreadsheet_text(value: str | None) -> str:
    text = value or ""
    if text.lstrip().startswith(("=", "+", "-", "@")) or text.startswith(("\t", "\r", "\n")):
        return "'" + text
    return text


def approved_shots_csv(project_id: int, session: Session) -> str:
    if session.get(Project, project_id) is None:
        raise NotFoundError(f"Project {project_id} not found")
    rows = session.exec(
        select(Screenplay, Scene, Shot)
        .join(Scene, Scene.screenplay_id == Screenplay.id)
        .join(Shot, Shot.scene_id == Scene.id)
        .where(
            Screenplay.project_id == project_id,
            Scene.project_id == project_id,
            Shot.status == "approved",
        )
        .order_by(
            Screenplay.id, func.coalesce(Scene.director_order, Scene.scene_number), Scene.id,
            Shot.position, Shot.id,
        )
    )
    output = StringIO(newline="")
    writer = csv.writer(output)
    writer.writerow([
        "Screenplay", "Scene", "Scene heading", "Shot", "Playback position",
        "Shot size", "Camera angle", "Lens", "Movement", "Duration (s)",
        "Establishing", "Characters", "Action", "Visual description", "Dialogue",
        "Continuity notes", "Director notes",
    ])
    for screenplay, scene, shot in rows:
        cells = [
            screenplay.filename, scene.scene_number, scene.heading, shot.shot_number,
            shot.position, shot.shot_type, shot.camera_angle, shot.lens, shot.camera_movement,
            shot.duration, {True: "Yes", False: "No", None: ""}[shot.is_establishing],
            ", ".join(shot.characters or []), shot.action, shot.visual_description,
            shot.dialogue, shot.continuity_notes, shot.director_notes,
        ]
        writer.writerow([cell if isinstance(cell, int) else _spreadsheet_text(cell) for cell in cells])
    return "\ufeff" + output.getvalue()


def export_json(shots: list[dict], metadata: dict | None = None) -> str:
    """Export shot list as JSON."""
    output = {
        "metadata": metadata or {},
        "shots": shots,
    }
    return json.dumps(output, indent=2)
