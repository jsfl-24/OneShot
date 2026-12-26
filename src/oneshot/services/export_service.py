"""Export service for production plans."""

import csv
import json
from html import escape
from io import BytesIO, StringIO

import pymupdf
from sqlalchemy import func
from sqlmodel import Session, select

from oneshot.db_models import Project, Scene, Screenplay, Shot
from oneshot.services.errors import NotFoundError


def _spreadsheet_text(value: str | None) -> str:
    text = value or ""
    if text.lstrip().startswith(("=", "+", "-", "@")) or text.startswith(("\t", "\r", "\n")):
        return "'" + text
    return text


def _approved_shots(project_id: int, session: Session):
    project = session.get(Project, project_id)
    if project is None:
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
    return project, rows


def approved_shots_csv(project_id: int, session: Session) -> str:
    _, rows = _approved_shots(project_id, session)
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


def approved_shots_pdf(project_id: int, session: Session) -> bytes:
    project, rows = _approved_shots(project_id, session)
    sections = [f"<h1>Approved shot list</h1><p>{escape(project.name)}</p>"]
    previous_scene = None
    for screenplay, scene, shot in rows:
        if scene.id != previous_scene:
            sections.append(
                f"<h2>Scene {scene.scene_number} · {escape(scene.heading)}</h2>"
                f"<p>{escape(screenplay.filename)}</p>"
            )
            previous_scene = scene.id
        camera = f"{shot.shot_type} · {shot.camera_angle} · {shot.lens} · {shot.camera_movement}"
        establishing = " · Establishing" if shot.is_establishing else ""
        sections.append(
            f"<h3>Shot {shot.shot_number}</h3>"
            f"<p>{escape(camera)} · {shot.duration} s{establishing}</p>"
        )
        for label, value in (
            ("Characters", ", ".join(shot.characters or [])),
            ("Action", shot.action),
            ("Visual", shot.visual_description),
            ("Dialogue", shot.dialogue),
            ("Continuity", shot.continuity_notes),
            ("Director notes", shot.director_notes),
        ):
            if value:
                text = escape(value).replace("\n", "<br/>")
                sections.append(f"<p><b>{label}:</b> {text}</p>")
    if previous_scene is None:
        sections.append("<p>No approved shots.</p>")
    paper = pymupdf.paper_rect("a4")
    content = paper + (42, 42, -42, -42)
    output = BytesIO()
    writer = pymupdf.DocumentWriter(output)
    try:
        story = pymupdf.Story(
            html="".join(sections),
            user_css=(
                "body {font-family:sans-serif; font-size:10pt; color:#222220;}"
                "h1 {font-size:24pt;} h2 {font-size:15pt;} h3 {font-size:12pt;}"
                "h1,h2,h3 {margin:10pt 0 4pt;} p {margin:3pt 0;}"
            ),
        )
        story.write(writer, lambda _number, _filled: (paper, content, None))
    finally:
        writer.close()
    return output.getvalue()


def export_json(shots: list[dict], metadata: dict | None = None) -> str:
    """Export shot list as JSON."""
    output = {
        "metadata": metadata or {},
        "shots": shots,
    }
    return json.dumps(output, indent=2)
