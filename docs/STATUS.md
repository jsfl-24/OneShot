# OneShot — Development Status

> Last updated: 2026-12-28
> Current phase: **v1 Export verified**
> Workflow cleanup paused after step 6 of 8.
> Portable AI services milestones 1–7 are complete.

See the [roadmap](plan.md) for upcoming work and the [product guide](ONESHOT.md)
for current behavior. Dated entries record earlier implementations, including
retired inference providers and superseded constraint rules.

---

## v1 Export verification

- A focused Vue test selects CSV, PDF and XLSX by label and verifies
  each download, including PDF error recovery.
- A focused API test confirmed that all three formats export approved
  shots in playback order on disposable data.

## Storyboard-to-Animatic v1 UX fixes

- Storyboard previews linked local images. The asset picker and API allow
  only image files as new storyboard frames.
- Animatic refreshes linked images after relinking without moving the
  playhead. Subtitles display matching screenplay source lines.
- Three focused Vue checks and one focused asset API test passed on
  disposable data.

## Screenplay v1 UX fixes

- The editor ignores source responses for a revision that is no longer
  selected. Scene headings typed in Action rows create scene cards.
- Two focused Vue tests passed with disposable revision and draft data.

## Change Review v1 handoff

- **Open refreshed plan** reloads the scene's alternate plan list and
  selects the exact saved draft by ID.
- One focused Vue test passed with disposable data, a cached plan list
  and duplicate plan names. Vue type checking passed.

## Production v1 UX fixes

- Save conflicts offer a reload that first stores local edits as a recovery
  draft. Unrelated schedule edits leave confirmed call sheets available.
- Two focused Vue tests passed on disposable data for conflict recovery
  and shoot-day confirmations.

## Continuity and Change Review follow-up

- Shot generation records the screenplay revision, scene text and approved
  Film Bible facts. Change Review reports stale or unknown inputs.
- A flagged scene can generate a separate alternate draft plan. Approved
  shots, their playback order and existing manual edits are preserved.
- The focused API test passed on disposable data with mocked inference.
  A disposable SQLite upgrade preserved existing rows and matched the
  verified schema. The local project database was left untouched.

## Screenplay runtime estimates

- Scene cards show read-only runtime estimates for each scene and the
  draft total using approximate formatted line counts.
- One focused Vue test passed with a disposable draft, covering scene
  estimates, the draft total and live recalculation.

## Screenplay scene cards

- Draft cards show automatic numbering and an action preview. Jump to
  a heading or move a complete scene with the arrow controls.
- Focused Vue and API tests passed on disposable data, covering numbering,
  moving whole scenes, draft recovery, and saving a separate revision
  without changing approved shots. Vue type checking passed.

## Screenplay character autocomplete

- Character cues suggest local names from the current draft and selected
  revision's scene breakdown. Choose a name with the keyboard or mouse,
  then press Enter to start dialogue.
- A focused Vue test and API test passed on disposable data for English
  and Malayalam suggestions, cue flow and saving a separate revision.
  Vue type checking passed.

## Formatted Screenplay writer

- Start a blank draft or open the selected revision's extracted text.
  Choose screenplay elements, move between them with Enter and Tab,
  and jump through draft scene headings. Drafts use local recovery.
- Save writing as a new revision. A focused API test and Vue test
  passed on disposable data for formatting, recovery, mixed-script
  saves, and protecting existing scenes and approved shots. Vue type
  checking and targeted Ruff passed. No migration was needed.

## Production take and completion tracking

- Saved shoot-day scenes have take logs and completion statuses. Logs
  and status follow scenes between days in the same screenplay revision.
- Focused API and Vue tests passed on disposable data, covering take
  logging, completion, and moving a scene. Vue type checking and
  targeted Ruff passed. No SQLite migration was needed.

## Production setup and budget estimates

- Production shows time breakdowns, missing scene estimates and remaining
  or over-wrap time. Daily costs roll up across the selected revision,
  with partial totals marked and blank amounts distinct from zero.
- Focused API and Vue checks passed on disposable data, along with
  Vue type checking and targeted Ruff. No SQLite migration was needed.

## Production shoot-day checklists

- Build a checklist from a saved shoot day and store progress per day.
  Unchanged items retain ticks after rescheduling. The print view shows
  call and wrap times, items and tick marks.
- Focused disposable API and Vue checks covered saving progress,
  rescheduling and print content. Targeted Ruff passed. No SQLite
  migration was needed.

## Production equipment scheduling

- Create named units with dated availability and assign them to scenes.
  Day review and scene suggestions check availability and overlapping
  bookings within the selected screenplay revision.
- One focused API test and three focused Vue tests passed on disposable
  data. Targeted Ruff passed. The existing schedule storage accepts
  equipment fields and requires no SQLite migration.

## Approved-shot XLSX export

- Export downloads one worksheet with the CSV columns and approved
  shots in saved playback order. It has a frozen header, filters,
  numeric durations and wrapped notes. Shot text is stored literally.
- The focused disposable export test, Vue type checking and targeted
  Ruff passed. No migration or dependency was added.

## Printable call sheets

- Production downloads a PDF for the saved, confirmed shoot day. It
  includes call and wrap dates, time zone, actor calls, shooting order,
  locations, look notes and exterior-night cues.
- Four focused API cases and two focused Vue checks passed on disposable
  data. They covered overnight and multi-page PDFs, stale schedules,
  download retry and existing exports. Vue type checking and targeted
  Ruff passed. No migration or test server was needed.

## Production shoot scheduling

- Production saves shoot schedules by screenplay revision. It checks
  actor and location availability, look changes, exterior-night windows
  and 12-hour wrap; ranks nearby scenes by additional actor bookings;
  and shows a call sheet for a confirmed day.
- Two disposable migration checks, one focused API test, four focused
  frontend tests, Vue type checking and targeted Ruff passed. No
  project database was migrated and no test server was started.
- Schedules are stored in SQLite. Portable backups and project
  duplication currently exclude them.

## 2D Blocking

- Shot Planning has a top-down grid for named actor, prop and camera
  markers. Drag markers or edit their coordinates. Rotate cameras to
  see their approximate viewing direction.
- Changes save on this device per scene and plan. Blocking data stays
  separate from saved shots and portable project backups.
- Two focused Vue tests passed on disposable fixtures for marker
  editing, dragging, rotation, persistence and plan switching.
  Vue type checking passed.

## Silent Animatic player

- Animatic plays approved shots across the selected screenplay revision,
  starting at the shared scene selection. Linked storyboard stills or
  placeholders stay on screen for the saved shot durations.
- The player displays action, dialogue and explicit screenplay transition
  cues. Play, pause, scrub and shot jumps leave shot data untouched.
- One focused Vue test passed on disposable fixtures, covering playback,
  subtitles, transition cues and missing frames. Vue type checking
  passed. No migration or test server was needed.

## Shot dependency checks

- Coverage checks for missing files linked to shots in the selected plan.
  A finding opens the existing References dialog with the file selected.
  Use the project Assets library to relink missing files.
- A focused Vue test and Vue type checking passed. The test used
  disposable fixtures. No migration or test server was needed.

## Deeper shot coverage checks

- The Coverage panel reviews the complete selected plan for dialogue
  gaps, adjacent repeated setups and production-constraint warnings,
  alongside the existing shot, opener and character checks.
- Two focused Vue checks passed on disposable fixtures. Vue type
  checking passed. Coverage is read-only and requires no migration.

## Shot and scene duration totals

- The selected main or alternate plan shows total, approved and draft
  durations from saved shots. Shot filters leave these totals intact.
- One focused Vue test passed with disposable fixtures, covering totals,
  draft duration edits, plan switching and filters. Vue type checking
  passed.

## Shot favourites

- Star shots from the table or cards and filter the selected plan to
  favourites in playback order. Stars are stored locally on the device.
  Alternate drafts have independent favourites and approved shots
  share their stars across plans.
- Two focused Vue checks passed with disposable fixtures, covering
  starring, filtering and local persistence. Vue type checking passed.

## Shot annotations

- The shot table displays Director notes as annotations. Drafts in
  the main or alternate plan can save, edit and clear their notes.
  Approved annotations are read-only in the table.
- Four focused API cases and four Vue cases passed on disposable
  data. Vue type checking and targeted Ruff passed. No migration
  or test server was needed.

## Shot references

- Shot Planning opens local asset references from shot cards and the
  table. Link and unlink existing assets on main-plan drafts. Preview
  approved references in read-only mode.
- Two focused API checks and two Vue checks passed with disposable
  data. Vue type checking and targeted Ruff also passed. No schema
  change or test server was needed.

## Lighting notes

- The shot table saves multiline lighting notes for drafts in the main
  plan or the selected alternate. Clear the cell to remove its note.
  Approved notes are visible and read-only.
- Two focused API tests, two Vue tests, and two migration checks passed
  on disposable data. Vue type checking and targeted Ruff also passed.
  Migration `ba23760e7069` was tested without changing project data.

## Camera and lens presets

- Apply a built-in preset to selected drafts in the main plan or an
  alternate. A preset changes framing, camera angle, movement and lens
  together. Production constraints apply to every selected draft before
  saving. Approved shots and playback positions are protected.
- Two focused disposable API tests and two Vue tests passed, along with
  targeted Ruff and Vue type checking. No test server was started.

## Alternate shot plans

- Copy a scene’s main drafts into a named alternate, switch plans in
  Shot Planning, and edit or reorder each alternate independently.
  The same approved shots appear in their existing playback positions.
