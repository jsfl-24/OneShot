"""Exercise SQLite migration paths on disposable databases only."""

import sqlite3
from contextlib import closing
from logging import config as logging_config

import pytest
from alembic.config import Config
from sqlalchemy import create_engine

from alembic import command
from oneshot import (
    db,
    db_models,  # noqa: F401 - register tables without importing the app
)
from oneshot.config import settings
from tests.verify_migration_schema import (
    APPROVALS,
    ASSETS,
    BIBLE,
    CURRENT,
    IMP01,
    IMP02,
    IMP04,
    LIGHTING,
    M66,
    ORDER,
    PLANS,
    PRIOR,
    PRODUCTION,
    SCHEMA,
    verify,
)


@pytest.fixture
def target(tmp_path, monkeypatch):
    path = tmp_path / "migration.db"
    monkeypatch.setattr(settings, "DATABASE_URL", f"sqlite:///{path.as_posix()}")
    # Alembic's CLI logging setup would replace pytest's log capture handlers.
    monkeypatch.setattr(logging_config, "fileConfig", lambda *args, **kwargs: None)
    return path, Config("alembic.ini")


@pytest.fixture
def populated(target):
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
    command.upgrade(config, M66)
    verify(path, M66)
    return path, config, before


def test_upgrade_preserves_shot_history(populated):
    path, config, before = populated
    for _ in range(2):
        command.upgrade(config, CURRENT)
        verify(path, CURRENT)
        with closing(sqlite3.connect(path)) as conn:
            assert conn.execute("SELECT version_num FROM alembic_version").fetchall() == [(CURRENT,)]
            for table, rows in before.items():
                added = {
                    "projects": (None,),
                    "production_constraints": (None,),
                    "scenes": (None, None),
                }
                expected = [(*row, *added.get(table, ())) for row in rows]
                if table == "shots":
                    expected = [(*row, None, row[2], None) for row in rows]
                assert conn.execute(f"SELECT * FROM {table} ORDER BY id").fetchall() == expected


def test_archive_upgrade_starts_active_and_preserves_stored_archive_time(populated):
    path, config, _ = populated
    command.upgrade(config, IMP02)
    verify(path, IMP02)
    command.upgrade(config, ORDER)
    verify(path, ORDER)
    with closing(sqlite3.connect(path)) as conn:
        assert conn.execute("SELECT id, archived_at FROM projects").fetchall() == [(1, None)]
        conn.execute("UPDATE projects SET archived_at='2026-12-23 08:00:00' WHERE id=1")
        conn.commit()
    command.upgrade(config, ORDER)
    with closing(sqlite3.connect(path)) as conn:
        assert conn.execute("SELECT archived_at FROM projects WHERE id=1").fetchone() == (
            "2026-12-23 08:00:00",
        )
        assert conn.execute("PRAGMA foreign_key_check").fetchall() == []
        assert conn.execute("PRAGMA integrity_check").fetchone() == ("ok",)


def test_film_bible_upgrade_is_additive_and_uses_unique_scene_links(populated):
    path, config, original = populated
    command.upgrade(config, ORDER)
    verify(path, ORDER)
    with closing(sqlite3.connect(path)) as conn:
        before = {
            table: conn.execute(f"SELECT * FROM {table} ORDER BY id").fetchall()
            for table in original
        }
    command.upgrade(config, BIBLE)
    verify(path, BIBLE)
    with closing(sqlite3.connect(path)) as conn:
        assert conn.execute("SELECT version_num FROM alembic_version").fetchone() == (BIBLE,)
        for table, rows in before.items():
            assert conn.execute(f"SELECT * FROM {table} ORDER BY id").fetchall() == rows
        assert conn.execute("SELECT count(*) FROM film_bible_entries").fetchone() == (0,)
        assert conn.execute("SELECT count(*) FROM scene_elements").fetchone() == (0,)
        conn.execute("""
            INSERT INTO film_bible_entries
                (id, project_id, category, name, aliases, status, version, created_at, updated_at)
            VALUES (1, 1, 'prop', 'Key', '[]', 'draft', 1, '2026-01-01', '2026-01-01')
        """)
        insert_link = """
            INSERT INTO scene_elements
                (scene_id, entry_id, source_kind, status, version, created_at, updated_at)
            VALUES (1, 1, 'manual', 'draft', 1, '2026-01-01', '2026-01-01')
        """
        conn.execute(insert_link)
        with pytest.raises(sqlite3.IntegrityError, match="UNIQUE"):
            conn.execute(insert_link)
        conn.execute("DELETE FROM scene_elements WHERE id=1")
        assert conn.execute(insert_link).lastrowid == 2
        conn.commit()
        assert conn.execute("PRAGMA foreign_key_check").fetchall() == []
        assert conn.execute("PRAGMA integrity_check").fetchone() == ("ok",)


