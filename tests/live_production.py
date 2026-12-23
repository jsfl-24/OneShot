"""Opt-in local check. Run from the repository root with both LiteRT services up."""

import asyncio
import shutil
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter
from urllib.parse import urlsplit

from sqlmodel import Session, SQLModel, create_engine

from oneshot.config import settings
from oneshot.db_models import Project, Scene, Screenplay
from oneshot.schemas import ProductionConstraints
from oneshot.services import shot_service
from oneshot.services.locations import for_screenplay

SCENES = [
    ("EXT. STATION - DAY", "A train pulls up beside the deserted station."),
    ("INT. STATION - HALL - DAY", "The clock above the ticket counter strikes noon."),
    ("EXT. STATION - NIGHT", "The train disappears beyond the platform."),
]


async def evaluate(db):
    db.add(Project(id=1, name="Synthetic"))
    db.add(
        Screenplay(
            id=1, project_id=1, filename="test.txt", format="txt", source_path="", extracted_text=""
        )
    )
    for number, (heading, action) in enumerate(SCENES, 1):
        db.add(
            Scene(
                id=number,
                scene_number=number,
                screenplay_id=1,
                project_id=1,
                heading=heading,
                location="STATION",
                raw_text=action,
                actions=[action],
                time_of_day=heading.split(" - ")[-1],
                analyzed=True,
            )
        )
    db.commit()
    shot_service.set_constraints(
        db,
        1,
        None,
        ProductionConstraints(
            available_lenses=["35mm", "50mm"],
            camera_movement_allowed=["Static"],
            high_angle_possible=False,
            low_angle_possible=False,
        ),
        confirm=True,
    )
    visits = for_screenplay(db, 1)
    failures = 0
    for number, visit in visits.items():
        start = perf_counter()
        try:
            plan = await shot_service.generate_shots_for_scene(db, number)
        except (RuntimeError, ValueError) as exc:
            db.rollback()
            failures += 1
            print(
                number,
                "rejected",
                type(exc).__name__,
                str(exc)[:200],
                round(perf_counter() - start, 2),
                flush=True,
            )
            assert not shot_service.list_shots(number, db)
            continue
        assert plan.shots and all(not s.constraint_warnings for s in plan.shots)
        first = plan.shots[0]
        if visit.requires_establishing:
            assert first.is_establishing and first.shot_type in ("Wide", "Extreme Wide")
        print(
            number,
            "required",
            visit.requires_establishing,
            "accepted",
            len(plan.shots),
            "opening",
            first.is_establishing,
            first.visual_description,
            "warnings",
            plan.warnings,
            "seconds",
            round(perf_counter() - start, 2),
            flush=True,
        )
    if failures:
        raise SystemExit(f"{failures} scene(s) rejected")


if __name__ == "__main__":
    for url in (settings.LITERT_LLM_URL, settings.LITERT_EMBEDDING_URL):
        if urlsplit(url).hostname not in ("localhost", "127.0.0.1", "::1"):
            raise SystemExit("Local LiteRT required")
    with TemporaryDirectory() as folder:
        settings.RAG_QDRANT_MODE = "local"
        settings.RAG_QDRANT_PATH = shutil.copytree(
            Path("data/qdrant"), Path(folder) / "knowledge", ignore=shutil.ignore_patterns(".lock")
        )
        engine = create_engine("sqlite://")
        SQLModel.metadata.create_all(engine)
        with Session(engine) as session:
            asyncio.run(evaluate(session))