- Migration `2e51828659cc` passed on disposable SQLite data with existing
  shots. Three migration checks, one focused API test, one focused Vue
  test, Vue type checking and targeted Ruff passed. No test server was
  started. Existing project databases were left untouched.
- Alternates are saved in the local database. Portable project backups
  and project duplication still carry the main plan only.

## Professional Shot Planning draft table

- Shot Planning offers inline draft edits, atomic single-field bulk
  edits and drag or keyboard reordering. Approved rows keep their
  values and playback positions.
- Ten focused backend tests passed on disposable data, plus targeted
  Ruff. Three focused Vue tests and Vue type checking passed. No test
  server was started.

## Continuity and change review

- Breakdown compares a selected scene with another scene in the same
  screenplay or a saved revision. It shows source and approved fact
  differences, keeps missing facts unknown, and flags shots when a
  continuity issue needs review.
- Open Shot Planning or Storyboard for the flagged scene. Review is
  read-only and preserves approvals and manual edits.
- Five focused backend tests passed with disposable SQLite data, plus
  targeted Ruff. Pytest reported two dependency deprecation warnings.
  Three focused Vue tests and Vue type checking passed. No test server
  was started.

## Project asset manager

- The project header opens the local asset library. Import, search,
  preview and rename media, then link a file to Film Bible entries,
  shots or storyboard frames. Relinking a missing copy preserves its
  ID and uses. Linked assets and targets require unlinking before
  individual deletion.
- Project duplication and backup v4 restore copy the files and remap
  all three link types to the new project. Version 1–3 backups remain
  readable. The current upload limit is 16 MiB per asset and the
  existing backup limit is 64 MiB total.
- Verified migration `c3ed0eea9a1b` → `8418ab2792b2` on a populated
  disposable database. Existing rows, schema verification, SQLite
  integrity and foreign-key checks passed.
- Disposable fixtures covered imports, links, relinking, independent
  copies and restore rollback. Passed 387 backend tests, 64 Vue tests,
  Vue type checking, the production build and Ruff. Pytest reported two
  dependency deprecation warnings. Chromium checked local preview, shot
  usage and removal protection at 390 px with synthetic HTTP fixtures.
  The fixture server stopped.
- Templates and named restore points follow the asset library.

## Approved context preview and handoff

- Breakdown previews approved facts for the selected scene with links to
  their Film Bible sources. It explains draft, stale, contradictory and
  overridden facts and shows when the preview reaches its size limit.
- Compare scenes within a screenplay to inspect confirmed quantities,
  notes, evidence and resolved locations. Missing information stays unknown.
- Disposable backend tests covered eligibility, stale entry and source
  approvals, comparison, ownership and preview limits. The shot plan,
  storyboard prompt input and approved-shot CSV matched before and after
  preview. The prompt test mocked the model.
- Passed 373 backend tests, 62 Vue tests, Vue type checking, the
  production build and Ruff. Pytest reported two dependency warnings.
  Chromium checked exclusions and scene differences at 390 px using
  synthetic HTTP fixtures. The temporary server was stopped.