def test_approval_upgrade_preserves_saved_drafts_and_guards_downgrade(populated):
    path, config, _ = populated
    command.upgrade(config, BIBLE)
    verify(path, BIBLE)
    with closing(sqlite3.connect(path)) as conn:
        conn.executescript("""
            INSERT INTO film_bible_entries
                (id, project_id, category, name, aliases, status, version, created_at, updated_at)
            VALUES (1, 1, 'prop', 'Key', '[]', 'draft', 2, '2026-01-01', '2026-01-02');
            INSERT INTO scene_elements
                (id, scene_id, entry_id, notes, source_kind, status, version, created_at, updated_at)
            VALUES (1, 1, 1, 'Pocket', 'manual', 'draft', 3, '2026-01-01', '2026-01-02');
        """)
        before = conn.execute("SELECT * FROM scene_elements").fetchone()
    command.upgrade(config, APPROVALS)
    verify(path, APPROVALS)
    with closing(sqlite3.connect(path)) as conn:
        assert conn.execute("SELECT * FROM scene_elements").fetchone() == (*before, None)
        assert conn.execute("PRAGMA foreign_key_check").fetchall() == []
        assert conn.execute("PRAGMA integrity_check").fetchone() == ("ok",)
    command.downgrade(config, BIBLE)
    verify(path, BIBLE)
    command.upgrade(config, APPROVALS)
    with closing(sqlite3.connect(path)) as conn:
        conn.execute("UPDATE film_bible_entries SET status='approved'")
        conn.commit()
    with pytest.raises(RuntimeError, match="Restore a B2 backup"):
        command.downgrade(config, BIBLE)
    verify(path, APPROVALS)


def test_asset_upgrade_preserves_rows_and_protects_saved_assets_on_downgrade(populated):
    path, config, original = populated
    command.upgrade(config, APPROVALS)
    verify(path, APPROVALS)
    with closing(sqlite3.connect(path)) as conn:
        before = {
            table: conn.execute(f"SELECT * FROM {table} ORDER BY id").fetchall()
            for table in original
        }
    command.upgrade(config, ASSETS)
    verify(path, ASSETS)
    with closing(sqlite3.connect(path)) as conn:
        for table, rows in before.items():
            assert conn.execute(f"SELECT * FROM {table} ORDER BY id").fetchall() == rows
        assert conn.execute("PRAGMA integrity_check").fetchone() == ("ok",)
        assert conn.execute("PRAGMA foreign_key_check").fetchall() == []
        conn.execute("""
            INSERT INTO project_assets
                (project_id, name, filename, media_type, byte_size, storage_name, created_at)
            VALUES (1, 'Reference', 'reference.txt', 'text/plain', 1, 'asset.txt', '2026-01-01')
        """)
        conn.commit()
    with pytest.raises(RuntimeError, match="Restore a pre-asset backup"):
        command.downgrade(config, APPROVALS)
    verify(path, ASSETS)


