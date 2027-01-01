# OneShot SQLite migrations

Revision `2c15da0d7f80` adds nullable `shots.manually_edited` without a default.
Existing rows retain unknown history (NULL). Only drafts need confirmation.
Revision `beee78405837` indexes screenplay scene order and enforces one default
per project and one override per project/scene pair. Before creating indexes
it checks for orphan rows, inconsistent ownership and duplicate settings.
If any check fails, stop and request manual reconciliation of the reported
IDs. No rows are selected for automatic removal or merging.

Revision `c078abe8296b` adds nullable `production_constraints.confirmed_at`.
Existing project settings and scene overrides stay unchanged. Project defaults
require director confirmation before shot generation.

Revision `6eebad2226be` assigns playback positions from 1 in each scene,
ordered by shot number and then ID. It preserves shot numbers, IDs, approvals
and edit markers. Existing establishing intent and both scene location overrides
start NULL. Allow space for a temporary copy of the shots table during upgrade.

Revision `06e1ffb38d80` adds nullable `projects.archived_at`. Existing projects
start active with a NULL timestamp. Archiving records a timestamp and restoring
clears it. A downgrade loses those timestamps.

Revision `6309163b05f6` adds nullable `scenes.director_order`.
Original scene numbers stay in place.

Revision `8efa4d2d7420` adds Film Bible entries and scene elements. Existing
projects start with an empty saved catalogue. The migration adds tables and
indexes without changing existing rows. Downgrading drops Film Bible entries
and their links.

Revision `c3ed0eea9a1b` adds a nullable approved entry version to scene
links. Existing links keep their draft status and start with a NULL approval
version. Downgrade requires a database without saved Film Bible approvals.

Revision `8418ab2792b2` adds project assets and asset links. Existing
projects start with an empty asset library. Downgrade stops if asset
records exist. Back up the managed files along with the database.

Revision `2e51828659cc` adds alternate shot plans in a separate table.
Existing shots, approvals and playback positions stay intact. Downgrade
requires an empty alternate plan table. Preserve the SQLite database to
back up saved alternates.

Revision `ba23760e7069` adds a nullable lighting note to main-plan shots.
Existing shots start with an empty note. Downgrade stops while main or
alternate plans contain saved lighting notes.

Revision `755c4ac74520` adds a table for saved shoot schedules, keyed
by screenplay revision. Downgrade stops if any production schedules
exist.

Upgrade before starting the new backend against an existing database.

## Data safeguards

SQLite foreign-key enforcement is disabled in the application. Before repairs,
check every project → screenplay → scene → shot chain, including the redundant
scene project ID. Scene overrides must belong to that same project. Check
duplicates separately for project defaults and scene overrides. Joined ownership
checks now return 404 for missing or mismatched parents.

Uploaded files need a separate backup. Project deletion checks conflicting
references and shared paths under a short write lock. It removes scene elements
before Film Bible entries and scenes. It removes constraints, alternate
plans, shots and production schedules before their parent rows. File removal after
commit is best effort. Ingestion creates files exclusively and commits the
screenplay and scenes together. Crashes or filesystem errors can still leave
orphan files. Verify references across projects before removing any file.

## Select and protect the target

Run from the repository root using this release. Set `DATABASE_URL` explicitly
to the intended SQLite file and use that same file path in every verification
command below. Examples assume `sqlite:///oneshot.db`. Never print credentials.

Obtain explicit approval for a real target. Stop writers and take a private,
consistent SQLite backup before changing existing data. Verify the backup with
`PRAGMA integrity_check` and record row counts, shot IDs, scene ordering and
approval states for comparison. Rehearse on a disposable copy first.

Run `uv run alembic heads` and expect only `ee08f842b4ee`. For an existing file,
run `uv run alembic current`. Stop on errors, unexpected revisions or mismatches.
The first historical revision assumes tables exist. Never replay it on an
empty database. Startup creates missing tables but cannot upgrade existing ones.

## Choose one path

- **Pre-M6.6 baseline or matching unversioned database.** Run
  `uv run python tests/verify_migration_schema.py oneshot.db 4e619e382aba`.
  This read-only check compares the schema to the frozen prior fixture.
  If unversioned, only after a match and explicit approval run
  `uv run alembic stamp 4e619e382aba`. Skip stamping if already at that revision.
  Run `uv run alembic upgrade 2c15da0d7f80` and continue with the M6.6 step.
- **M6.6 baseline.** Verify `uv run python tests/verify_migration_schema.py oneshot.db 2c15da0d7f80`
  before running `uv run alembic upgrade beee78405837`. Continue with IMP-04.
- **IMP-04 baseline.** Verify `uv run python tests/verify_migration_schema.py oneshot.db beee78405837`
  before running `uv run alembic upgrade c078abe8296b`. Continue with IMP-01.
- **IMP-01 baseline.** Verify `uv run python tests/verify_migration_schema.py oneshot.db c078abe8296b`
  before running `uv run alembic upgrade 6eebad2226be`. Continue with IMP-02.
- **IMP-02 baseline.** Verify `uv run python tests/verify_migration_schema.py oneshot.db 6eebad2226be`
  before running `uv run alembic upgrade head`. Verify every project starts with
  `archived_at IS NULL`.
- **Archive, director order or Film Bible baseline.** Run the schema
  verifier with the reported revision, `06e1ffb38d80`, `6309163b05f6`,
  `8efa4d2d7420`, or `c3ed0eea9a1b`, before running `uv run alembic upgrade head`.
- **Project assets baseline.** Verify the reported `8418ab2792b2` revision
  with the schema verifier, then run `uv run alembic upgrade head`.
- **Alternate plans baseline.** Verify the reported `2e51828659cc` revision
  with the schema verifier, then run `uv run alembic upgrade head`.
- **Lighting notes baseline.** Verify the reported `ba23760e7069` revision
  with the schema verifier, then run `uv run alembic upgrade head`.
- **Production schedules baseline.** Verify `755c4ac74520` with the schema
  verifier, then run `uv run alembic upgrade head`. The new generation
  history columns start NULL for existing shots and alternate plans.
- **Fresh installation only.** Confirm the target is new and empty. Run
  `uv run python -c "import oneshot.db_models; from oneshot.db import init_db; init_db()"`.
  Run `uv run python tests/verify_migration_schema.py oneshot.db ee08f842b4ee`.
  Only after a match record the exact revision with
  `uv run alembic stamp ee08f842b4ee`.
- **Already at this revision.** Proceed directly to verification.

## Verify and recover

Run `uv run alembic current`, confirm `ee08f842b4ee`, then run
`uv run python tests/verify_migration_schema.py oneshot.db ee08f842b4ee`
and `uv run alembic check`. Compare all recorded counts, shot IDs, ordering
and statuses. Confirm pre-M6.6 markers start NULL and existing edit markers are preserved.

Run `PRAGMA integrity_check` and `PRAGMA foreign_key_check`. Expect `ok` and
no violations respectively. Compare all original column values against the backup.
For upgraded legacy rows, verify NULL confirmation, location overrides and
establishing intent where those fields were newly added. Check playback
positions against the pre-upgrade shot order.

On failure, keep writers stopped. Preserve the failed database privately for
diagnosis. Restore the verified backup with the previous code and recheck
integrity, revision and data before restarting. Downgrading drops edit history.
Never stamp over a partial migration.
