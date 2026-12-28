from alembic.config import Config
from sqlalchemy import create_engine, inspect, text

from alembic import command


def test_scene_order_migration_preserves_existing_scene_numbers(tmp_path, monkeypatch):
    database = tmp_path / "prior-head.db"
    engine = create_engine(f"sqlite:///{database}")
    with engine.begin() as connection:
        connection.exec_driver_sql(
            "CREATE TABLE alembic_version (version_num VARCHAR(32) NOT NULL PRIMARY KEY)"
        )
        connection.exec_driver_sql(
            "CREATE TABLE scenes (id INTEGER PRIMARY KEY, scene_number INTEGER NOT NULL)"
        )
        connection.execute(text("INSERT INTO scenes (id, scene_number) VALUES (1, 4), (2, 9)"))
        connection.exec_driver_sql(
            "INSERT INTO alembic_version (version_num) VALUES ('06e1ffb38d80')"
        )
    engine.dispose()

    from oneshot.config import settings

    monkeypatch.setattr(settings, "DATABASE_URL", f"sqlite:///{database}")
    config = Config("alembic.ini")
    command.upgrade(config, "6309163b05f6")

    engine = create_engine(f"sqlite:///{database}")
    with engine.connect() as connection:
        columns = {column["name"] for column in inspect(connection).get_columns("scenes")}
        assert "director_order" in columns
        rows = connection.execute(
            text("SELECT id, scene_number, director_order FROM scenes ORDER BY id")
        ).all()
        assert rows == [(1, 4, None), (2, 9, None)]
    engine.dispose()