def test_alternate_plan_upgrade_preserves_existing_shots(populated):
    path, config, _ = populated
    command.upgrade(config, ASSETS)
    with closing(sqlite3.connect(path)) as conn:
        conn.execute("UPDATE shots SET manually_edited=1 WHERE status='draft'")
        conn.commit()
        before = conn.execute("SELECT * FROM shots ORDER BY position").fetchall()
    command.upgrade(config, PLANS)
    verify(path, PLANS)
    with closing(sqlite3.connect(path)) as conn:
        assert conn.execute("SELECT * FROM shots ORDER BY position").fetchall() == before
        assert conn.execute("PRAGMA integrity_check").fetchone() == ("ok",)
        assert conn.execute("PRAGMA foreign_key_check").fetchall() == []
        conn.execute("INSERT INTO alternate_shot_plans (scene_id, name, drafts) VALUES (1, 'Coverage', '[]')")
        conn.commit()
    with pytest.raises(RuntimeError, match="remove the alternate plans"):
        command.downgrade(config, ASSETS)


def test_lighting_notes_upgrade_preserves_shots(populated):
    path, config, _ = populated
    command.upgrade(config, PLANS)
    with closing(sqlite3.connect(path)) as conn:
        before = conn.execute("SELECT * FROM shots ORDER BY position").fetchall()
        conn.execute("INSERT INTO alternate_shot_plans (scene_id, name, drafts) VALUES (1, 'Coverage', '[]')")
        conn.commit()
    command.upgrade(config, LIGHTING)
    verify(path, LIGHTING)
    with closing(sqlite3.connect(path)) as conn:
        assert conn.execute("SELECT * FROM shots ORDER BY position").fetchall() == [(*row, None) for row in before]
        assert conn.execute("SELECT drafts FROM alternate_shot_plans").fetchone() == ("[]",)
        assert conn.execute("PRAGMA integrity_check").fetchone() == ("ok",)
        assert conn.execute("PRAGMA foreign_key_check").fetchall() == []
        conn.execute("UPDATE alternate_shot_plans SET drafts = ?", ('[{"lighting_notes":"Warm lamp"}]',))
        conn.commit()
    with pytest.raises(RuntimeError, match="clear saved lighting notes"):
        command.downgrade(config, PLANS)


def test_production_upgrade_preserves_scene_and_shot_order(populated):
    path, config, _ = populated
    command.upgrade(config, LIGHTING)
    with closing(sqlite3.connect(path)) as conn:
        scenes = conn.execute("SELECT * FROM scenes ORDER BY id").fetchall()
        shots = conn.execute("SELECT * FROM shots ORDER BY position").fetchall()
    command.upgrade(config, PRODUCTION)
    verify(path, PRODUCTION)
    with closing(sqlite3.connect(path)) as conn:
        assert conn.execute("SELECT * FROM scenes ORDER BY id").fetchall() == scenes
        assert conn.execute("SELECT * FROM shots ORDER BY position").fetchall() == shots
        assert conn.execute("PRAGMA integrity_check").fetchone() == ("ok",)
        assert conn.execute("PRAGMA foreign_key_check").fetchall() == []
        conn.execute("INSERT INTO production_schedules VALUES (1, 1, '{}')")
        conn.commit()
    with pytest.raises(RuntimeError, match="Saved production schedules"):
        command.downgrade(config, LIGHTING)


def test_confirmation_preserves_legacy_settings_without_consent(populated):
    path, config, _ = populated
    command.upgrade(config, IMP04)
    verify(path, IMP04)
    with closing(sqlite3.connect(path)) as conn:
        conn.executescript("""
            UPDATE production_constraints SET available_lenses='[]', high_angle_possible=0;
            INSERT INTO production_constraints
                (project_id, scene_id, available_lenses, low_angle_possible, created_at, updated_at)
            VALUES (1,1,'["35mm"]',1,'2026-01-01','2026-01-02');
        """)
        query = "SELECT * FROM production_constraints ORDER BY id"
        before = conn.execute(query).fetchall()
    command.upgrade(config, IMP01)
    with closing(sqlite3.connect(path)) as conn:
        assert conn.execute(query).fetchall() == [(*row, None) for row in before]