- Review the [Breakdown walkthrough](BREAKDOWN.md#walkthrough-for-review)
  before starting the project asset manager.

## Optional local Breakdown suggestions

- **Suggest elements** requests structured LiteRT output for the selected
  scene only. The service reuses saved characters and resolved locations,
  checks verbatim source excerpts, keeps only grounded counts, and groups
  repeated names. Inferred items are labeled for review.
- Saving goes through the existing draft and link endpoints. Both recheck
  the scene snapshot. Generation and cancellation leave saved entries
  and approvals alone.
- Passed 369 backend tests, 60 Vue tests, Vue type checking, the production
  build and Ruff. Disposable tests used simulated model output for evidence,
  stale results, failed requests, cancellation and draft saves. Live LiteRT
  was unavailable at the loopback endpoint. No database migration was needed.
- Next is the [approved context preview](BREAKDOWN.md#b5--approved-context-preview-and-handoff).

## Manual Breakdown and Film Bible editing

- Breakdown and Film Bible support creating, editing and linking entries,
  recording scene quantities, notes and evidence, and recovering unsaved
  edits. Entry approvals and scene confirmations are separate. Changes to
  the approved entry or source evidence flag the scene use for review.
- Screenplay Comparison previews selected links and copies them to empty
  revision scenes as drafts. It preserves source approvals and existing
  shot plans. Version 3 backups preserve reviewed entry versions after ID
  remapping. Restore still reads v1 and v2.
- Verified Alembic `8efa4d2d7420` → `c3ed0eea9a1b` on a populated disposable
  database. Compared existing rows and checked the schema, SQLite integrity
  and foreign keys. Tested refusal to downgrade approved records.
- Passed 358 backend tests, 57 Vue tests, Vue type checking, the production
  build and Ruff. Chromium exercised editing, approval, revision carry
  and a v3 backup round trip against FastAPI on disposable data. Temporary
  servers stopped. Pytest reported two dependency deprecation warnings.
  Live model inference was outside these checks.
- B4 adds optional AI suggestions. [Implementation plan](BREAKDOWN.md#b4--optional-local-suggestions)

## Film Bible persistence, ownership and backups

- Added the Film Bible catalogue and scene links. Project-scoped APIs
  enforce ownership, prevent duplicate links, and reject stale edits.
  Deleting a linked entry reports the affected scenes.
- Archive preserves entries. Duplication and restore remap both entry
  and scene IDs. Empty catalogues retain version 1 backups. Version 2
  includes saved entries and links and validates references before restore.
- Verified Alembic `6309163b05f6` → `8efa4d2d7420` on a populated
  disposable SQLite database. Compared the original rows and checked the
  schema, integrity and foreign keys. Existing project databases were
  outside the migration test.
- Passed 340 backend tests, Ruff and documentation checks. Pytest reported
  two dependency deprecation warnings. Live LiteRT and Qdrant were outside
  verification.
- B3 adds manual editing, approval and revision carry through the workspace.
  [Implementation plan](BREAKDOWN.md#b3--manual-breakdown-and-film-bible-editing)

## Breakdown and Film Bible — read-only milestone

- Added Breakdown between Screenplay and Shot Planning. It uses the
  shared scene list and shows the scene's source text, resolved location,
  setting, time of day, and unreviewed character mentions.
- The Film Bible index groups saved character mentions and resolved
  locations across screenplays. It keeps revision sources separate,
  supports search and category filters, and retries failed reads individually.
- Vue tests cover navigation and draft guards, exact revision links,
  partial loads and retry, and empty projects. Chromium verified both
  views, cross-revision navigation, and six dock destinations at 390 px
  with synthetic data. The temporary server was stopped.
- Passed 54 Vue tests, Vue type checking, the production build,
  323 backend tests, and Ruff. Pytest reported two dependency
  deprecation warnings. Live inference and Tauri were outside verification.
- Next milestone for review is persistence, project lifecycle and backups.
  [Implementation plan](BREAKDOWN.md)

## Suite roadmap — planning handoff

- The [suite roadmap](plan.md#suite-roadmap) sets the new delivery order.
  Review the [two-scene walkthrough](BREAKDOWN.md#walkthrough-for-review)
  before approving B1, a read-only Breakdown and Film Bible index.
- The five-workspace build remains the implementation baseline. B2 proposes
  persistence and backup changes for separate review.
- Verified 42 local references including heading anchors. Whitespace checks passed.
  Application tests and live services are outside this documentation pass.

## Project navigation — Storyboard and Export

- The five dock capsules open the library and four project workspaces.
  Scene selection is shared across Screenplay, Shot Planning, and Storyboard.
  Back, Forward, and the dock use the existing draft safeguards.
- Storyboard shows the selected scene's approved shots and still-frame
  prompts. The disclosure under Shots remains available. Export reuses the
  project-wide approved-shot CSV and PDF downloads in playback order.
- Passed 52 Vue tests, Vue type checking, the production build, 323 backend
  tests, and Ruff. Chromium with disposable fixtures verified hover and
  keyboard-focus labels at 390 px, the Storyboard preview and empty state,
  and the Export workspace. The fixture server was stopped. Prompt and
  download UI tests used mocked responses. Live inference was outside this check.

## Shot Planning follow-up — Storyboard visibility

- Moved the Storyboard disclosure directly under the Shots heading. It
  remains visible while shots load, after a load failure, and when the
  selected scene has no approved shots.
- Passed 52 Vue tests, Vue type checking, and the production build. The
  storyboard still uses approved shots in playback order.

## Shot Planning follow-up — Establishing shots

- The generation prompt now gives a required wide opener priority over
  new-character introductions and emotional close-ups.
- The opening panel labels **Review establishing shot** and offers
  **Approve establishing shot** after a valid review. The existing approval
  rules still apply. Later shots wait for the required opener.
- Passed 323 backend tests, 51 Vue tests, Vue type checking, the production
  build, and Ruff.
- In a live local comparison on disposable copies, the previous prompt
  failed validation at Shot 5. The revised prompt produced nine validated
  drafts with a wide establishing opener. The original project database
  was read-only during verification.

## Storyboard prompts — collaborator handoff

- The existing prompt endpoint now uses the resolved scene location,
  interior or exterior, and time of day. Its instructions preserve the
  approved framing and continuity in a single still frame.
- Added a [sample JSON response](storyboard-prompt.example.json) and
  [handoff notes](ONESHOT.md#storyboard-prompt-handoff). The response schema,
  image adapter, and model settings stayed the same.
- Passed 322 backend tests and Ruff. Focused coverage includes conflicting
  location corrections, a changed time of day, and revoked approval during
  generation. The sample validates against the API response schema.
- Compared three synthetic shots in the existing Gemma runtime. The revised
  output used the corrected daylight location, preserved the close-up's
  left-hand prop, and described the dolly shot without movement directions.
  The check generated text in-process.

## Portable AI services 7 — Contributor setup verification

- Added the [Windows contributor guide](CONTRIBUTING.md) for fresh setup,
  gated downloads, custom model paths, offline reuse and shutdown.
- Cloned commit `bbef276` locally into a disposable directory with spaces
  and no existing workspace files. Setup installed the three locked uv
  environments and the Vue dependencies. Setup left the tracked tree clean.
- With external HTTP directed to an unreachable proxy and package managers
  in offline mode, the clone verified all three existing model files, served
  Vue and the projects API, and completed real embedding and Gemma requests.
  The smoke test used alternate ports, a fresh database, an isolated LLM
  cache and disabled knowledge seeding. Stopped all four process trees and
  confirmed their ports were clear. The existing models were unchanged.
- Passed all 318 backend tests, Ruff and the PowerShell setup and launcher
  checks from the clean clone. Pytest reported two dependency deprecation warnings.
- Fresh downloads of the model weights were outside the verified path.

## Portable AI services 6 — Startup diagnostics

- The existing diagnostics dialog distinguishes offline services, missing
  model files, invalid configuration, load failures and model or dimension
  mismatches. It shows relevant setting names without displaying upstream
  error text or local file paths.
- Both bundled services keep their liveness checks available after a model
  configuration error. Readiness responses report the failure category while
  preserving their existing 503 response body.
- Passed 318 OneShot backend tests, 49 Vue tests, Vue type checking and Ruff
  for OneShot and the changed service files. No test servers were started.
- EmbeddingGemma passed 33 tests including live embeddings, with all four
  readiness tests rechecked after narrowing configuration error handling.
  LiteRT LLM passed 28 tests with a simulated engine.

## Portable AI services 5 — Unified development setup

- Added `scripts/setup.ps1` for locked uv environments, pinned pnpm installation
  and model verification or downloads. `scripts/start-dev.ps1` now defaults to
  the bundled services and retains explicit external directory overrides.
- Setup verified all three existing model files in place. The launcher smoke
  test used alternate ports, an isolated database, test Vue copy and temporary
  LLM cache. Vue and its API proxy, 768-dimensional embeddings and a Gemma
  completion responded successfully. Stopped all four test process trees and
  verified the test ports were clear. Existing development processes continued running.
- Passed the offline PowerShell launcher tests, 313 backend tests, Ruff and
  `git diff --check`. Pytest reported two dependency deprecation warnings.

## Portable AI services 4 — Verified downloads

- Added a standalone uv command to download missing models from the pinned
  manifest. It checks existing files in place and publishes new files only
  after verifying their size and SHA-256. Interrupted transfers get up to
  three attempts, restarting the current file each time.
- Passed 14 offline downloader tests for retries, checksum failures,
  existing-file preservation, concurrent writes, pinned URLs and custom
  paths. The command also verified the three existing local model files
  without downloading or replacing them.
- Full backend suite passed with 313 tests and two dependency deprecation
  warnings. Ruff and `git diff --check` passed.

## Portable AI services 3 — Model manifest

- Added [models.json](../models.json) with pinned Hugging Face revisions,
  filenames, file sizes, SHA-256 checksums and access requirements.
- Compared all three entries against Hugging Face's published file metadata.
  A read-only check with uv verified that the three existing local files
  match the manifest. Verification downloaded metadata only.

## Portable AI services 2 — Model paths

- Bundled services resolve model files from OneShot's `models/` directory, a
  configured `ONESHOT_MODELS_DIR`, or per-file overrides. Missing paths are
  logged and model requests remain unavailable until the paths are corrected.
- Passed 29 embedding tests and 24 LLM tests via locked uv environments,
  including live EmbeddingGemma inference from the custom directory. A live
  Gemma 4 E2B completion passed using an explicit file path and a temporary
  runtime cache. Verification used in-process clients with no listening servers.

## Portable AI services 1 — Service import

- Added Git ignores for local models and downloaded artifacts, then copied the
  service source, tests, packaging files and uv locks into
  `services/embedding-service/` and `services/llm-service/`.
- Both services installed from their own uv lockfiles. Verified Git ignores
  model samples and local environments. The root launcher still defaults to
  the external service directories.
- Passed 26 EmbeddingGemma tests, including live 768-dimensional embeddings,
  and 20 LiteRT LLM tests. A separate live Gemma 4 E2B chat request passed
  with an isolated runtime cache. Checks ran in-process with no listening
  test servers. Pytest reported dependency and configuration warnings.
- OneShot backend Ruff and `git diff --check` passed. Applying OneShot's
  Ruff rules to the imported services flagged 21 existing findings. The
  imported files match their respective originals.

## Workflow cleanup 6 — Shot Planning and exports

- Shot editing and creation use the inspector. Draft rows keep Edit and
  Approve visible and group secondary actions under More. The header groups
  project-wide CSV and PDF downloads under Export approved shots.
- Passed 49 Vue tests, type checking, production build, Ruff and 299 backend
  tests with two dependency deprecation warnings. Backend tests checked
  approved-only playback order across scenes in both formats.
- Chromium loaded built files with mocked services. Checked recovery across
  scene switches, Save, Discard and Cancel with autosave off, focus return,
  both downloads and no write on an abandoned approved edit. Verified Save
  cleared the dock at five widths from 420 to 1280 px. No temporary server,
  live inference or native checks.
- Rechecked before publication. A pending shot save blocks navigation and
  exports, and a failed save keeps the editor open. Passed 49 Vue tests,
  type checking, the production build, 318 backend tests and Ruff.

## Workflow cleanup 5 — Production constraints

- Grouped project camera choices with completion feedback and confirmation.
  Scene overrides display the script number and distinguish saved defaults
  from local edits. Blocked generation and regeneration open project defaults.
- Passed 49 Vue tests, type checking, production build, Ruff and 299 backend
  tests with two dependency deprecation warnings.
- Chromium loaded the build directly with mocked responses at 420–1280 px.
  Saving a draft left generation blocked. Confirming enabled generation.
  Saving Scene 21 sent only the changed angle. Editing a lens limit blocked
  generation again. No temporary server, live inference or native checks.

## Workflow cleanup 4 — Scenes

- Search and filter sit above the scene list. Clear filters to reorder the
  full list. Moves save immediately and preserve script numbers. Navigation
  beside the heading and keyboard shortcuts respect the same filtered list.
- Grouped location and setting fields with save, recovery and reset controls.
- Passed 48 Vue tests, type checking, the production build, Ruff and
  299 backend tests with two dependency deprecation warnings.
- Chromium loaded the build directly with mocked responses at 420, 760, 900
  and 1280 px. Found Scene 21 by text, saved a location, navigated away and
  back, reordered it and switched to Shot Planning and back. Checked the
  selected row above the dock at 1280 × 768. No temporary server, live
  inference or native checks.

## Workflow cleanup 3 — Screenplay

- Empty projects show upload first. The active file and Analyze scenes
  stay together. Upload revision reveals a separate file picker. Matching
  filenames have distinct labels in both selection and comparison.
- Passed 48 Vue tests, type checking, the production build, Ruff and
  299 backend tests with two dependency deprecation warnings.
- Chromium loaded the production build with mocked responses. Uploaded and
  analyzed a script, added a same-named revision, compared a changed scene
  and returned to the original analysis. Checked search with no matches and
  widths from 420 to 1280 px with the inspector pinned. No live inference,
  native checks or temporary test server.

## Workflow cleanup 2 — Project Manager

- Grouped creation and restore in the header. Aligned search, sort and
  view controls. Project menus open above lower rows and close on focus
  loss, Escape, pin or download.
- Passed 48 Vue tests, type checking, production build, Ruff and 299 backend
  tests with two dependency deprecation warnings. Chromium loaded the built
  files directly with mocked API responses. Checked menus at 420, 760, 900
  and 1280 px, backup download, pin, search, opening and cancelling rename,
  creation with a script and resume. No live services or native checks.

## Workflow cleanup 1 — shared workspace

- Aligned project history, title and actions. Scene columns follow available
  space. The rounded dock has a dedicated strip above the window edge.
- The constraints inspector stays mounted when collapsed. Pin keeps it
  open across tools. Close and Escape clear the pin and restore focus.
- Passed 47 Vue tests, type checking, Vite build, Ruff and 299 backend tests
  with two dependency deprecation warnings. Headless Chromium used the built
  app and mocked data at 760, 900, 1024, 1180, 1280 and 1440 px. Verified
  Scene 21 selection, pinning, automatic collapse, Escape focus return and
  horizontal fit. No live inference, Qdrant or native desktop checks.

## Phase 8.1 Milestone 14

- Refined heading hierarchy, screenplay line length, and library spacing
  using the existing palette and fonts. Rounded workspace controls and
  history buttons reveal icon labels on hover or keyboard focus. The active
  workspace keeps its label visible.
- Verified the Shot Planning label expands on hover and keyboard focus in
  the browser. All 47 Vue tests, type checking, and the production build passed.

## Phase 8.1 Milestone 13

- Shot Planning has a collapsible storyboard for the current scene. It shows
  approved shots as text frames in playback order, independent of the shot
  list filter. The preview reads the existing plan and does not generate images.
- All 47 Vue tests and the production build passed. The storyboard test
  verified playback order, draft exclusion, and zero extra network requests.
- Each approved frame can generate a storyboard prompt through local LiteRT.
  The API validates the result and checks the approved shot again before
  returning it. Prompts stay in the open view. Failures leave the shot plan
  intact and can be retried from the frame.
- Prompt generation passed 298 backend tests, 47 Vue tests, Ruff, and the
  production build. Inference responses were mocked for verification.
- Generate image sends the approved frame's prompt to an optional loopback
  Stable Diffusion WebUI. Images stay in the open preview, and a failed
  request leaves the prompt, previous image, shot plan, and approvals intact.
- Image generation passed 299 backend tests, 47 Vue tests, Ruff, and the
  production build. The local WebUI was mocked in the integration test.

## Phase 8.1 Milestone 12

- Shot Planning exports the project's approved shots as CSV. Rows follow
  screenplay upload order, then director scene order and shot playback
  position. Drafts and shots from other projects are excluded.
- The API test checks playback order, an empty export, escaped spreadsheet
  formulas, and quoted text. The Vue workspace checks export error feedback.
- PDF uses the same approved-shot order and groups shots under scene headings.
  Verification checked PDF text order, pagination for long notes, and a
  rendered sample. All 46 Vue tests and the production build passed.

## Phase 8.1 Milestone 11

- Upload a revision as a separate screenplay. Compare two uploads from the
  same project to see added, removed, and changed scenes. Changed scenes show
  both versions. Comparison reads scene text and makes no project changes.
- Matching ignores whitespace and scene renumbering. Renamed or ambiguous
  repeated headings can show up as additions and removals.
- Select matched scenes to copy shot plans, production overrides, and
  location corrections into the revision. Copies require review and approval.
  Existing revision work blocks the entire copy. Original scenes stay intact.
- Verification passed 46 Vue tests, 11 screenplay API tests, and the
  production build with type checking.
- Carry-forward verification passed 296 backend tests, 46 Vue tests, Ruff,
  and the production build. The API test verified approval preservation and
  rollback when one selected destination already had work.

## Phase 8.1 Milestone 10

- Pin active projects from their card menu to keep them at the top. Resume
  opens the most recently viewed active project at its saved workspace,
  screenplay, and scene. Pins and position are stored in the browser profile.
- A fresh app mount resumed Scene 22 in Shot Planning. Pin ordering, all 45
  Vue tests, type checking, and the production build passed.

- The library downloads a versioned project backup containing saved screenplay
  files, analysis, scene order, constraints, and shots with approvals. Backups
  contain private project data and have a 64 MiB limit.
- Restoring a backup creates an active copy with new IDs and independent uploads.
  Browser recovery drafts and app settings are outside the saved project backup.
- An isolated API round trip restored a project after the original was deleted
  and checked that a malformed backup left no partial upload.
- Verification passed 295 backend tests, 45 Vue tests, the production build
  with type checking, Ruff, and the staged whitespace check.

## Phase 8.1 Milestone 9

- Coverage flags empty shot plans, missing or unapproved required establishing
  shots, unresolved locations, and analyzed characters absent from shot tags.
  It checks the full scene even when the list is filtered and makes no writes.
  The coverage check passed with the full suite of 44 Vue tests.

- **Undo last change** reverses the latest draft edit, add, duplicate, split,
  reorder, or deletion in the open scene. Reloading clears undo. The API rejects
  stale plans and changes to approvals. Split and delete recovery passed against
  SQLite test data, and the Vue shot tests verified the Undo action.

- Shot Planning filters all shots, drafts, and approved shots.
- Duplicate appends a manual draft to the scene and preserves the source
  shot's approval. The copy starts without an establishing designation.
- Add shot reuses the shot editor and recovers unfinished entries by scene.
  Creating a shot validates saved constraints and appends a draft. The API
  test verifies that the existing approved shot stays intact.
- Split divides a draft's duration between two adjacent drafts and preserves
  the total duration. The second part copies the editable description and
  action so the director can revise them. Approved shots cannot be split.
- Verification passed 34 shot API tests, 43 Vue tests, the production build
  with type checking, and Ruff.

## Phase 8.1 Milestone 8

- Screenplay selection can be searched by filename. Scenes can be searched by
  heading and screenplay text, then filtered by analysis status. Previous and
  Next follow the currently visible scenes. Alt + arrow keys provide quick
  navigation when focus is outside text inputs.
- Scene up/down controls persist director order separately from `scene_number`.
  Scene APIs return original screenplay numbering and ordering; the UI shows
  both the original scene number and its director position. The migration adds
  `scenes.director_order`; the existing live database was not migrated.
- Root ignores now cover nested `node_modules`, local `.env.*` files except
  `.env.example`, local config and log files.
- Verification passed 39 Vue tests, Vue type checking and production build,
  291 backend tests (two existing deprecation warnings), Ruff and
  `git diff --check`.

## Phase 8.1 Milestone 7

- Launch checks the local API and reports separate statuses for LiteRT LLM,
  EmbeddingGemma, and the cinematic knowledge index. Help → Service diagnostics
  shows results and runs checks again on request.
- The checks use model metadata, a fixed-text embedding, and a read of the
  existing Qdrant index. No screenplay text is used in the probes.
- Help → Open offline demo opens an isolated, read-only example screenplay and
  shot list. The demo needs no live API, model service, or project database.
- Verification passed 38 Vue tests, 288 backend tests with two existing
  deprecation warnings, Vue type checking and production build, Ruff, and
  `git diff --check`. The live LiteRT model check passed. EmbeddingGemma returned
  768 values on a direct request, but the Python diagnostic probe timed out.
  Qdrant checks used temporary data. The running FastAPI service was not restarted.

## Phase 8.1 Milestone 6

- File, Edit, View, and Help share commands with Ctrl+K command search.
  Help lists shortcuts and shows the OneShot version.
- Ctrl+S saves recovery drafts. Applying shot edits and confirming constraints
  still require their own buttons.
- Basic icons and tooltips cover application menus, workspace navigation,
  project settings, constraints, and library views. Text labels remain visible.
- Verification passed 35 Vue tests, 286 backend tests with two existing
  deprecation warnings, Vue type checking and production build, Ruff, and
  `git diff --check`. Native Tauri and browser-reserved shortcuts were not
  exercised.

## Phase 8.1 Milestone 5

- Project Settings edits the project name and description. Clearing the
  description removes it. The details form uses local draft recovery and
  autosave.
- Project Settings opens existing production defaults in the constraints
  inspector, where applying defaults still requires Save and confirm.
- The project PATCH accepts an optional description. Name-only updates
  preserve the description. No database migration is needed.
- Verification passed 35 Vue tests, 286 backend tests with two existing
  deprecation warnings, Vue type checking and production build, Ruff, and
  `git diff --check`. The workspace test verified focus on the defaults
  inspector. Native Tauri and live inference were outside this check.

## Phase 8.1 Milestone 4

- Autosave defaults on. Change it under File → App settings.
  Edited forms save to local recovery storage. Explicit confirmation and
  applying shot edits still use their existing buttons.
- With autosave off, in-app transitions that would drop edits offer Save,
  Discard, and Cancel. Save stores a recovery draft. Discard returns the form
  to its last saved draft or its original values. Browser tab close uses the
  browser's built-in warning. Native quit handling belongs to Tauri integration.
- Verification passed 34 Vue tests, 285 backend tests with two existing
  deprecation warnings, Vue type checking and production build, Ruff, and
  `git diff --check`. Native Tauri and live inference were outside this check.

## Phase 8.1 Milestone 3

- Save draft stores editable form values on the current browser origin. Reopening
  a form restores its saved draft. File selections must be chosen again.
- Recovery does not write approved shots or confirmed constraints. A changed
  record blocks applying its recovered draft. Unavailable shot edits can be
  reviewed and discarded from the scene shot list.
- Shot responses include the existing creation timestamp so reused SQLite IDs
  can be distinguished during recovery. The database requires no migration.
- Workspace drafts include the project's creation timestamp in their storage
  scope. A new project does not inherit drafts when SQLite reuses an ID.
- Verification passed 31 Vue tests, 285 backend tests with two existing
  deprecation warnings, Vue type checking and production build, Ruff, and
  `git diff --check`. Live LiteRT, Qdrant, and native Tauri were not exercised.

## Phase 8.1 launch — 2026-12-23

- The director manually verified the Vue workflow and approved retiring the
  temporary HTML harness. FastAPI serves the API without the old static mount.
  After a restart, the live API returned 404 for `/ui/` and the Vue proxy
  returned 200 for the project catalog. The Python wheel and source distribution
  exclude the old assets. The wheel includes all six RAG seed files. The cleanup
  passed 285 backend tests with two existing deprecation warnings, 25 Vue tests,
  Ruff, type checking, the Vue build and the Python package build.

- Vue supports scene constraint overrides and location correction, shot editing,
  draft order and deletion, opening review, approval and protected regeneration
  for a scene or screenplay. The live walkthrough opened the edit dialog, scene overrides and
  regeneration preview without saving changes or running generation.
  All 25 Vue tests, 294 backend tests, type checking, the production build
  and Ruff passed.

- The launch project manager provides All Projects and Recent collections,
  search, sorting and grid/list views. Its catalog endpoint returns counts
  and recorded activity without loading screenplay text. Progress shows
  scenes with saved shots. Cover art is decorative. New Project can upload
  a screenplay and opens the project directly. Rename and name-confirmed
  deletion are available.
  Eleven Vue tests, 290 backend tests, type checking, the production build and
  Ruff passed. Edge previews used disposable fixture projects.

- The project manager stores archived projects in a separate collection and
  restores them to the active library. Duplicate copies saved screenplay files,
  analysis, constraints, shot order and approvals into an independent project.
  Migration `06e1ffb38d80` was rehearsed on a disposable copy, then applied to
  the approved local database after a verified backup. All original row values
  matched the backup. SQLite integrity, foreign keys and Alembic checks passed.
  FastAPI restarted successfully. Live archive, restore and duplication worked
  against a disposable project, which was removed along with its copy and
  uploads. The Vue proxy served the live catalog. Twelve Vue tests, 294 backend
  tests and Ruff passed. The backend tests reported two deprecation warnings.

- The shared Vue shell has File and View menus at the upper left and solid
  workspace capsules at the bottom center. New Project opens a dialog from
  the library or File menu. Creating a project updates the library while
  leaving the current workspace open. The Vue suite passed 10 tests and the
  production build passed. Edge previews used disposable fixture data.

- Milestone 2 adds a persistent project workspace with Screenplay and Shot Planning
  views. Back and Forward revisit those views while keeping the current scene.
  The library retains the open project during the session. Opening another project
  guards unsaved constraint edits. Recovery and autosave remain later milestones.
- A Vue integration test follows Scene 21 into Shot Planning, switches to Scene 22,
  then goes Back and Forward. It also verifies returning from the library without
  reloading the workspace and canceling a project switch with unsaved edits.
  Nine Vue tests, 289 backend tests, type checking, the production build and
  Ruff passed. The backend suite reported two existing deprecation warnings.
  Workspace navigation used browser component fixtures. Native Tauri launch
  and live inference were outside this check.

- The project header and blocked shot generation both open the production
  constraints inspector. It opens automatically when confirmation is needed
  or the initial load fails. Closing it keeps edits in memory for the open
  project. Escape returns focus to the opener when available.
- Edge checked the inspector at 1280 px and 430 px with a disposable fixture.
  Eight Vue tests, 26 backend tests, type checking, the production build and
  Ruff passed. Native Tauri and live shot generation were not exercised.

- Vue can save and confirm project production constraints before generating
  shots. The form preserves saved guidance and leaves existing scene overrides
  in effect. The HTML backup still supports scene override editing. Seven Vue
  tests, 26 backend tests, type checking, the production build and Ruff passed.

- Expanded analyzed scenes in Vue show saved shots and can generate a first
  list when production constraints are confirmed. Vue displays generation and
  constraint warnings. Shot
  replacement, editing and approval are outside this increment. Six Vue tests,
  47 backend tests, type checking, the production build and Ruff passed.
  Verification used fixtures without live inference or retrieval.

- Vue runs the existing screenplay analysis pipeline with shot generation
  disabled. Expand an analyzed scene to read its characters, actions, dialogue
  and narrative context. Verification uses HTTP and LiteRT fixtures.

- Vue project pages accept PDF, DOCX and TXT uploads and display scenes for the
  selected screenplay. The upload component test uses mocked HTTP responses.
  The screenplay API and HTML backup tests passed (23 tests, two existing
  deprecation warnings). Ruff passed. No live model calls or uploads to local
  user data were made during verification.

- The development launcher starts both model services, the API and Vue.
  PowerShell syntax validation passed. Vue lists, creates and opens projects
  through the local Vite proxy. Component tests, type checking and the browser
  build passed. The backend suite passed 289 tests with two deprecation
  warnings, and Ruff passed. The HTML backup remains at `/ui/`. The four services were not
  started together for this check.

- [Vue and Tauri setup](../frontend/README.md). Edge at 800 × 500 showed the
  centered OneShot title. One Vitest test, vue-tsc and Vite production build passed.
- Native config parsed. Rust and MSVC unavailable, so desktop launch, Cargo.lock
  generation and native build remain pending.
- uv lock check and build passed. Wheel includes all three harness assets and
  six seed files. Ruff passed and 14 UI tests passed with two deprecation warnings.
  No full suite or live services for this isolated scaffold and packaging change.

## Production improvements — 2026-12-23

1. IMP-04 checks project ownership, protects uploaded files and enforces constraint uniqueness.
   See the [SQLite measurements](#sqlite-measurements) below.
2. IMP-01 requires a one-time director review of existing project settings before generation.
   An empty lens or movement list explicitly permits unrestricted choices. Unanswered fields
   do not count. Scene overrides cannot replace project confirmation.
3. IMP-02 tracks first appearances separately for interiors and exteriors. Review existing
   opening shots in Shots. Confirm a qualifying shot or insert an opening draft and approve
   it first. Correct ambiguous locations in Scenes. Later approvals survive an opener edit.

The approved working database passed a backup rehearsal and upgrade from
`2c15da0d7f80` to `6eebad2226be`. Schema, integrity, foreign keys, every prior
column value, playback order and unclassified legacy states were verified.
See [migration instructions](MIGRATIONS.md) for other installations.

Ad hoc Chrome checks against mocked APIs covered project switching, explicit
unrestricted choices, inherited values, review, insertion and approval gates.

### Local synthetic evaluation

Run `uv run --locked --extra dev python tests/live_production.py` with local
LiteRT services running and the seeded Qdrant folder idle. The evaluator copies
the store into a temporary directory and uses an in-memory project. It permits
35mm and 50mm lenses, static movement and neither high nor low angles.

| Scene | Opener required | Flagged opener | Shots saved | Seconds |
| --- | --- | --- | ---: | ---: |
| Exterior station, day | Yes | Yes | 4 | 137.41 |
| Interior station hall | Yes | Yes | 2 | 87.44 |
| Exterior station, night | No | Yes | 2 | 78.86 |

The first run accepted eight shots without structured warnings or candidate
rejections. The return visit allowed an optional establishing shot. Manual
inspection found one prohibited high-angle description despite a permitted
structured field in the interior opener. A regression test reproduced the issue.
The prompt now calls for consistency, and validation rejects explicit high- or
low-angle camera descriptions that conflict with the director's settings.
This check recognizes specific phrases. Directors still review the meaning
of the description and spatial orientation. These trials used initial generation.
Rollback and protection against silent replacement were tested offline.

After the fix, a separate live retest of the interior scene produced one
flagged wide opener in 57.01 seconds with no warnings. Its description
identified the station hall, ticket counter and clock without conflicting
camera directions. Only this scene was rerun with the revised prompt.

### SQLite measurements

Run `uv run --locked --extra dev python tests/profile_projects.py` on synthetic
in-memory SQLite data. Each project has 100 scenes, 1,000 shots, one default and
100 scene overrides. No real uploads or inference. One run per configuration,
in milliseconds. Baseline is commit 8de9c39. Times vary by cache and machine.

| Operation | 1 before | 1 after IMP-04 | 20 before | 20 after IMP-04 | Statements before → after |
| --- | ---: | ---: | ---: | ---: | ---: |
| List projects | 1.47 | 1.61 | 1.09 | 0.96 | 1 → 1 |
| List scenes | 3.25 | 3.25 | 2.60 | 2.29 | 1 → 1 |
| Resolve constraints | 2.27 | 3.17 | 2.03 | 2.12 | 2 → 2 |
| Ordered shots | 1.74 | 1.87 | 1.35 | 1.25 | 1 → 1 |
| Earlier scene context | 5.10 | 5.10 | 5.74 | 5.37 | 2 → 2 |
| Delete one project | 44.76 | 8.66 | 45.39 | 7.83 | 11 → 10 |

EXPLAIN QUERY PLAN showed temporary sorting on scene listing and prior scene
lookup. The new screenplay and scene order index removes those sorts. Deletion
uses bulk statements but ownership checks scan scene and constraint references.
Revisit these scans if storage grows materially beyond the measured sets. Shot
ordering still sorted within a scene at IMP-04. Keep SQLite and explicit child cleanup.

#### IMP-02 follow-up

The playback index now serves ordered shot reads without temporary sorting.
The scene context query uses one ordered projection instead of two full-row reads.
Building the first-visit map for all 100 scenes took one query at each size
(7.73 and 8.97 ms). Context took 5.61 and 5.17 ms. These separate timings
overlapped other checks and are not directly comparable with the baseline.

## Phase Summary

| Phase | Name | Status | Notes |
|-------|------|--------|-------|
| 1 | Backend Foundation | DONE | FastAPI app, SQLite/SQLModel, schemas, config, /health, projects CRUD, tests |
| 2 | Document to Scene Extraction | DONE | PDF/DOCX/TXT ingest, scene detection, persistence, services, API, tests |
| 3 | Structured Scene Understanding | DONE | LLM detection + typo tolerance, validated analysis, full pipeline, UI buttons, migration, tests |
| 4 | Scene to Shot Segmentation | DONE | Shot + ProductionConstraints models, generator, validation, continuity, constraint merge, endpoints, pipeline hook, tests |
| 5 | Shot Editing and Validation | DONE | PATCH/DELETE/reorder/approve, draft renumbering, continuity rebuild, 22 new tests |
| 6 | Cinematic Knowledge / RAG | DONE | M6.1–M6.6 complete: LiteRT-only embeddings, 101-chunk corpus, Qdrant local store, idempotent ingest, retrieval layer + strict pipeline integration with prompt augmentation; live evaluation: golden hit-rate 1.0, k=5 baseline 14 shots / 0 rejections / 0 warnings / 100% constraint adherence |
| 7 | Storyboard Generation | NOT STARTED | — |
| 8 | Desktop frontend | IN PROGRESS | Vue browser workflows verified. Tauri packaging remains pending. |

---

## Phase Details

### Phase 1 — Backend Foundation (DONE)

Implemented:
- Project structure (`src/oneshot/`) with `api/`, `services/`, `parsers/`, `ai/`
- FastAPI app + lifespan DB init + `/health` endpoint
- SQLModel persistence models: `Project`, `Screenplay`, `Scene` (`db_models.py`)
- Pydantic API schemas incl. Shot enums (`schemas.py`)
- Config via env vars (`config.py`), SQLite setup (`db.py`)
- Projects CRUD: create, list, get, delete (hard delete cascades screenplays/scenes/shots/constraints + uploaded files)

### Phase 2 — Document to Scene Extraction (DONE)

Implemented:
- PDF (PyMuPDF), DOCX (python-docx), TXT extractors behind unified `parsers/document.py`
- Scene heading detection + line classifier (heading/action/character/parenthetical/dialogue)
- Upload endpoint auto-extracts text and detects scenes
- Screenplay + scene persistence and retrieval endpoints
- Tests: parsers, scene detector, screenplay service, API

### Phase 3 — Structured Scene Understanding (DONE)

Implemented:
- LLM abstraction is provider-selectable: LiteRT (default, local) via the
  `litert_llm_service`/`embeddinggemma-service` HTTP services, plus Ollama,
  Gemini API, and Hugging Face as config-driven alternatives (`ai/llm.py`,
  config, `/health`); per-call provider override via `?provider=` query param
- LLM scene detection with typo tolerance + merging of new scenes into the
  regex-detected set, ordered by document position (`ai/scene_detector_llm.py`,
  `services/scene_service.detect_scenes_llm_and_merge`)
- Structured scene analysis returning validated Pydantic output
  (`SceneAnalysisResult`: characters/actions/dialogue/narrative_context) — spec §9
- `Scene` table columns via Alembic migration `5e95762f5fcc` (characters,
  actions, dialogue, narrative_context, analyzed)
- Endpoints: `POST /scenes/{scene_id}/analyze`, `GET /scenes/{scene_id}`,
  `POST /screenplays/{id}/detect-scenes`, `POST /screenplays/{id}/full-pipeline`
- Full-pipeline orchestration service (`services/pipeline_service.py`)
- Environment config: `.env` + `.env.example`, `python-dotenv`; `HF_TOKEN`
  configured by user for online dev path
- Temp UI updated: per-scene **Analyze**, per-screenplay **LLM Detection** and
  **Full Pipeline →** buttons, analyzed-data display, loading/error handling
- Tests: `tests/test_scene_analysis.py` (9 tests) — detection, typo tolerance,
  review for new scenes, targeted analysis, invalid JSON fallback,
  persistence, full pipeline, provider passthrough. Suite: 56 passed, ruff clean.

### Temp UI (minimal test bench) — YES

Per spec §12, a rough UI was added purely to make testing/demo easier. Not part of
Phase 8 (frontend).

- Static HTML/CSS/JS served by FastAPI at `/ui` (`src/oneshot/ui/`)
- Covers Phase 1–2 workflow: create/select project → upload screenplay
  (PDF/DOCX/TXT) → view detected scenes (expandable raw text)
- Header chip reads `/health` to show current LLM provider/model
- Zero new dependencies, no build step
- Tests: `tests/test_api_ui.py` (3 tests: index, assets, API non-regression)

### Phase 4 — Scene to Shot Segmentation (DONE)

Implemented:
- `Shot` + `ProductionConstraints` DB models; `Scene`/`Screenplay` character lists
  moved to JSON columns (migration `4e619e382aba`; sqlite needs `render_as_batch=True`)
- `ai/shot_generator.py` — calls LLM with injected JSON scene + constraints +
  schema, parses response, validates each shot against `AIShotData`
- `ai/llm.py.generate(..., json_schema=...)` threaded through all 4 providers
  (gemini response_schema, ollama json format, litert/HF json_object)
- `services/shot_service.py` — validation (enums, lens/movement vs constraints,
  character warnings, duration 1-120s), auto continuity notes between adjacent
  shots, persistence, effective (merged) constraints, batch generation w/ progress
- Constraint semantics: project defaults + per-scene field-level overrides; NULL
  columns mean "inherit"; violations excluded + reported in `warnings` (409 on
  re-generation unless `replace_existing=true`; approved shots never deleted)
- Endpoints: `POST /shots/generate`, `GET /shots/{shot_id}`,
  `GET /scenes/{scene_id}/shots`, `POST /screenplays/{id}/generate-shots` (+ SSE
  stream), `PUT`/`GET` project + scene constraints; full pipeline gained
  `generate_shots`
- Tests: shot generator, validation, continuity, constraint merge, shots API,
  constraints API, batch/stream, pipeline integration. Suite: 117 passed, ruff clean.
- Temp UI: **redesigned to a single-page workspace** (replaces the 5-step wizard)
  — project/screenplay picker left rail; Pipeline | Scenes | Shots | Constraints
  tabs; live **activity console** (current-task card with % and elapsed mm:ss
  timer + timestamped log, persisted to sessionStorage, SSE progress streams in
  real time); disabled buttons show an instant hover tooltip with the reason
  ("No scenes detected — run the pipeline first."); empty states get a contextual
  CTA. `/ui` assets now served with `Cache-Control: no-cache` via ASGI middleware
  to prevent stale `app.js`. (Verified live: /ui + assets 200 with no-cache.)

### Phase 5 — Shot Editing and Validation (DONE)

Implemented:
- `PATCH /shots/{shot_id}` — partial edits via `ShotUpdate`; `status` intentionally
  ignored (approval has its own endpoint); structural errors → 400, constraint
  violations → 409, no partially-applied updates (session rollback)
- `DELETE /shots/{shot_id}` — drafts only; approved shots return 409; remaining
  drafts renumbered contiguously after the highest approved number
- `PUT /shots/{shot_id}/reorder` — path shot identifies the scene; body must be a
  permutation of that scene's drafts; foreign-scene shots → 400, unknown → 404,
  approved shots cannot be reordered (400); approved numbers preserved
- `POST /shots/{shot_id}/approve` — reuses `validate_shot` (structural + constraint
  rules); already approved → 409
- Continuity: stale `[auto]` notes stripped and rebuilt after delete/reorder;
  `ref` values stay consistent because they are derived in `to_schema`
- New domain error `InvalidDataError` mapped to 400 in `api/errors.py`
- Tests: 22 new tests in `tests/test_api_shots.py`, incl. invalid update (400),
  constraint conflict (409), approved protection, reorder/continuity, and the
  generate → edit → delete → reorder → approve → retrieve workflow

### Phase 6 — Cinematic Knowledge / RAG (COMPLETE)

M6.6 — Backend stabilization (2026-12-21, 238 tests passed)

- Replacements validate before deletion and commit per scene. A changed scene or
  stale confirmation blocks replacement. Earlier successful scenes stay saved.
- Saved edits require reapproval. Manual edits, reordered drafts and drafts with
  unknown history require confirmation. A batch uses one preview for all scenes.
- Initial generation can retain valid candidates. Replacement rejects empty or
  partially invalid results. A write transaction checks the snapshot again after
  inference. Streamed batches stop at the first failure without a completion event.
- The preview distinguishes manual changes from unknown legacy history.
  Reordering protects moved drafts. Unchanged order leaves markers intact.
- [Migration 2c15da0d7f80](MIGRATIONS.md) passed isolated tests and a rehearsal
  on a backup copy. The approved local database was upgraded. Integrity, schema,
  Alembic revision, every prior row and NULL legacy markers were verified.
- The temporary UI passed ad hoc Chrome checks with mocked APIs for cancellation,
  reapproval, long lists, stale selection and interrupted batches. Live model
  evaluation was not repeated. The Phase 4 backup remains in prior Git history.

M6.1 — LiteRT standardization + embedding foundation (DONE, approved):

- `ai/llm.py`, `config.py`, `/providers`, and route query params are LiteRT-only.
  Gemini/Ollama/Hugging Face/Nomic settings and implementations removed;
  `.env.example` updated. Only Gemma 4 E2B (`:8101`) + EmbeddingGemma 300M
  (`:8100`) remain.
- Embeddings pinned: signature `litert/embeddinggemma-300m`, dimension 768.
  `rag/embeddings.py` validates payloads, L2-normalizes, batches in order with
  bounded concurrency, and raises `EmbeddingModelError` (explicit re-ingestion
  required) on any identity/dimension mismatch.
- Verified live against the local services: 768-dim unit-norm vectors, first
  embedding call 7.2s, 2-item batch 13.7s, LLM reply 4.0s.
- Tests: **169 passed**, 2 pre-existing deprecation warnings, ruff clean
  (new `tests/test_rag_embeddings.py`; provider tests pruned/updated).
- Known constraint: local embedding latency (~7s/call) dominates corpus
  ingestion and adds latency per retrieval query; tracked for M6.2/M6.5.

M6.2 — Knowledge schema, seed corpus, Qdrant store, ingest (DONE, approved):

- `rag/knowledge.py`: `KnowledgeCategory` enum + `KnowledgeChunk`
  (`category`, `title`, `body`, `tags`, `attributes`) with derived
  `chunk_id = "{category}:{slug(title)}"`; loads/validates every JSON file in
  `rag/seed/`, rejects duplicate ids, and hashes the canonical corpus
  (`corpus_sha`).
- Seed corpus (101 chunks, `corpus_sha=b3e44066…`): shot_type 22,
  composition 20, camera_technique 18, lens 15, movement 14, continuity 12.
  Written as practical rules (when to use, what goes wrong), not filler.
- `rag/store.py`: replaceable `QdrantStore` wrapper over `qdrant-client`
  (local-file default under `data/qdrant`, HTTP optional). Point ids are
  `uuid5(namespace, chunk_id)` so re-ingestion is an idempotent upsert.
  Dimension/signature mismatches raise `CollectionMismatchError`; a locked
  local folder raises `VectorStoreError` with an actionable message.
- `rag/ingest.py`: embeds via M6.1 `rag/embeddings.py`, validates count and
  dimensions **before** any destructive step, skips when every stored payload
  matches the current signature + corpus sha, refuses signature drift unless
  `--force`, and exposes `seed_knowledge_if_needed()` + a
  `python -m oneshot.rag.ingest` CLI.
- `main.py` seeds an empty collection in a background lifespan task; failures
  log a warning and never block startup.
- 27 new tests (`test_rag_knowledge.py`, `test_rag_store.py`,
  `test_rag_ingest.py`) covering schema/checksum determinism, local persistence
  and folder locking, idempotent skips, signature drift, dimension mismatch,
  force-rebuild safety, and lifespan auto-seed. Suite **196 passed**, ruff clean.
- Windows qdrant-local quirk: `delete_collection()` leaves the collection's
  SQLite handle open, so a same-name recreate silently reuses old vectors
  (`ValueError: could not broadcast input array ...`). Workaround:
  `gc.collect()` then remove `<storage>/collection/<name>` before recreating.
- Known constraint: local embedding latency (~7s/call) makes a full corpus
  ingest take ~12 minutes; `RAG_EMBED_CONCURRENCY` cannot speed it up because
  the LiteRT service serializes requests.

M6.3–M6.5 (done 2026-12-16): see `docs/plan.md` Phase 6 milestones. Live
evaluation with real LiteRT services on `sample_screenplay.txt`:
golden-set hit-rate@k = 1.0 for k=1/3/5/10 (expected chunk ranked #1 every
time); k=5 baseline generated 14 shots across 4 scenes with 0 rejections,
0 validation warnings, 100% constraint adherence (lens/movement/angle);
retrieval 3.5–3.6s per scene, generation 48.8–68.2s per scene. Top-k sweep
on scene 1 (k=1/3/5/10) produced identical shot coverage and 0 warnings;
default stays `RAG_RETRIEVAL_TOP_K=5` (embedding cost is fixed, search 27ms).

---
## Issues & Decisions Log

| Date | Phase | Area | Issue | Resolution |
|------|-------|------|-------|------------|
| 2026-09-12 | — | spec | RAG requirement level unclear | Decided: RAG is **mandatory** in shot generation; QLoRA fine-tuning is **optional**. Updated `docs/ONESHOT.md` + `docs/plan.md`. |
| 2026-09-12 | — | docs | `ONESHOT.md` / `plan.md` at root | Moved to `docs/` folder; `AGENTS.md` paths updated. |
| 2026-09-12 | 3 | ai | LLM layer only supported local Ollama; HuggingFace raised NotImplementedError | Implemented online HF provider (text + embeddings) and per-call provider choice. Dev uses HF online, deployment stays local Ollama (Gemma 4 E4B). |
| 2026-09-12 | 3 | config | HF "gemma-4-e4b" model id is a placeholder | Resolved 2026-09-13 — default is now `google/gemma-3-4b-it` on the Inference Providers router. |
| 2026-09-12 | 3 | config | Online provider requires secret | `HF_TOKEN` env var required; clear RuntimeError raised if missing. No secrets committed. |
| 2026-09-12 | 3 | config | No `.env` support; user could not set provider/token without editing code | Added `python-dotenv`, `load_dotenv()` in `config.py`, committed `.env.example` template, gitignored `.env`; user configured `HF_TOKEN`. |
| 2026-09-12 | — | ui | Testing backend via curl only was slow | Added minimal temp UI at `/ui` (Phase 1–2 workflow, health chip). Served by FastAPI, no build step (`tests/test_api_ui.py`). |
| 2026-09-12 | — | test | Async tests failed ("asyncio not supported") | Enabled `asyncio_mode = "auto"` in `pyproject.toml`. Test suite: 44 passed, ruff clean. |
| 2026-09-12 | 3 | api | `POST /scenes/analyze` accepts raw `text` string and returns hardcoded "todo" scene | Fixed — now `POST /scenes/{scene_id}/analyze`: runs analysis, validates, persists. |
| 2026-09-12 | 3 | db | `Scene` table lacks characters/actions/dialogue/narrative_context | Fixed — Alembic migration `5e95762f5fcc` adds columns; migration applied to dev DB. |
| 2026-09-12 | 3 | services | `scene_service.analyze` only delegates, no validation or DB write | Fixed — validates `SceneAnalysisResult` and persists to Scene row. |
| 2026-09-12 | 3 | ai | `scene_analyzer` returns raw dict, not validated Pydantic output | Fixed — `analyze_scene` returns validated `SceneAnalysisResult`. |
| 2026-09-12 | 3 | detect | LLM-recovered new scenes were indistinguishable from regex scenes | Fixed — detection returns `type:new/regex/none`; new scenes merged into DB ordered by first line. |
| 2026-09-13 | 3 | ui | Temp UI had no way to run LLM features | Fixed — per-scene Analyze + per-screenplay LLM Detection / Full Pipeline buttons with analyzed-data cards. |
| 2026-09-13 | 3 | test | Merge test failed: new scene (INT. OFFICE - DAY) sorted after existing scenes | Fixed — renumber/correct scenes by document position of first line. |
| 2026-09-13 | 3 | error | UI buttons returned 500 on any LLM failure | Root cause: `.env` model name (gemma4:4b) didn't match installed model; unhandled httpx errors bubbled as 500. Fixed: model name corrected, routes now map errors (NotFound=404, provider HTTP/connect errors=502, missing token=503) via `api/errors.py`. |
| 2026-09-13 | 3 | provider | Default provider switched to **Hugging Face online** (`LLM_PROVIDER=huggingface`) | Verified end-to-end (generate / detect-scenes / analyze / embed). Embeddings kept consistent at 768 dims. |
| 2026-09-13 | 3 | config | Legacy `api-inference.huggingface.co` is retired; `google/gemma-4-e4b` and old nomic embedding id are invalid | Migrated to the **Inference Providers router** (`https://router.huggingface.co`): chat via `/v1/chat/completions`, embeddings via `/hf-inference/models/{model}/pipeline/feature-extraction`. LLM default `google/gemma-3-4b-it` (gemma-4 models on the router are reasoning-heavy, unsuitable for strict JSON fields); embedding default `BAAI/bge-base-en-v1.5` (768-dim, matches nomic/nomic-embed-text). |
| 2026-09-13 | 3 | parse | LLM wraps JSON in markdown code fences | Added `ai/json_output.parse_json` used by scene detector + analyzer to strip fences before `json.loads`. |
| 2026-09-12 | 4/5/7 | api | Shot generate/update, export endpoints are stubs returning "todo" data | Shot generate + shot list/get implemented in Phase 4 (2026-09-24); update/delete/approve completed in Phase 5. Export remains a stub. |
| 2026-09-24 | 4 | db | Shot + ProductionConstraints tables and JSON columns (Scene/Screenplay character lists) | Migration `4e619e382aba`; sqlite batch mode enabled (`render_as_batch=True`) because JSON column type alters need table rebuild. |
| 2026-09-24 | 4 | ai | LLM provider JSON output | `json_schema` threaded through all providers (gemini response_schema, ollama format=json, litert/HF response_format json_object) + Pydantic post-validation never bypassed. |
| 2026-09-24 | 4 | constraints | Partial per-scene override wiped project defaults (whole-row write + non-null defaults) | Nullable DB columns + `model_dump(exclude_unset=True)` writes + `_constraints_to_dict` skips NULLs; `effective_constraints` merges defaults → project → scene per field; GET endpoints return merged result. |
| 2026-09-24 | 4 | api | Fake 502 in `test_generate_shots_conflicts_without_replace` (missing LLM mock) | Added `_mock_shots(monkeypatch)` in the conflict test; suite 117 passed, ruff clean. |
| 2026-09-25 | 4 | ui/back | Constraint fields couldn't be "un-overridden" (nullable schema needed for inherit) | Made 4 `ProductionConstraints` fields nullable; temp UI step 5 "Shots" added (constraints forms, per-scene + batch generation via SSE, pipeline `generate_shots` toggle). Suite 120 passed, ruff clean. |
| 2026-09-25 | 4 | ui | User: buttons greyed out with no reason; no visibility into what the system is doing after clicking; wizard flow too hidden | **Redesigned temp UI to single-page workspace** (Pipeline/Scenes/Shots/Constraints tabs) with live activity console (task %, elapsed timer, SSE progress, history log persisted to sessionStorage) and hover tooltips on disabled buttons explaining why. `/ui` served with `Cache-Control: no-cache` (ASGI middleware) to stop stale-app.js confusion. Suite 121 passed, ruff clean. |
| 2026-09-25 | 4 | ui | Console showed `api is not defined (0.0s)` — whole UI broken after redesign | The `api()` fetch helper was accidentally dropped during the app.js rewrite (20+ call sites, no definition → ReferenceError). Restored verbatim next to `jsonRequest`; added a `test_api_ui` regression asserting `function api(` exists. Suite 122 passed, ruff clean. |
| 2026-09-25 | 1 | api | No way to delete a project | Added `DELETE /projects/{project_id}` — hard delete with explicit child-first cascade in new `services/project_service.py` (constraints → shots → scenes → screenplays → project using table FKs directly, since SQLite FK enforcement is off) + best-effort removal of uploaded source files (guarded to UPLOAD_DIR). Projects list now has a per-row ✕ Delete button (browser `confirm()`, activity-console task log, full workspace reset when the selected project is deleted). Suite 126 passed, ruff clean. |
| 2026-09-25 | 4 | ai | Shots tab returned `502 LLM provider unreachable` after ~180.2s when generating | Root cause: LiteRT on-device decodes ~10 tok/s; a shot list needs 2.5-4k output tokens → 4-10 min, but `httpx.Timeout(180.0)` was hard-coded (ai/llm.py). Fixed: `LLM_TIMEOUT_SECONDS` (default 600, config.py), shot generation capped at `SHOT_MAX_TOKENS` (3072), and `TimeoutException` now maps to **504** ("raise LLM_TIMEOUT_SECONDS or use a faster provider") instead of the misleading 502 (kept for true connection errors). Suite 129 passed. |
| 2026-09-25 | 4 | ai | Live shot generation failed `Shot 1 failed validation: shot_type Field required` even after timeout fix | The model reliably emits `"type"` instead of `"shot_type"` (all other keys match). Added a minimal key-aliasing pass before `AIShotData.model_validate` (type→shot_type only); value validation stays strict (genuine enum/value errors still fail). Verified live end-to-end on dev DB scene 5: analyze 17.9s → generate 93.6s → 4 shots persisted with `[]` warnings. Suite 131 passed, ruff clean. |
| 2026-09-25 | 4 | feature | User: human-friendly shot grammar; establishing shot when location changes (incl. first scene); emotional Close-Up; Extreme Close-Up for character intro/tension; constraints next to shots; ask constraints before generation with Skip | **Prompt** (`prompts.py`): plain-English language-style block + cinematography rules (establishing / emotional Close-Up / ECU intro ≤2 per scene) driven by a `context` object. **Service** (`shot_service.build_scene_context`): injects `first_scene`, `location_changed` (normalized `Scene.location` vs previous scene), `new_characters` as JSON into `{scene_json}`; covers single + batch (batch loops this path). **UI**: native `<dialog id="constraints-dialog">` shown before Generate (per-scene + batch) with **Save & generate / Skip / Cancel**; prefilled from effective-constraint GETs with per-field Override state = applied iff differs from project defaults; Save persists scene overrides (per-scene) or project defaults (batch). Inline `<details class="scene-inline-constraints">` panel per scene card in Shots tab. **Robustness**: `{"type":"array","items":[...]}` envelope unwrapped before validation. Live-verified via Ollama (LiteRT services were down): first shot `Wide` establishing ✓, plain-English action ✓, emotional `Close-Up` ✓, 4 shots persisted, `[]` warnings (ECU-intro rule present but model-dependent — skipped in that particular run). Suite 140 passed, ruff clean. |
| 2026-09-25 | 4 | ai | Shot 1 failed validation with `7 validation errors for AIShotData`, `shot_type` input `'array'` — LiteRT/Gemma 4 E2B echoed the JSON Schema instead of shots | LiteRT's `response_format=json_object` is ignored by `litert-llm-service` (no schema-constrained decoding), so the model occasionally returns the schema inside the array. The unconditional `type→shot_type` alias then rewrote `{"type":"array","items":…}` into `{"shot_type":"array",…}`, masking the real problem as enum/missing-field errors. Fixed in `ai/shot_generator.py`: explicit schema-echo detection (`_is_schema_echo`, keys ⊆ JSON-Schema keys + `items`/`properties`) fails fast with a descriptive error; alias now applies only when the `type` value is a legitimate `ShotType`; raw LLM response logged at DEBUG only on validation failure. `prompts.py`: explicit "never echo the schema" instruction. Tests: +3 (echo rejection, mixed echo+valid → whole response fails, `type` alias still works). Suite 143 passed, ruff clean. |
| 2026-11-03 | 6 | ai/config | Multiple provider paths (Ollama/Gemini/HF/Nomic) contradicted the single-runtime decision; embedding client existed but nothing consumed it | User decision: **LiteRT-only** inference. Removed all alternate provider implementations/settings/endpoints; pinned `litert/embeddinggemma-300m` at **768 dims** with reject-and-re-ingest semantics; added validated, L2-normalized batched embeddings (`rag/embeddings.py`). Suite **169 passed**, ruff clean. M6.2 (Qdrant, corpus, ingest) completed 2026-11-04 and approved 2026-11-07. |
| 2026-11-04 | 6 | rag/store | qdrant-client 1.20 local mode: deleting and recreating a collection on Windows silently reuses the old vectors (`could not broadcast input array from shape (768,) into shape (8,)`), corrupting the collection | Reproduced in isolation. Root cause: `delete_collection()` does not release the collection's SQLite handle, so the folder cannot be removed and a same-name recreate picks up stale data. Fix in `_recreate_collection`: `gc.collect()` then `shutil.rmtree(<storage>/collection/<name>)` before `create_collection`; verified with a close/delete/reopen/upsert script. |
| 2026-11-04 | 6 | rag | Corpus ingestion must never destroy the current collection on a failed embedding call | Reordered `ingest_corpus`: `--force` (and dimension-mismatch rebuilds) defer the destructive recreate until after every vector is embedded and dimension-checked. Regression test `test_force_rebuild_preserves_data_until_vectors_validate`. |
| 2026-12-16 | 6 | rag/store | `QdrantClient.search` was removed in qdrant-client 1.20 (AttributeError) | `QdrantStore.search` now uses `query_points` and maps `response.points` to payloads; verified against a real local Qdrant folder in the offline golden-set test. |
| 2026-12-16 | 6 | rag | M6.3/M6.4: retrieval was not wired into shot generation; strict mandatory-RAG policy requires no fallback | Added `rag/retrieval.py` (`build_query_text`, `retrieve_knowledge`, `RetrievalError`), `rag/evaluation.py` (`hit_rate`/`precision@k`), `RAG_RETRIEVAL_TOP_K=5`, `RAG_QUERY_MAX_LENGTH=1000`. `shot_service.generate_shots_for_scene` retrieves before generation and turns any failure into a 502 (no LLM call, nothing persisted); `shot_generator` injects formatted chunks into `SHOT_GENERATION_PROMPT` via `{knowledge_text}`; batch SSE reports a `retrieving_knowledge` step. Tests: retrieval unit tests, prompt-augmentation + failure API tests, offline golden-set test with deterministic stub vectors. Suite **218 passed**, ruff clean. |
| 2026-12-16 | 6 | evaluation | M6.5 live evaluation (real EmbeddingGemma :8100 + Gemma 4 E2B :8101, seeded 101-chunk Qdrant store) | Golden-set retrieval (8 queries): hit-rate@1/@3/@5/@10 = 1.0 (expected chunk rank #1 every time, precision@1 = 1.0); mean embed 3.12s, search 0.027s. Full pipeline on `sample_screenplay.txt`: 4 scenes analyzed in 66s. k=5 baseline: 14 shots (4/3/3/4), 0 rejections, 0 soft warnings, 100% lens/movement/angle adherence; retrieval 3.5–3.6s, generation 48.8–68.2s per scene. Top-k sweep (scene 1, k=1/3/5/10): all 4 shots, 0 warnings, same shot-type coverage, generation 77–88s (LLM variance, no k trend), retrieval 4.8–6.2s. Decision: keep default k=5. Phase 6 marked COMPLETE. |

---

## Operating requirements

An older database backup remains in Git history. Review any exposure privately.
Ignoring backups prevents accidental additions but does not remove historical copies.

- Local Qdrant allows one process per store. Use HTTP mode for shared access.
- Live evaluations need both LiteRT services. Offline tests use stub vectors.
- The real export flow and storyboard persistence remain open. See the
  [roadmap](plan.md) for scope and sequencing.

## Verification

- Environment: `uv sync --locked --extra dev`
- Test command: `uv run --locked --extra dev pytest`
- Lint command: `uv run --locked --extra dev ruff check src tests`
- On 2026-12-23 the offline suite passed **288 tests** with two deprecation warnings before the camera-description fix. Ruff passed after the fix. The final full-suite result was unconfirmed.
- M6.5 live check (2026-12-16): golden-set hit-rate@k = 1.0 for k=1/3/5/10; k=5 end-to-end on `sample_screenplay.txt`: 4 scenes, 14 shots, 0 rejected, 0 validation warnings, 100% constraint adherence; retrieval 3.5–3.6s/scene, generation 48.8–68.2s/scene; top-k sweep (k=1/3/5/10) produced identical shot coverage — default `RAG_RETRIEVAL_TOP_K=5` kept.
- Provider: **LiteRT only** — Gemma 4 E2B (`gemma-4-E2B-it`) via `litert_llm_service` on `:8101`, EmbeddingGemma 300M (`embeddinggemma-300m`, 768-dim, pinned) via `embeddinggemma-service` on `:8100`. No alternative providers.
- M6.1 live check (2026-11-03): `rag.embed_text` returned 768-dim unit-norm vectors (7.2s first call, 13.7s for a 2-item batch); `llm.generate` replied in 4.0s.
- M6.2 live ingest (2026-11-04), local Qdrant file store: first run `chunks=101 embedded=101 upserted=101 skipped=0`; second run in a **separate process** `embedded=0 upserted=0 skipped=101`; final collection `oneshot_knowledge` holds 101 points at 768 dims, every payload carries `embedding_signature=litert/embeddinggemma-300m` and `corpus_sha=b3e44066…`; `data/qdrant` is 0.81 MB (3 files).
- Verified end-to-end with live LiteRT services (2026-09-21): `/providers/ping` (LLM + embeddings), project → screenplay upload → full pipeline → 4/4 scenes analyzed → screenplay metadata extracted.
