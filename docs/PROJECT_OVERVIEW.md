# OneShot project overview and next steps

OneShot helps filmmakers turn private screenplays into editable shot plans on their own machines. At commit `c13d31b`, the backend supports the workflow through shot approval. Storyboards, usable export and the production frontend remain open.

## In scope

- Compare the [product specification](ONESHOT.md), [roadmap](plan.md) and [delivery log](STATUS.md) with the implementation.
- **M6.6 backend stabilization is approved.** Protect drafts, enforce reapproval, verify migration safety and address repository hygiene before Phase 7.

## What works today

| Phase | Implementation |
| --- | --- |
| 1. Foundation | FastAPI routes, project management, SQLModel tables, separate Pydantic schemas and SQLite persistence. |
| 2. Extraction | PyMuPDF, python-docx and text parsers normalize uploads and detect scenes. |
| 3. Understanding | Local Gemma produces structured screenplay and scene analysis. |
| 4. Planning | The shot service combines scene context and production constraints, validates generated shots and reports rejected candidates. |
| 5. Review | Users can edit, validate and approve shots, reorder drafts and delete drafts. |
| 6. Cinematic knowledge | Mandatory retrieval from 101 curated chunks augments generation. A retrieval failure produces HTTP 502 or an error event on an open batch stream. |
| 7. Storyboards | Preliminary schemas exist. Storage, generation and routes remain open. |
| 8. Frontend | The temporary /ui harness has a stage layout. The [design system](../DESIGN.md) records only its first UI milestone as complete. |

## Architecture and evidence

The [backend](../src/oneshot/) separates API routes, services, parsers, persistence, AI adapters and retrieval. LiteRT serves Gemma 4 E2B on port 8101 and EmbeddingGemma 300M on 8100. Qdrant stores 768-dimensional vectors. Local mode permits one process per store. Startup can create tables and seed the store.

The [agent guide](../AGENTS.md) covers uv, pytest, Ruff and Alembic. The [test fixtures](../tests/conftest.py) stub retrieval by default. Offline tests alone cannot establish live model availability.

The December 16 log reports 218 tests passed, two warnings and clean Ruff results. Eight retrieval queries hit their expected chunk at rank one. The sample screenplay yielded 14 shots with no rejections or warnings at k=5. That sample does not establish quality across genres. This review used source inspection and did not rerun the suite or live models.

## Risks identified before M6.6

Items 1–3 and the setup corrections in item 6 were addressed in M6.6.
See [verification results](STATUS.md) and the [migration guide](MIGRATIONS.md).
The earlier backup still exists in Git history. Storyboards and export remain open.