def test_playback_positions_preserve_legacy_references_and_intent(populated):
    path, config, _ = populated
    command.upgrade(config, IMP01)
    verify(path, IMP01)
    with closing(sqlite3.connect(path)) as conn:
        conn.executescript("""
            INSERT INTO scenes SELECT 2,1,1,2,'EXT','Street',NULL,'Text','[]','[]','[]',
                NULL,0,'2026-01-02';
            UPDATE shots SET shot_number=8, manually_edited=1 WHERE id IN (1,3);
            UPDATE shots SET scene_id=2, shot_number=10, manually_edited=0 WHERE id=2;
        """)
    command.upgrade(config, CURRENT)
    with closing(sqlite3.connect(path)) as conn:
        assert conn.execute("""
            SELECT id, scene_id, shot_number, position, status, manually_edited, is_establishing
            FROM shots ORDER BY scene_id, position
        """).fetchall() == [
            (1, 1, 8, 1, "draft", 1, None),
            (3, 1, 8, 2, "draft", 1, None),
            (2, 2, 10, 1, "approved", 0, None),
        ]
        with pytest.raises(sqlite3.IntegrityError, match="NOT NULL"):
            conn.execute("UPDATE shots SET position=NULL")


@pytest.mark.parametrize(
    ("change", "problem"),
    [
        ("UPDATE shots SET scene_id=99", "orphan"),
        ("UPDATE scenes SET project_id=2", "scene and screenplay"),
        ("UPDATE production_constraints SET project_id=2, scene_id=1", "constraint and scene"),
        ("UPDATE production_constraints SET scene_id=1", "duplicate"),
        ("UPDATE production_constraints SET scene_id=NULL", "duplicate"),
    ],
)
def test_conflicts_stop_before_index_creation(populated, change, problem):
    path, config, _ = populated
    with closing(sqlite3.connect(path)) as conn:
        conn.execute("INSERT INTO projects SELECT 2,name,NULL,created_at,updated_at FROM projects")
        conn.execute(change)
        if problem == "duplicate":
            conn.execute("""
                INSERT INTO production_constraints (project_id,scene_id,created_at,updated_at)
                SELECT project_id,scene_id,created_at,updated_at FROM production_constraints
            """)
        conn.commit()
        before = list(conn.iterdump())
    with pytest.raises(RuntimeError, match=problem):
        command.upgrade(config, IMP04)
    verify(path, M66)
    with closing(sqlite3.connect(path)) as conn:
        assert list(conn.iterdump()) == before


def test_unique_default_and_override_per_scope(populated):
    path, config, _ = populated
    command.upgrade(config, IMP04)
    insert = """
        INSERT INTO production_constraints (project_id,scene_id,created_at,updated_at)
        VALUES (1,?,'2026-01-01','2026-01-02')
    """
    with closing(sqlite3.connect(path)) as conn:
        conn.execute(insert, (1,))
        for scene_id in (None, 1):
            with pytest.raises(sqlite3.IntegrityError, match="UNIQUE"):
                conn.execute(insert, (scene_id,))


def test_fresh_install_matches_migrated_schema(target, monkeypatch):
    path, config = target
    engine = create_engine(settings.DATABASE_URL)
    monkeypatch.setattr(db, "engine", engine)
    try:
        db.init_db()
    finally:
        engine.dispose()
    verify(path, PRODUCTION)
    command.stamp(config, PRODUCTION)
    command.check(config)


@pytest.mark.parametrize("change", ["DROP INDEX ix_shots_scene_id", "ALTER TABLE shots ADD x INT"])
def test_reject_drift_before_stamping(target, change):
    path, _ = target
    with closing(sqlite3.connect(path)) as conn:
        conn.executescript(SCHEMA.read_text(encoding="utf-8"))
        conn.execute(change)
    with pytest.raises(ValueError, match="Schema mismatch"):
        verify(path, PRIOR)
