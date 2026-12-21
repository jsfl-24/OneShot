# M6.6 SQLite migration

Revision `2c15da0d7f80` adds nullable `shots.manually_edited` without a default.
Existing rows retain unknown history (NULL). Only drafts need confirmation.
Upgrade before starting the new backend against an existing database.

## Select and protect the target

Run from the repository root using this release. Set `DATABASE_URL` explicitly
to the intended SQLite file and use that same file path in every verification
command below. Examples assume `sqlite:///oneshot.db`. Never print credentials.

Obtain explicit approval for a real target. Stop writers and take a private,
consistent SQLite backup before changing existing data. Verify the backup with
`PRAGMA integrity_check` and record row counts, shot IDs, scene ordering and
approval states for comparison. Rehearse on a disposable copy first.

Run `uv run alembic heads` and expect only `2c15da0d7f80`. For an existing file,
run `uv run alembic current`. Stop on errors, unexpected revisions or mismatches.
The first historical revision assumes tables exist. Never replay it on an
empty database. Startup creates missing tables but cannot upgrade existing ones.

## Choose one path

- **Prior revision or existing unversioned database.** Run
  `uv run python tests/verify_migration_schema.py oneshot.db 4e619e382aba`.
  This read-only check compares the schema to the frozen prior fixture.
  If unversioned, only after a match and explicit approval run
  `uv run alembic stamp 4e619e382aba`. Skip stamping if already at that revision.
  Run `uv run alembic upgrade 2c15da0d7f80`.
- **Fresh installation only.** Confirm the target is new and empty. Run
  `uv run python -c "import oneshot.db_models; from oneshot.db import init_db; init_db()"`.
  Run `uv run python tests/verify_migration_schema.py oneshot.db 2c15da0d7f80`.
  Only after a match record the exact revision with
  `uv run alembic stamp 2c15da0d7f80`.
- **Already at this revision.** Proceed directly to verification.

## Verify and recover

Run `uv run alembic current`, confirm `2c15da0d7f80`, then run
`uv run python tests/verify_migration_schema.py oneshot.db 2c15da0d7f80`
and `uv run alembic check`. Compare all recorded counts, shot IDs, ordering
and statuses. Confirm legacy markers are NULL before resuming writes.

On failure, keep writers stopped. Preserve the failed database privately for
diagnosis. Restore the verified backup with the previous code and recheck
integrity, revision and data before restarting. Downgrading drops edit history.
Never stamp over a partial migration.