1. **Draft loss.** [Regeneration](../src/oneshot/services/shot_service.py#L318) schedules draft deletion before validation and commits even when all replacements fail validation. Reproduce with existing drafts and all-invalid candidates. Require the original drafts to survive.
2. **Approval can outlive an edit.** [Updates](../src/oneshot/services/shot_service.py#L504) can change approved content. Decide when a storyboard becomes stale. Review continuity updates during regeneration too.
3. **Database setup.** The first Alembic revision alters existing tables. Startup creates tables without recording a migration baseline. Verify both fresh setup and upgrades on isolated databases before adding storyboard tables. SQLite needs explicit child-first cleanup.
4. **Storyboard references.** [Schemas](../src/oneshot/schemas.py#L230) use string shot IDs while database keys are integers. Define the mapping before persistence.
5. **Export.** [GET /export/json](../src/oneshot/api/export.py#L10) returns an empty list with placeholder metadata. The roadmap lists it as Phase 7+.
6. **Repository hygiene.** A database backup is tracked. Review its exposure privately. The environment template is ignored, README and package Python versions differ, and an older Phase 6 heading still says in progress.

## M6.6 draft protection

The [first-generation test](../tests/test_api_shots.py#L110) accepts valid shots and reports rejected ones. Preserve that behavior when no drafts exist.

**All-or-nothing replacement per scene.** Validate every candidate before deleting drafts. An empty result or any hard validation failure must preserve every original draft, including edits and ordering. Report why replacement failed. Soft warnings alone allow replacement. Test single requests and streamed batches, including failure after a successful scene.

## M6.6 approval after edits

**Any saved change to an approved shot returns it to draft.** The filmmaker must approve it again through the existing approval endpoint before storyboard generation or export. Save the edit and status together. Test that rejected edits, unchanged values and status-only requests preserve approval. A draft remains a draft after editing.

## M6.6 confirmation before replacement

**Require explicit confirmation before overwriting manually edited drafts.** This includes approved shots returned to draft by an edit. The existing replacement option alone does not confirm loss of manual work. Cancellation must preserve existing shots. Confirmation never bypasses validation or permits replacing approved shots.

**Confirm once before batch generation.** List each affected scene and its edited draft count before processing any scene. Cancel leaves the entire batch untouched. Apply this rule to both regular and streamed batches.

Proposed safeguard: check for changes again before saving each scene. If a new edit falls outside the confirmation, preserve that scene and stop with a clear message. Earlier committed scenes remain saved.

**Protect all drafts present at migration.** Require confirmation before replacing them. Show unknown history separately from confirmed manual edits in each scene, including scenes with only unknown history. Preserve existing content, order and approval status. New AI drafts start unedited. Track subsequent manual edits separately from automatic updates. Verify these cases on an isolated database before applying the migration.

**Protect manual reordering.** When a filmmaker changes the draft sequence, require confirmation before replacing those drafts. Compare the order of draft IDs before and after the request. Count each draft whose position changed once, even if its content also changed. Resubmitting the same order and automatic renumbering do not create manual edits or clear prior protection.

## Approved M6.6 technical plan

Deliver the following steps in order. Each step includes its own regression tests. Keep local LiteRT, required retrieval, production constraints and existing success response shapes. Phase 7, export, production UI and model changes stay outside this milestone.

### 1. Protect replacement at the service boundary

- In [shot generation](../src/oneshot/services/shot_service.py), reproduce draft loss first. Capture the ordered scene state before inference. Retrieve knowledge, generate and validate in memory before deleting anything. Use the existing first-generation rules when there are no drafts to replace.
- For replacement, reject an empty list or any hard failure with HTTP 502 and a scene-specific reason. Report candidate numbers without raw model output. Preserve existing timeout and retrieval error mappings. Soft warnings remain in successful responses.
- Read fresh state in a short SQLite write transaction using BEGIN IMMEDIATE after inference. Avoid cached ORM objects. Recheck the scene, ordered shots and effective constraints against the input snapshot. Abort on change with 409. Never hold the write lock during model calls.
- Delete old drafts, insert validated replacements, number them after the last approved shot and commit together. Roll back the whole scene on persistence failure. Treat approved shots as read-only continuity context during generation, reorder and deletion. Rebuild automatic notes only on drafts, preserving user notes.
- Test empty, mixed, all-invalid, valid, warning-only, provider failure, failed insert and concurrent approval using separate sessions. Assert stored IDs, content, notes, status and order after failure. Test partial acceptance on first generation separately.

### 2. Establish the migration baseline and record edit history

- Check the target DATABASE_URL without printing credentials. Inspect Alembic current and heads. The expected prior head is `4e619e382aba`. Review the [models](../src/oneshot/db_models.py) and [migration environment](../alembic/env.py) before generating a revision.
- Add a nullable Boolean `shots.manually_edited`. Leave existing rows NULL for unknown history, explicitly initialize new AI drafts to false and set true on manual changes. Use no database default or blanket backfill. Only draft rows participate in confirmation. Keep the marker server-owned.
- Use a disposable database matching the prior schema to generate and review one additive Alembic revision. Verify populated upgrades, repeated upgrade, schema parity and preservation of all old rows. Run fresh-install tests on an empty database using the application's metadata initialization. Verify parity with the exact revision before recording its version.
- For unversioned existing databases, compare tables, columns, types, nullability, constraints and indexes with a frozen prior schema. Stop on mismatch. Require explicit target approval before stamping a verified baseline or migrating real data. Never replay the historical first migration on empty tables.
- Stop writers and make a verified private backup before a real upgrade. Check revision, counts, ordering and status afterward. If verification fails, keep writes stopped and restore the backup with the previous code. Avoid dropping edit history during rollback.

### 3. Enforce reapproval and protect manual ordering

- Compare validated editable PATCH values with persisted values. Ignore client status changes. A real change sets the marker, resets approval and updates the timestamp in one commit. Return the saved shot. Continue to validate approval through the existing approve endpoint.
- For reorder, validate the full draft ID list first. Compare positions before renumbering and mark only moved drafts. Return early for identical order. Preserve existing markers during automatic maintenance. A manual change converts unknown history to known edited history.
- Test valid and failed edits, identical values, notes-only changes, status-only requests, reapproval, moving several drafts, duplicate or foreign IDs, automatic renumbering and unchanged approved neighbors.

### 4. Require confirmation on every replacement path

- Add a read-only `POST /shots/replacement-preview` accepting exactly one of `scene_id` or `screenplay_id`. Return a server-computed `snapshot_id` and affected scenes in order with `scene_id`, `scene_number`, `edited_count` and `unknown_count`. Return 422 for invalid scope and 404 for missing targets. Do no inference or writes.
- Compute the snapshot from the target type and ID, ordered scene IDs and ordered shot records including IDs, timestamps, status, position, marker and content. Use a deterministic digest of canonical JSON. Return only the digest and counts. This is a state comparison, not an authorization mechanism.
- Add optional `confirmed_snapshot_id` to both generation request schemas. Send it only after confirmation with `replace_existing=true`. Preserve normal conflict behavior without replacement. Allow unprotected replacements without a preview. Reject missing required confirmation or any stale or mismatched confirmation with 409 and instructions to refresh. Never retry replacement automatically.
- Share the service check across [single generation](../src/oneshot/api/shots.py), [batch HTTP and SSE](../src/oneshot/api/screenplays.py). Check the whole target before the first model call and before opening SSE. Pass the validated per-scene snapshots to the worker. Compare each pending scene before inference and again at commit without invalidating the batch because of its own previous writes. Full-pipeline calls remain unable to replace existing plans.
- After streaming starts, emit one error event identifying the failed scene and no complete event. Stop on first failure. Keep successful earlier scenes and leave failed and later scenes unchanged. Test the same boundaries for ordinary HTTP. Cover a mixed batch, missing, wrong-target and stale confirmation, a later edit during inference, and zero model calls on preflight rejection.

### 5. Integrate the temporary testing interface

- In the [UI harness](../src/oneshot/ui/app.js), preview replacement before opening the existing constraints dialog. Skip confirmation when the affected list is empty. For protected drafts, use one native dialog following [DESIGN.md](../DESIGN.md). Provide a scrollable list of scene numbers and separate edited and unknown counts. Focus Cancel by default, support Escape and restore focus.
- Keep confirmation local to one action and target. Cancel, selection change or preview failure must prevent generation. Disable repeat submissions. After confirmation, retain the existing constraints flow. On stale state, require a new preview. Explain when editing returns a shot to draft.
- On batch error or EOF without a complete event, report failure and refresh saved shots only for the original selection. Verify with an isolated browser session and mocked inference. Exercise keyboard cancellation, long lists, single and batch confirmation, selection changes, partial failures and reapproval.

### 6. Repository hygiene and completion checks

- Align README setup with the dev extra, declared Python minimum and single-process Qdrant usage. Correct the stale Phase 6 heading. Update the roadmap and status log with actual verification results and remaining blockers. Preserve local environment files and provide a sanitized tracked template only after checking for secrets.
- Ignore future database backups. With approval for this plan, remove only `oneshot.db.bak_phase4` from the Git index while retaining the local file. Verify it remains on disk. Prior Git history still contains it. No history rewrite, external sharing, commit or push.
- Run focused tests after each change, then `uv run --locked --extra dev pytest`, `uv run --locked --extra dev ruff check src tests` and `git diff --check`. Check new files separately. Report offline tests, browser trials, migration results and any live checks separately. No packaging change is planned.
- Release the migration, backend and harness together after these checks. Stop at M6.6. Report failures or skipped checks before marking it complete.

## Later roadmap

1. Deliver Phase 7 prompts first. Generate and retrieve a stored prompt for an approved shot. Reject drafts and prove failures leave shot data intact.
2. Add optional local image generation separately. Keep prompts usable when rendering fails.
3. Export real approved shots for the selected project and test that drafts and other projects stay excluded.
4. Build the Phase 8 interface once contracts stabilize. Verify the full workflow from upload through review, approval and export.
