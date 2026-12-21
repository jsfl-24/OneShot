"""Exercise SQLite migration paths on disposable databases only."""

import sqlite3
from contextlib import closing
from logging import config as logging_config

import pytest
from alembic.config import Config
from sqlalchemy import create_engine

from alembic import command
from oneshot import db
from oneshot.config import settings
from tests.verify_migration_schema import CURRENT, PRIOR, SCHEMA, verify


@pytest.fixture
def target(tmp_path, monkeypatch):
    path = tmp_path / "migration.db"
    monkeypatch.setattr(settings, "DATABASE_URL", f"sqlite:///{path.as_posix()}")
    # Alembic's CLI logging setup would replace pytest's log capture handlers.
    monkeypatch.setattr(logging_config, "fileConfig", lambda *args, **kwargs: None)
    return path, Config("alembic.ini")


def test_upgrade_preserves_shot_history(target):
    path, config = target
    with closing(sqlite3.connect(path)) as conn:
        conn.executescript(SCHEMA.read_text(encoding="utf-8"))
        conn.executescript("""
            INSERT INTO projects VALUES (1, 'Project', NULL, '2026-01-01', '2026-01-02');
            INSERT INTO screenplays VALUES (1,1,'a.txt','txt','a.txt','text',NULL,NULL,NULL,
                '[]',0,'2026-01-01');
            INSERT INTO scenes VALUES (1,1,1,1,'INT','Home',NULL,'Text','[]','[]','[]',
                NULL,0,'2026-01-01');
            INSERT INTO production_constraints (id, project_id, created_at, updated_at)
                VALUES (1,1,'2026-01-01','2026-01-02');
        """)
        conn.executemany(
            """INSERT INTO shots VALUES (?,1,?,'Wide','Eye','35mm','Static',4,'[]',NULL,
               'Walk','Room',NULL,'Keep this',?,'2026-01-01','2026-01-02')""",
            [(1, 3, "draft"), (2, 1, "approved"), (3, 2, "draft")],
        )
        conn.commit()
        before = {
            table: conn.execute(f"SELECT * FROM {table} ORDER BY id").fetchall()
            for table in ["projects", "screenplays", "scenes", "production_constraints", "shots"]
        }

    verify(path, PRIOR)
    command.stamp(config, PRIOR)
    for _ in range(2):
        command.upgrade(config, CURRENT)
        verify(path, CURRENT)
        with closing(sqlite3.connect(path)) as conn:
            assert conn.execute("SELECT version_num FROM alembic_version").fetchall() == [(CURRENT,)]
            for table, rows in before.items():
                expected = [(*row, None) for row in rows] if table == "shots" else rows
                assert conn.execute(f"SELECT * FROM {table} ORDER BY id").fetchall() == expected


def test_fresh_install_matches_migrated_schema(target, monkeypatch):
    path, config = target
    engine = create_engine(settings.DATABASE_URL)
    monkeypatch.setattr(db, "engine", engine)
    try:
        db.init_db()
    finally:
        engine.dispose()
    verify(path, CURRENT)
    command.stamp(config, CURRENT)
    command.check(config)


@pytest.mark.parametrize("change", ["DROP INDEX ix_shots_scene_id", "ALTER TABLE shots ADD x INT"])
def test_reject_drift_before_stamping(target, change):
    path, _ = target
    with closing(sqlite3.connect(path)) as conn:
        conn.executescript(SCHEMA.read_text(encoding="utf-8"))
        conn.execute(change)
    with pytest.raises(ValueError, match="Schema mismatch"):
        verify(path, PRIOR)
