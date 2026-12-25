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
            )
            # No CHECK constraints are present in either supported schema.
            if "CHECK" in ddl.upper():
                raise ValueError(f"Unexpected CHECK constraint on {name}")
        else:
            result[kind, name] = " ".join(ddl.split())
    return result


def verify(path, revision):
    if revision not in (PRIOR, M66, IMP04, IMP01, IMP02, CURRENT, ORDER):
        raise ValueError("Unsupported revision")
    with closing(sqlite3.connect(":memory:")) as expected:
        expected.executescript(SCHEMA.read_text(encoding="utf-8"))
        if revision != PRIOR:
            expected.execute("ALTER TABLE shots ADD COLUMN manually_edited BOOLEAN")
        if revision in (IMP04, IMP01, IMP02, CURRENT, ORDER):
            expected.executescript("""
                CREATE INDEX ix_scenes_screenplay_order ON scenes
                    (screenplay_id, scene_number, id);
                CREATE UNIQUE INDEX uq_constraints_default ON production_constraints
                    (project_id) WHERE scene_id IS NULL;
                CREATE UNIQUE INDEX uq_constraints_override ON production_constraints
                    (project_id, scene_id) WHERE scene_id IS NOT NULL;
            """)
        if revision in (IMP01, IMP02, CURRENT, ORDER):
            expected.execute("ALTER TABLE production_constraints ADD COLUMN confirmed_at DATETIME")
        if revision in (IMP02, CURRENT, ORDER):
            expected.executescript("""
                ALTER TABLE scenes ADD COLUMN main_location_override VARCHAR;
                ALTER TABLE scenes ADD COLUMN setting_override VARCHAR;
                ALTER TABLE shots ADD COLUMN position INTEGER NOT NULL;
                ALTER TABLE shots ADD COLUMN is_establishing BOOLEAN;
                CREATE INDEX ix_shots_scene_position ON shots (scene_id, position, id);
            """)
        if revision in (CURRENT, ORDER):
            expected.execute("ALTER TABLE projects ADD COLUMN archived_at DATETIME")
        if revision == ORDER:
            expected.execute("ALTER TABLE scenes ADD COLUMN director_order INTEGER")
        with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as actual:
            if _signature(actual) != _signature(expected):
                raise ValueError(f"Schema mismatch for {revision}. Stop before stamping.")


if __name__ == "__main__":
    verify(Path(sys.argv[1]), sys.argv[2])
    print(f"SQLite schema matches {sys.argv[2]}. No changes made.")
