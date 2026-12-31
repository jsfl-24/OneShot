"""Export service for production plans."""

import csv
import json
from datetime import datetime
from html import escape
from io import BytesIO, StringIO

import pymupdf
from sqlalchemy import func
from sqlmodel import Session, select

from oneshot.db_models import Project, Scene, Screenplay, Shot
from oneshot.schemas import CallSheetRequest
from oneshot.services.errors import InvalidDataError, NotFoundError
from oneshot.services.xlsx_export import shot_workbook

_SHOT_COLUMNS = (
    "Screenplay", "Scene", "Scene heading", "Shot", "Playback position",
    "Shot size", "Camera angle", "Lens", "Movement", "Duration (s)",
    "Establishing", "Characters", "Action", "Visual description", "Dialogue",
    "Continuity notes", "Director notes",
)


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


def _shot_cells(rows):
    for screenplay, scene, shot in rows:
        yield (
            screenplay.filename, scene.scene_number, scene.heading, shot.shot_number,
            shot.position, shot.shot_type, shot.camera_angle, shot.lens, shot.camera_movement,
            shot.duration, {True: "Yes", False: "No", None: ""}[shot.is_establishing],
            ", ".join(shot.characters or []), shot.action, shot.visual_description,
            shot.dialogue, shot.continuity_notes, shot.director_notes,
        )


def approved_shots_csv(project_id: int, session: Session) -> str:
    _, rows = _approved_shots(project_id, session)
    output = StringIO(newline="")
    writer = csv.writer(output)
    writer.writerow(_SHOT_COLUMNS)
    for cells in _shot_cells(rows):
        writer.writerow([cell if isinstance(cell, int) else _spreadsheet_text(cell) for cell in cells])
    return "\ufeff" + output.getvalue()


def approved_shots_xlsx(project_id: int, session: Session) -> bytes:
    _, rows = _approved_shots(project_id, session)
    return shot_workbook(_SHOT_COLUMNS, _shot_cells(rows))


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


def render_call_sheet(
    project: str, revision: str, day: str, scenes: dict[int, tuple[int, str]], payload: CallSheetRequest,
) -> bytes:
    def time(value: datetime) -> str:
        return value.strftime("%a %Y-%m-%d %H:%M")

    def table(rows: list[list[str]], widths: tuple[int, ...], tag: str = "td") -> str:
        return "<table>" + "".join(
            "<tr>" + "".join(
                f'<{tag} width="{width}%">{cell}</{tag}>' for cell, width in zip(row, widths, strict=True)
            ) + "</tr>" for row in rows
        ) + "</table>"

    actors = [[escape(actor.name), time(actor.time)] for actor in payload.actor_calls] or [["No actor calls", ""]]
    shooting = []
    for row in payload.scenes:
        number, heading = scenes[row.scene_id]
        where = f"<b>Scene {number} · {escape(heading)}</b><br/>{escape(row.location)}"
        if row.exterior_night:
            where += "<br/>Exterior night"
        slot = f"{time(row.start)}<br/>{time(row.end)}"
        looks = [f"{escape(actor.name)} · {escape(actor.look)}" for actor in row.cast] or [""]
        shooting.append([slot, where, looks[0]])
        shooting.extend(["", "", look] for look in looks[1:])

    paper = pymupdf.paper_rect("a4")
    frame = paper + (42, 42, -42, -42)
    css = (
        "body {font-family:sans-serif; font-size:10pt; color:#222220; margin:0;}"
        "h1 {font-size:22pt; margin:0 0 6pt;} h2 {font-size:14pt; margin:0 0 4pt;}"
        "p {margin:3pt 0;} table {width:100%; border-collapse:collapse;}"
        "td,th {text-align:left; padding:5pt; border:0.5pt solid #a0a09a; vertical-align:top;}"
        "th {background:#e8e8e4;}"
    )
    output = BytesIO()
    writer = pymupdf.DocumentWriter(output)
    device = writer.begin_page(paper)
    top = frame.y0

    def new_page():
        nonlocal device, top
        writer.end_page()
        device = writer.begin_page(paper)
        top = frame.y0

    def draw_story(story):
        nonlocal top
        more, filled = story.place(pymupdf.Rect(frame.x0, top, frame.x1, frame.y1))
        bottom = filled[3]
        if bottom <= top and more:
            raise InvalidDataError("The call sheet contains a row that cannot fit on a page.")
        story.draw(device)
        top = bottom
        return more

    try:
        intro = pymupdf.Story(html=(
            f"<h1>Call sheet · {escape(day)}</h1><p>{escape(project)} · {escape(revision)}</p>"
            f"<p>Time zone: {escape(payload.time_zone)}</p>"
            f"<p><b>Call:</b> {time(payload.call)} · <b>Wrap:</b> {time(payload.wrap)} · 12 hours</p>"
        ), user_css=css)
        while draw_story(intro):
            new_page()
        for title, headers, rows, widths in (
            ("Actor calls", ["Actor", "Call time"], actors, (55, 45)),
            ("Shooting order", ["Slot", "Scene and location", "Cast and looks"], shooting, (25, 40, 35)),
        ):
            body = pymupdf.Story(html=table(rows, widths), user_css=css)
            while True:
                if frame.y1 - top < 125:
                    new_page()
                top += 8
                header = f"<h2>{title}</h2>{table([headers], widths, 'th')}"
                draw_story(pymupdf.Story(html=header, user_css=css))
                if not draw_story(body):
                    break
                new_page()
    finally:
        writer.end_page()
        writer.close()
    return output.getvalue()
