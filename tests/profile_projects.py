"""Run with uv run python tests/profile_projects.py. No user data or model calls."""

from time import perf_counter

from sqlalchemy import event, insert
from sqlmodel import Session, SQLModel, create_engine, select

from oneshot.db_models import ProductionConstraints, Project, Scene, Screenplay, Shot
from oneshot.services import locations, project_service, scene_service, shot_service


def profile(size):
    engine = create_engine("sqlite://")
    SQLModel.metadata.create_all(engine)
    with Session(engine) as session:
        for p in range(1, size + 1):
            session.add(Project(id=p, name="Test"))
            session.add(
                Screenplay(
                    id=p,
                    project_id=p,
                    filename="test",
                    format="txt",
                    source_path="",
                    extracted_text="",
                )
            )
            session.add(ProductionConstraints(project_id=p))
            for i in range(1, 101):
                key = (p - 1) * 100 + i
                session.add(
                    Scene(
                        id=key,
                        project_id=p,
                        screenplay_id=p,
                        scene_number=i,
                        heading=f"INT. ROOM {i % 20} - DAY",
                        location=f"ROOM {i % 20}",
                        raw_text="",
                    )
                )
                session.add(ProductionConstraints(project_id=p, scene_id=key))
            session.execute(
                insert(Shot),
                [
                    {
                        "scene_id": (p - 1) * 100 + i,
                        "shot_number": j,
                        "position": j,
                        "shot_type": "Wide",
                        "camera_angle": "Eye Level",
                        "lens": "35mm",
                        "camera_movement": "Static",
                        "duration": 4,
                        "action": "Wait",
                        "visual_description": "Room",
                    }
                    for i in range(1, 101)
                    for j in range(1, 11)
                ],
            )
        session.commit()
        queries = []

        @event.listens_for(engine, "before_cursor_execute")
        def record(conn, cursor, statement, parameters, context, executemany):
            queries.append((statement, parameters))

        def measure(label, operation):
            queries.clear()
            start = perf_counter()
            operation()
            elapsed = (perf_counter() - start) * 1000
            statements = queries.copy()
            print(size, label, len(statements), round(elapsed, 2))
            with engine.connect() as conn:
                for sql, params in statements:
                    if sql.startswith("SELECT"):
                        for row in conn.exec_driver_sql("EXPLAIN QUERY PLAN " + sql, params):
                            print(row[-1])

        measure("projects", lambda: session.exec(select(Project)).all())
        measure("scenes", lambda: scene_service.list_scenes(size, session))
        measure("constraints", lambda: shot_service.effective_constraints(session, size, key))
        measure("shots", lambda: shot_service.list_shots(key, session))
        scene = session.get(Scene, key)
        measure("context", lambda: shot_service.build_scene_context(session, scene))
        measure("locations", lambda: locations.for_screenplay(session, size))
        measure("delete", lambda: project_service.delete_project(size, session))
    engine.dispose()


if __name__ == "__main__":
    profile(1)
    profile(20)
