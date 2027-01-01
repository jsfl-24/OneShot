"""Read-only schema check for supported OneShot SQLite baselines."""

import sqlite3
import sys
from contextlib import closing
from pathlib import Path

PRIOR = "4e619e382aba"
M66 = "2c15da0d7f80"
IMP04 = "beee78405837"
IMP01 = "c078abe8296b"
IMP02 = "6eebad2226be"
CURRENT = "06e1ffb38d80"
ORDER = "6309163b05f6"
BIBLE = "8efa4d2d7420"
APPROVALS = "c3ed0eea9a1b"
ASSETS = "8418ab2792b2"
PLANS = "2e51828659cc"
LIGHTING = "ba23760e7069"
PRODUCTION = "755c4ac74520"
GENERATION = "ee08f842b4ee"
SCHEMA = Path(__file__).parent / "fixtures" / f"schema_{PRIOR}.sql"


def _signature(db):
    objects = db.execute(
        "SELECT type, name, sql FROM sqlite_master WHERE name NOT LIKE 'sqlite_%'"
    )
    result = {}
    for kind, name, ddl in objects:
        if (kind, name) == ("table", "alembic_version"):
            continue
        if kind == "table":
            # Column order differs between create_all and ALTER TABLE ADD COLUMN.
            columns = db.execute("SELECT * FROM pragma_table_xinfo(?)", (name,))
            keys = db.execute("SELECT * FROM pragma_foreign_key_list(?)", (name,))
            indexes = db.execute("SELECT * FROM pragma_index_list(?)", (name,))
            result[kind, name] = (
                sorted(row[1:] for row in columns),
                sorted(row[1:] for row in keys),
                sorted(row[1:] for row in indexes),
                "AUTOINCREMENT" in ddl.upper(),
            )
            # No CHECK constraints are present in either supported schema.
            if "CHECK" in ddl.upper():
                raise ValueError(f"Unexpected CHECK constraint on {name}")
        else:
            result[kind, name] = " ".join(ddl.split())
    return result


def verify(path, revision):
    if revision not in (PRIOR, M66, IMP04, IMP01, IMP02, CURRENT, ORDER, BIBLE, APPROVALS, ASSETS, PLANS, LIGHTING, PRODUCTION, GENERATION):
        raise ValueError("Unsupported revision")
    with closing(sqlite3.connect(":memory:")) as expected:
        expected.executescript(SCHEMA.read_text(encoding="utf-8"))
        if revision != PRIOR:
            expected.execute("ALTER TABLE shots ADD COLUMN manually_edited BOOLEAN")
        if revision in (IMP04, IMP01, IMP02, CURRENT, ORDER, BIBLE, APPROVALS, ASSETS, PLANS, LIGHTING, PRODUCTION, GENERATION):
            expected.executescript("""
                CREATE INDEX ix_scenes_screenplay_order ON scenes
                    (screenplay_id, scene_number, id);
                CREATE UNIQUE INDEX uq_constraints_default ON production_constraints
                    (project_id) WHERE scene_id IS NULL;
                CREATE UNIQUE INDEX uq_constraints_override ON production_constraints
                    (project_id, scene_id) WHERE scene_id IS NOT NULL;
            """)
        if revision in (IMP01, IMP02, CURRENT, ORDER, BIBLE, APPROVALS, ASSETS, PLANS, LIGHTING, PRODUCTION, GENERATION):
            expected.execute("ALTER TABLE production_constraints ADD COLUMN confirmed_at DATETIME")
        if revision in (IMP02, CURRENT, ORDER, BIBLE, APPROVALS, ASSETS, PLANS, LIGHTING, PRODUCTION, GENERATION):
            expected.executescript("""
                ALTER TABLE scenes ADD COLUMN main_location_override VARCHAR;
                ALTER TABLE scenes ADD COLUMN setting_override VARCHAR;
                ALTER TABLE shots ADD COLUMN position INTEGER NOT NULL;
                ALTER TABLE shots ADD COLUMN is_establishing BOOLEAN;
                CREATE INDEX ix_shots_scene_position ON shots (scene_id, position, id);
            """)
        if revision in (CURRENT, ORDER, BIBLE, APPROVALS, ASSETS, PLANS, LIGHTING, PRODUCTION, GENERATION):
            expected.execute("ALTER TABLE projects ADD COLUMN archived_at DATETIME")
        if revision in (ORDER, BIBLE, APPROVALS, ASSETS, PLANS, LIGHTING, PRODUCTION, GENERATION):
            expected.execute("ALTER TABLE scenes ADD COLUMN director_order INTEGER")
        if revision in (BIBLE, APPROVALS, ASSETS, PLANS, LIGHTING, PRODUCTION, GENERATION):
            expected.executescript("""
                CREATE TABLE film_bible_entries (
                    id INTEGER NOT NULL PRIMARY KEY AUTOINCREMENT,
                    project_id INTEGER NOT NULL REFERENCES projects(id),
                    category VARCHAR NOT NULL,
                    name VARCHAR NOT NULL,
                    aliases JSON NOT NULL,
                    description VARCHAR,
                    status VARCHAR NOT NULL,
                    version INTEGER NOT NULL,
                    creation_key VARCHAR,
                    creation_payload VARCHAR,
                    created_at DATETIME NOT NULL,
                    updated_at DATETIME NOT NULL
                );
                CREATE INDEX ix_film_bible_entries_project_category
                    ON film_bible_entries (project_id, category);
                CREATE UNIQUE INDEX uq_film_bible_entries_project_creation_key
                    ON film_bible_entries (project_id, creation_key);
                CREATE TABLE scene_elements (
                    id INTEGER NOT NULL PRIMARY KEY AUTOINCREMENT,
                    scene_id INTEGER NOT NULL REFERENCES scenes(id),
                    entry_id INTEGER NOT NULL REFERENCES film_bible_entries(id),
                    quantity INTEGER,
                    notes VARCHAR,
                    source_kind VARCHAR NOT NULL,
                    evidence VARCHAR,
                    source_snapshot VARCHAR,
                    status VARCHAR NOT NULL,
                    version INTEGER NOT NULL,
                    created_at DATETIME NOT NULL,
                    updated_at DATETIME NOT NULL
                );
                CREATE INDEX ix_scene_elements_entry_id ON scene_elements (entry_id);
                CREATE UNIQUE INDEX uq_scene_elements_scene_entry
                    ON scene_elements (scene_id, entry_id);
            """)
        if revision in (APPROVALS, ASSETS, PLANS, LIGHTING, PRODUCTION, GENERATION):
            expected.execute("ALTER TABLE scene_elements ADD COLUMN approved_entry_version INTEGER")
        if revision in (ASSETS, PLANS, LIGHTING, PRODUCTION, GENERATION):
            expected.executescript("""
                CREATE TABLE project_assets (
                    id INTEGER NOT NULL PRIMARY KEY AUTOINCREMENT,
                    project_id INTEGER NOT NULL REFERENCES projects(id),
                    name VARCHAR NOT NULL,
                    filename VARCHAR NOT NULL,
                    media_type VARCHAR NOT NULL,
                    byte_size INTEGER NOT NULL,
                    storage_name VARCHAR NOT NULL UNIQUE,
                    created_at DATETIME NOT NULL
                );
                CREATE INDEX ix_project_assets_project_id ON project_assets (project_id);
                CREATE TABLE asset_links (
                    id INTEGER NOT NULL PRIMARY KEY AUTOINCREMENT,
                    asset_id INTEGER NOT NULL REFERENCES project_assets(id),
                    target_kind VARCHAR NOT NULL,
                    target_id INTEGER NOT NULL
                );
                CREATE UNIQUE INDEX uq_asset_links_asset_target
                    ON asset_links (asset_id, target_kind, target_id);
                CREATE INDEX ix_asset_links_target ON asset_links (target_kind, target_id);
            """)
        if revision in (PLANS, LIGHTING, PRODUCTION, GENERATION):
            expected.executescript("""
                CREATE TABLE alternate_shot_plans (
                    id INTEGER NOT NULL PRIMARY KEY AUTOINCREMENT,
                    scene_id INTEGER NOT NULL REFERENCES scenes(id),
                    name VARCHAR NOT NULL,
                    drafts JSON NOT NULL
                );
                CREATE INDEX ix_alternate_shot_plans_scene_id ON alternate_shot_plans (scene_id);
            """)
        if revision in (LIGHTING, PRODUCTION, GENERATION):
            expected.execute("ALTER TABLE shots ADD COLUMN lighting_notes VARCHAR")
        if revision in (PRODUCTION, GENERATION):
            expected.executescript("""
                CREATE TABLE production_schedules (
                    screenplay_id INTEGER NOT NULL PRIMARY KEY REFERENCES screenplays(id),
                    version INTEGER NOT NULL,
                    data JSON NOT NULL
                );
            """)
        if revision == GENERATION:
            expected.execute("ALTER TABLE shots ADD COLUMN generation_inputs JSON")
            expected.execute("ALTER TABLE alternate_shot_plans ADD COLUMN generation_inputs JSON")
        with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as actual:
            if _signature(actual) != _signature(expected):
                raise ValueError(f"Schema mismatch for {revision}. Stop before stamping.")


if __name__ == "__main__":
    verify(Path(sys.argv[1]), sys.argv[2])
    print(f"SQLite schema matches {sys.argv[2]}. No changes made.")
