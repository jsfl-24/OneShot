# OneShot Development Plan

## Next session

**Character autocomplete is available in Screenplay.** Scene numbering
and cards are next. Storyboard sheets are deferred until the collaborator's
frame workflow is ready. Follow the
[remaining implementation order](#remaining-implementation-order).

The [suite roadmap](#suite-roadmap) sets the priority over the earlier phase
checklists below.

UI cleanup is paused after step 6 of 8. Keep image generation and model
selection with the storyboard collaborator. Animatic sits between
Storyboard and Export.

## Suite roadmap

Give a director one local project from the first script to a shooting plan
and a playable cut. Keep the Vue and TypeScript client, FastAPI services,
SQLite, local LiteRT and cinematic retrieval. Introduce native integration
through the planned Tauri shell. Validate each increment with a filmmaker
before expanding its scope.

### Workspace order

| Destination | What the filmmaker can do in the target suite |
| --- | --- |
| Projects | Create, organize, duplicate, archive and restore films. Start from templates, name snapshots and return to earlier versions. |
| Screenplay | Import PDF, DOCX and text, write with screenplay formatting, autocomplete characters and dialogue cues, number scenes, reorder index cards, estimate runtime, compare revisions and exchange Fountain and FDX. |
| Breakdown | Review production elements against the script and maintain the project's Film Bible. See every scene that uses a character, location or prop. |
| Shot Planning | Design coverage, compare alternatives, block cameras and actors, validate production limits and approve shots. |
| Storyboard | Review frames, references and variations, draw annotations and approve the intended composition. |
| Animatic | Play a silent sequence of storyboard frames with screenplay subtitles and approved shot timing. |
| Production | Group work into shoot days, allocate people and equipment, estimate cost and track completion. |
| Export | Deliver production documents, editorial interchange and a portable project with assets. |

This is the destination order. Add each workspace when its first complete
workflow is ready. Share the project, asset references, scene selection,
history, recovery and commands across the single window. Keep the Film
Bible inside Breakdown so it also works before a script is uploaded.

### Delivery order

The stages below are product priorities. Each needs its own approved scope
and acceptance checks.

1. **Breakdown and Film Bible.** Start with existing scene information,
   then add director-owned records, scene links and optional local extraction.
   Prove a correction survives reanalysis, revision review and backup restore.
   [Detailed implementation plan](BREAKDOWN.md)
2. **Project asset manager.** Import and organize local images, references,
   audio and documents. Link one asset to many entries, shots or frames.
   Support previews, missing-file relinking and safe removal. Prove a copied
   project opens independently. The asset library and portable backups are
   implemented. Project templates and named restore points are future work.
3. **Continuity and change review.** Compare scenes and revisions, surface
   confirmed fact changes and stale links, and list saved shots and
   approved shots available in Storyboard. Keep approvals and manual edits intact.
   Historical generation inputs, selective refresh, and the expanded
   Screenplay editor are follow-up work.
4. **Professional shot planning.** The editable shot table, bulk draft
   edits, draft drag ordering, named alternate plans, camera and lens
   presets, lighting notes, shot references, annotations, favourites and
   scene duration totals are implemented. Coverage reviews openers,
   character tags, dialogue gaps, repeated setups and production constraints.
   Dependency checks flag missing files for linked shot references.
   Verify switching alternatives preserves approved references and undo.
5. **Animatic.** Play storyboard stills for approved shots in their saved
   playback order, with a timed placeholder for any missing frame. Show
   screenplay action and dialogue as subtitles on the corresponding shots
   and display written transition cues at their boundaries. Each shot uses
   its approved duration. Show a playhead, scrubbing, and scene and project
   runtime totals. Verify that subtitle cues and transitions leave total
   playback time equal to the sum of approved shot durations.
6. **2D blocking in Shot Planning.** The top-down grid supports actor,
   prop and camera markers, approximate camera direction, and one
   locally saved setup per scene and plan. Movement paths, sight lines
   and potential 180-degree crossings are follow-up work.
7. **Production.** The first release plans 12-hour shoot days around actor and location
   availability, actor looks and exterior nights. Suggest nearby scenes
   that can reduce actor booking days. Produce a call sheet from the
   confirmed schedule. Rescheduling preserves script and playback order.
   Equipment assignments, availability checks, shoot-day checklists,
   estimates and take and completion tracking are implemented.
   [Detailed implementation plan](PRODUCTION.md)
8. **Professional delivery.** A confirmed shoot day can be downloaded as
   a printable PDF, and approved shots can be exported as CSV, PDF or XLSX.
   Follow with production books, structured JSON and a portable
   OneShot archive. Add OpenTimelineIO and FCPXML for editorial handoff.
   Verify supported fields, frame rates, media paths and round trips with
   sample files. Report unsupported features before export. Storyboard
   sheets follow the collaborator's frame workflow.
9. **Release and polish.** Resume settings and diagnostics cleanup, finish
   accessibility, startup, visual design and workspace layouts. Verify
   [Windows delivery](#83-windows-desktop-delivery), offline startup, updates,
   recovery, performance and clean shutdown on a fresh machine.

**Storyboard in parallel.** The collaborator owns image generation and model
selection. After asset linking, the workspace can add character and location
reference sheets, manual frame imports, grid and filmstrip views, composition
and aspect-ratio guides, drawing, annotations, variants, approval history
and continuity review. Preserve shot links across frame versions. A director
can build an animatic with manual images or placeholders.

### Remaining implementation order

1. **Production follow-ups.** Equipment scheduling, checklists,
   estimates and take and completion tracking are implemented.
2. **Screenplay tools.** Formatted writing, character autocomplete,
   dialogue cue flow and save-as-revision are implemented. Add scene
   numbering, scene cards and runtime estimates. Follow
   with Fountain and FDX exchange.
3. **Continuity and change review.** Record which screenplay revision
   and approved facts each generated result used. Then flag affected
   work and allow selective refresh while preserving approved shots
   and manual edits.
4. **2D Blocking follow-ups.** Add movement paths and sight lines, then
   flag possible 180-degree crossings for review.
5. **Delivery and project recovery.** Add structured JSON, then extend
   the portable archive to carry schedules, alternate plans, blocking
   setups and assets. Add project templates and named restore points.
   Build production books from the available crew documents. Add
   OpenTimelineIO and FCPXML after the timing and media contracts settle.
6. **Windows release and polish.** Finish workspace and accessibility
   work, package the local services, and verify upgrades, recovery,
   offline operation and shutdown on a clean Windows installation.

**Storyboard dependency.** Pick up storyboard workspace follow-ups and
printable storyboard sheets when the collaborator's persisted frame
workflow is ready. Verify frame selection, shot links and playback
order before exporting. Add the sheets to production books when ready.
The implementation order above can proceed while this work is pending.

**Shared engineering work.** Extend draft recovery and undo as each editor
lands. Add cancellable background jobs with progress, retry and safe resume
before batch extraction or rendering. Exercise large projects as lists and
assets grow, using measured needs for caching, lazy loading and virtualization.
Support customizable shortcuts, resizable panels and saved layouts. Keep
project data and inference local. Test data upgrades, failed operations,
backup portability and keyboard access at each milestone.

## Current baseline and earlier phase plans

**Shot Planning follow-up.** The required wide opener takes priority over
close-up guidance. Establishing-shot review and approval are labeled in the
opening panel. Recheck the workflow when testing newly analyzed scenes.

**Portable AI services milestones 1–7 are complete.** The
[contributor guide](CONTRIBUTING.md) covers setup, model downloads and offline
reuse. A clean Windows checkout passed setup and an offline launch using
existing model files. Fresh model downloads still require network access,
including Hugging Face access for EmbeddingGemma.

**Storyboard prompt improvements are complete.** Prompts use the resolved
location and time of day to describe one still frame. The existing endpoint
and [sample JSON handoff](storyboard-prompt.example.json) are ready for the
collaborator who owns image generation and model selection.

**Workflow cleanup 6 of 8 is complete.** The dock now offers Projects,
Screenplay, Shot Planning, Storyboard, and Export. Storyboard shares scene
selection with the editing workspaces and generates prompts for approved shots.
The existing preview remains directly under Shots. Export downloads
project-wide approved-shot CSV and PDF files in playback order.
Settings and diagnostics resume during release preparation.
Final visual polish and Windows packaging stay deferred.

**Phase 8.1 — working desktop skeleton.** The [development launcher](../README.md)
starts the Vue project manager and local services. Vue can search, sort, create,
rename, archive, restore, duplicate and delete projects. The workspace can
upload screenplays, analyze scenes, confirm project production constraints and
generate and review shot lists. Vue supports scene overrides, location
correction, shot edits, draft ordering, approval and protected regeneration.
The production constraints inspector
is available from the project header and blocked scenes. The persistent workspace
shares scene selection across Screenplay, Shot Planning and Storyboard and preserves the
open project when visiting the library. Milestone 3 adds manual local recovery
for editable forms. Milestone 4 adds autosave and a preference in App
settings. Milestone 5 adds Project Settings for project details and access
to production defaults. Milestone 6 adds application menus, shortcuts, and
command search. Milestone 7 checks local service readiness at launch, offers
diagnostics and retry, and includes an isolated offline demo.
Milestone 8 adds screenplay search, scene search and analysis filters, quick
navigation, and persistent director ordering while preserving original script
numbers. Milestone 9 now supports filtering, adding, duplicating and splitting
shots, plus undo for the latest draft change and a read-only coverage summary.
Milestone 10 adds project backup downloads, restore as a separate copy, pinned
projects, and resume to the last workspace, screenplay, and scene.
Milestone 11 adds separate screenplay revisions, scene comparison, and selective
carry-forward of shots and overrides. Milestone 12 adds approved-shot CSV and
PDF exports in playback order. Milestone 13 starts with a read-only storyboard
of approved shots and adds local LiteRT prompt generation for each frame.
Optional image generation uses a configured local WebUI and shows images in
the open preview. Milestone 14 starts with typography, spacing, and expandable
icon labels. Startup animation and the broader accessibility pass remain open.
Keep Tauri integration and Windows packaging for the final release milestone.
The startup loader remains open.
The director verified the Vue workflow and approved retirement of the HTML
harness. The following skeleton checklist records the original scope.

### Proposed structure

```text
frontend/
  package.json, pnpm-lock.yaml, vite.config.ts
  src/
    app/          # Bootstrap, Vue Router, Pinia, command registry
    components/   # Shared controls, dialogs, panels and menus
    features/     # startup, projects, workspace, screenplay, shots, settings
    services/     # Typed FastAPI client, later SSE and desktop adapters
    styles/       # DESIGN.md tokens, layout and accessibility
  src-tauri/      # Tauri 2 configuration, capabilities and Rust entry point
  tests/          # Component tests and workflow smoke tests
src/oneshot/      # Existing Python/FastAPI backend, managed with uv
tests/            # Existing Python tests
```

Create folders as features land. Keep database access and inference in Python.
Use one Vue codebase for browser development and the desktop window.

### 8.1 implementation order

1. [ ] **Launch.** Scaffold Vue 3, TypeScript, Vite and pnpm with Vue Router
   and Pinia. Open the same shell in Tauri 2. Document Windows prerequisites,
   browser and desktop dev commands, type checks, tests and build commands.
2. [x] **Startup checks.** Check the local FastAPI instance and its services.
   Show a status message while checks run, offer diagnostics and retry, and
   open the clearly labeled demo only on request. The film-leader animation
   remains open for visual polish.
3. [ ] **Project manager.** Open on a Resolve-inspired project library. Support
   empty, loading and error states. Use `GET/POST /projects` and
   `GET/DELETE /projects/{id}`. Open a project, return to the library and
   confirm deletion by project name. Show the consequences and handle failures.
4. [ ] **Workspace.** Open on Screenplay with a scene navigator, central
   reading area, inspector and collapsible shot strip. Switch to Shot Planning.
   Use clearly marked sample scenes and shots in demo mode only. Show honest
   empty states for unfinished live views. Storyboard and Export shipped later.
5. [x] **Commands.** File opens project creation, the library, and app settings.
   Edit saves recovery drafts. View switches workspaces. Help lists shortcuts
   and shows the version. The menus share commands with Ctrl+K search.
   Project settings and production defaults remain available in the project
   header. Browser shortcuts may take precedence over OneShot shortcuts.
6. [ ] **Verify.** Run type checks, component tests and production build.
   Walk through launch → create → open → switch views → settings → return →
   cancel then confirm deletion in browser and Tauri using disposable data.
   Check keyboard-only use, narrow windows, failed requests and offline demo.
   Record actual results in [STATUS.md](STATUS.md). No installer required yet.

### Beyond the skeleton

- **8.2** Connect the [director workflow](#82-director-workflow). The screenplay
  navigator now stores a director order separately from original scene numbers.
  Confirm how custom order should affect first visits, continuity, approvals and
  reset behavior before applying it to downstream shot planning. Keep existing
  approved-shot protections. Require separate schema approval for further changes.
- **Before release** design optional app password locking, recovery and relock
  behavior. Distinguish UI locking from data encryption. Keep app preferences
  separate from project constraints. Do not simulate security in the skeleton.
- **Final polish** covers the original logo, welcome demo video and optional
  movie-dialogue Easter eggs with cleared wording. See [visual direction](../DESIGN.md).
- **8.3** packages local services. Use the suite roadmap for delivery order.

---

## Project Goal

Build a local-first, AI-assisted filmmaking pre-production system that ingests screenplays (PDF/DOCX/TXT), parses scenes, generates cinematic shot plans, validates them, optionally generates storyboard images, and exports production plans — all without requiring hosted AI services.

---

## Architecture and workflow

See [product requirements and architecture](ONESHOT.md) for the Python/FastAPI
backend, [AGENTS.md](../AGENTS.md) for engineering rules and [STATUS.md](STATUS.md)
for completed checks. Phase 8 adds Vue 3 and Tauri 2 around the existing API.

---

## Phase 1: Backend Foundation

**Status:** DONE

- [X] Establish project structure (`src/oneshot/` with `api/`, `services/`, `parsers/`, `ai/`)
- [X] Configure FastAPI app with lifespan (`main.py`)
- [X] Define SQLModel persistence models (`db_models.py`): Project, Screenplay, Scene
- [X] Define Pydantic API schemas (`schemas.py`): request/response models, enums (ShotType, CameraAngle, etc.)
- [X] Set up configuration via env vars (`config.py`): DB URL, LiteRT LLM/embedding endpoints (LiteRT-only since M6.1)
- [X] Set up SQLite database init (`db.py`)
- [X] Add `/health` endpoint
- [X] Add project CRUD API (`/projects`): create, list, get, delete (cascade)

---

## Phase 2: Document to Scene Extraction

**Status:** DONE

- [X] PDF extraction via PyMuPDF (`parsers/pdf.py`)
- [X] DOCX extraction via python-docx (`parsers/docx.py`)
- [X] Plain text extraction (`parsers/text.py`)
- [X] Unified document extractor (`parsers/document.py`)
- [X] Scene heading detection with regex (`parsers/scene_detector.py`)
- [X] Line-by-line classifier: heading, action, character, parenthetical, dialogue
- [X] Screenplay upload endpoint (`POST /screenplays/projects/{id}/upload`)
- [X] Auto-extract text + detect scenes on upload
- [X] Persist screenplay and scenes to DB
- [X] List/retrieve screenplays and scenes endpoints
- [X] Tests: document parsers, scene detector, screenplay service, API

---

## Phase 3: Structured Scene Understanding

**Status:** DONE

### Goals

Extract structured data from raw scene text using the LLM: characters, actions, dialogue, and narrative context.

### Tasks

- [X] Design and test the scene analysis prompt (`ai/prompts.py` — expand `SCENE_ANALYSIS_PROMPT`)
- [X] Define a Pydantic model for structured scene analysis output (characters, actions, dialogue, narrative_context)
- [X] Wire `ai/scene_analyzer.py` to return validated Pydantic output (not raw dict)
- [X] Implement `scene_service.py` — analyze scene, validate, return structured result
- [X] Flesh out `POST /scenes/{scene_id}/analyze` endpoint — accept scene_id, run analysis, return result
- [X] Persist analyzed scene data back to the Scene table (add columns: characters, actions, dialogue, narrative_context)
- [X] Generate a DB migration for the new Scene columns
- [X] Add tests: scene analyzer unit test, service test, API test
- [X] Verify end-to-end: upload screenplay -> detect scenes -> analyze a scene -> return structured data
- [X] LLM scene detection: new scenes recovered (typo tolerance) and merged, ordered by document position
- [X] `POST /screenplays/{id}/detect-scenes` and `POST /screenplays/{id}/full-pipeline` endpoints
- [X] Temp UI buttons: per-scene Analyze, per-screenplay LLM Detection / Full Pipeline
- [X] **Screenplay-level metadata extraction**: one-liner, genre, story_abstract, characters via `SCREENPLAY_ANALYSIS_PROMPT`
- [X] **New DB columns on Screenplay**: `one_liner`, `genre`, `story_abstract`, `characters`, `analyzed`
- [X] **New endpoint**: `POST /screenplays/{id}/analyze` for film metadata extraction
- [X] **Updated full-pipeline**: also extracts film metadata after scene analysis
- [X] **Scene detection regex tightening**: requires 2+ chars after INT/EXT prefix, rejects short/false headings
- [X] **LLM merge dedup**: filters invalid headings (no INT/EXT prefix or no dash), checks text overlap (70% threshold)
- [X] **Scene numbering**: sequential 1, 2, 3... across entire screenplay, `total_scenes` field in API response
- [X] **Updated ScreenplayResponse**: includes `one_liner`, `genre`, `story_abstract`, `characters`, `analyzed`

---

## Phase 4: Scene to Shot Segmentation

**Status:** COMPLETE (verified end-to-end with live LLM 2026-09-25; enhancements added same day)

### Goals

Generate a constraint-aware, cinematic shot list from a structured scene using the LLM.

### Tasks

- [X] Design and test the shot generation prompt (`ai/prompts.py` — expand `SHOT_GENERATION_PROMPT`)
- [X] Define `Shot` DB model in `db_models.py` with all fields per spec (shot_type, camera_angle, lens, movement, duration, characters, dialogue, action, visual_description, continuity_notes, director_notes, status)
- [X] Generate DB migration for Shot table
- [X] Define `ProductionConstraints` DB model for persisting constraints per project
- [X] Generate DB migration for ProductionConstraints table
- [X] Implement `shot_generator.py` — call LLM, parse response, validate against Pydantic `Shot` schema
- [X] Implement `shot_service.py` — orchestrate generation, validate each shot, persist to DB
- [X] Flesh out `POST /shots/generate` endpoint — accept scene_id + optional constraints, return validated shots
- [X] Ensure each shot links back to its scene (traceability)
- [X] Add tests: shot generator unit test, validation test, service test, API test
- [X] Verify end-to-end: upload screenplay -> detect scenes -> analyze scene -> generate shots -> shots persisted
- [X] Plain-English language style for shot content (action/visual_description/notes) in prompt
- [X] Scene context and cinematography rules. IMP-02 uses first visits for establishing shots and retains location changes as continuity information.
- [X] Project constraints and per-scene overrides. IMP-01 replaces the original skip option with explicit director confirmation.
- [X] Inline per-scene constraints panel next to generated shots (Shots tab)
- [X] Robust payload normalization: `type`→`shot_type` alias + `{"type":"array","items":[...]}` envelope unwrap (value validation stays strict)

### Delivered endpoints (Phase 4)

- `POST /shots/generate` — generate shots for one scene (accepts `generate_shots` content + inline constraints + `language`)
- `GET /shots/{shot_id}` — retrieve one shot
- `GET /scenes/{scene_id}/shots` — list shots for a scene
- `POST /screenplays/{id}/generate-shots` — generate shots for all scenes (batch)
- `POST /screenplays/{id}/generate-shots-stream` — SSE variant with per-scene progress
- `PUT` / `GET /projects/{project_id}/constraints` — project-level production constraints
- `PUT` / `GET /projects/{project_id}/scenes/{scene_id}/constraints` — per-scene overrides; GET returns merged (effective) constraints
- Full pipeline (`run_full_pipeline` / SSE) gained a `generate_shots` flag with progress in the 60-95% band

### Phase 4 decisions (implemented)

- Shot identity: internal global int `id`; display reference `"Scene 01 - Shot 01"`
- Duration: LLM-suggested (2-12s), editable by filmmaker (no LLM auto-correction)
- Continuity: auto-generated notes comparing adjacent shots
- Prompt: hybrid — cinematic principles + enum guardrails; full JSON schema example injected; all injects are JSON (`{scene_json}`, `{constraints_json}`, `{schema_json}`)
- Structured output: Pydantic post-validation + provider JSON mode (`json_schema` threaded through all 4 providers)
- Director-confirmed project choices are required. Scene overrides inherit omitted fields. Validate the entire new draft set before replacing any drafts in that scene.
- Regeneration preserves approvals. See M6.6 for confirmation and concurrent edits.
- Migration `4e619e382aba` also converts `Scene`/`Screenplay` list columns (characters, actions, dialogue) to JSON; sqlite needs `render_as_batch=True` in `alembic/env.py`

---

## Phase 5: Shot Editing and Validation

**Status:** DONE (2026-10-30)

### Goals

Full CRUD on shots with validation and status management (draft/approved).

### Tasks

- [X] `GET /shots/{shot_id}` — retrieve a single shot
- [X] `GET /scenes/{scene_id}/shots` — list all shots for a scene
- [X] `PATCH /shots/{shot_id}` — update individual shot fields (`ShotUpdate`, partial; `status` ignored)
- [X] `PUT /shots/{shot_id}/reorder` — reorder the drafts of the path shot's scene
- [X] `DELETE /shots/{shot_id}` — remove a draft; approved shots protected (409)
- [X] `POST /shots/{shot_id}/approve` — validate then set status to approved
- [X] Shot validation service: structural checks (400 `InvalidDataError`) vs constraint conflicts (409 `ConflictError`)
- [X] Validate on every edit/approval — reject invalid shots with clear error messages
- [X] Add tests for each endpoint and validation rule (22 tests incl. full workflow)
- [X] Verify: generate shots -> edit -> delete -> reorder -> approve -> retrieve

### Phase 5 decisions (implemented)

- PATCH ignores `status`; approval only via `POST /shots/{shot_id}/approve`.
- Approved shots are never deleted or reordered; their numbers are preserved.
- Deletion renumbers remaining drafts contiguously after the highest approved number.
- Reorder covers drafts only (body is a permutation of the scene's drafts); the path
  shot identifies the scene and every body shot must belong to it.
- Auto continuity notes are stripped and rebuilt on delete/reorder, so `[auto]`
  references and `ref`s stay consistent (`shot_ref` is derived at serialization).
- Invalid input (bad duration/lens/action) -> 400; cinematic constraint violation -> 409.

---

## Phase 6: Cinematic Knowledge / RAG

**Status:** COMPLETE through M6.6. See [verification history](STATUS.md).

### Goals

Enhance shot quality with cinematic knowledge retrieval. **RAG is mandatory** and must be integrated into the shot-generation pipeline, with **no non-RAG fallback path**. Implementation stays replaceable, but the pipeline is only complete with retrieval enabled.

### Decided architecture (2026-11-03)

- **Inference:** LiteRT only. LLM = Gemma 4 E2B (`litert_llm_service`, :8101). Embeddings = EmbeddingGemma 300M (`embeddinggemma-service`, :8100), 768-dim. Ollama, Gemini, Hugging Face and Nomic paths removed; no new providers.
- **Pinned embedding identity:** signature `litert/embeddinggemma-300m` + dimension 768. Incompatible vectors are rejected with an explicit re-ingestion error; a model change requires rebuilding the knowledge collection.
- **Vector store:** Qdrant via `qdrant-client`, **local-file mode by default** (`QDRANT_MODE=local`, `QDRANT_PATH`); HTTP mode (`QDRANT_URL`) optional for future deployment. Retrieval stays behind a thin replaceable interface.
- **Failure policy:** retrieval errors abort shot generation and surface clearly (502 convention). Never degrade to a non-RAG prompt.
- **Query construction:** screenplay `genre` + `story_abstract` + scene `narrative_context` + heading/location + relevant constraints (`available_lenses`, allowed movements), bounded to ~200 tokens. Scene `raw_text` is not embedded directly.
- **Seed corpus:** 80–150 curated cinematic knowledge chunks, reviewed before being treated as production-ready; no generic filler or contradictory rules.

### Milestones

#### M6.1 — LiteRT standardization + embedding foundation (DONE, approved)

- [X] Remove Gemini/Ollama/Hugging Face paths from `ai/llm.py`, config, `/providers` and route query params
- [X] Pin embedding signature + dimension; reject incompatible vectors with a re-ingestion error
- [X] `rag/embeddings.py`: validated, L2-normalized, order-preserving batched embeddings with bounded concurrency
- [X] Tests for embedding validation, pinning, batch behavior; suite 169 passed, ruff clean
- [X] Live check: 768-dim vectors, unit norm, ~7.2s per embedding call on the local service

#### M6.2 — Knowledge schema, seed corpus, store, ingest (DONE, approved)

- [X] Design cinematic knowledge schema (categories: shot type, camera technique, lens, movement, composition, continuity)
- [X] Author 80–150 curated chunks and submit for user review — 101 chunks, corpus sha `b3e44066…`
- [X] Qdrant client (local-file default, HTTP optional) behind a replaceable store interface
- [X] Idempotent embedding + ingestion of the corpus, guarded by the pinned signature/dimension
- [X] Auto-seed empty collection at startup; tests (27 new RAG tests; suite 196 passed, ruff clean)
- [X] Windows/qdrant-local delete-recreate workaround (gc + folder removal) documented in `STATUS.md`

#### M6.3 — Retrieval layer (DONE)

- [x] Query builder per the decided query construction (~200 tokens; `RAG_QUERY_MAX_LENGTH=1000`)
- [x] Top-k retrieval with constraint-aware metadata filters (`RAG_RETRIEVAL_TOP_K`, default 5)
- [x] Tests with deterministic stub vectors + offline golden-set evaluation (precision@k / hit-rate@k)

#### M6.4 — Pipeline integration (strict, no fallback) (DONE)

- [x] Retrieve for every scene before shot generation; inject retrieved references into the prompt
- [x] Retrieval failure aborts generation with a clear API error (single + SSE batch paths)
- [x] Tests for prompt augmentation content and failure paths

#### M6.5 — Evaluation and tuning (DONE)

- [x] End-to-end run against `tests/fixtures/sample_screenplay.txt` with real LiteRT services
- [x] Measure constraint adherence, validation-warning rate and added latency across top-k values
- [x] Record results and finalize this checklist

Live results (2026-12-16, real EmbeddingGemma :8100 + Gemma 4 E2B :8101, 101-chunk
Qdrant collection):

- **Golden-set retrieval (8 queries):** hit-rate@1/@3/@5/@10 = **1.0**; the expected
  chunk was ranked #1 every time (precision@1 = 1.0). Mean embed 3.12s, mean
  Qdrant search 0.027s.
- **End-to-end (sample screenplay, 4 scenes):** full analysis 66s; k=5 baseline
  produced **14 shots** (4/3/3/4), **0 rejected**, **0 validation warnings**,
  100% lens/camera-movement/angle constraint adherence. Retrieval 3.5–3.6s per
  scene; shot generation 48.8–68.2s per scene.
- **Top-k sweep (scene 1, k=1/3/5/10):** all runs produced 4 shots with 0
  warnings and identical shot-type coverage; generation time 77–88s (dominated
  by LLM variance, not k); retrieval 4.8–6.2s regardless of k (the embedding
  call is fixed cost, Qdrant search is ~27ms).
- **Decision:** keep `RAG_RETRIEVAL_TOP_K=5` — broader context at negligible
  marginal cost; no measurable quality or latency gain from larger k.

---

#### M6.6 — Backend stabilization (DONE, 2026-12-21)

- [x] Validate replacements before writing and check for concurrent changes.
- [x] Track manual edits, protect migrated drafts and require reapproval after changes.
- [x] Preview protected drafts and confirm once before scene or batch replacement.
- [x] Rehearse and apply the [SQLite migration](MIGRATIONS.md), verify data and run regression tests.
- [x] Check the testing harness, update setup guidance and exclude database backups.

## Production improvements after M6.6

- [x] IMP-04 — [Project isolation review](ONESHOT.md), ownership validation, scope uniqueness, atomic ingestion and guarded deletion.
- [x] IMP-01 — Project confirmation, explicit unrestricted choices, scene inheritance, retrieval and validation consistency.
- [x] IMP-02 — First visits by setting and place, playback order, manual opening review and approval prerequisites.
- [x] Verify isolated migrations and upgrade the approved working database to `6eebad2226be`.

See [design decisions](ONESHOT.md) and [verification results](STATUS.md).

## Phase 7: Storyboard Generation

**Status:** Approved-shot preview and prompt generation are available.
The collaborator owns image generation and model selection. Review these
earlier storage proposals before any further implementation.

### Goals

Generate storyboard prompts from approved shots and optionally generate images. Failures must not corrupt the shot plan.

### Tasks

- [ ] Reconcile string shot IDs in the storyboard schemas with integer database keys. Define when edits invalidate stored prompts and images.
- [ ] Store and retrieve one prompt per approved shot. Reject drafts and test approval changes.
- [ ] Add reviewed migrations for prompt storage and, separately, optional images.
- [ ] Implement the storyboard endpoints below. Test failure isolation from the shot plan.
- [ ] Add optional local rendering separately. Keep stored prompts usable if rendering fails.

### Export follow-up (Phase 7+)

- [x] Export project approvals in playback order as CSV and PDF. Test exclusion of drafts and other projects.
- [ ] Scope structured JSON and editorial interchange in the delivery milestone.

## Phase 8: Vue + FastAPI + Tauri desktop app

**Status:** The Vue browser workflow is implemented and the HTML harness is retired.

See the [current baseline](#current-baseline-and-earlier-phase-plans) for the 8.1 skeleton and directory layout.

### 8.2 Director workflow

- [ ] Support project creation and selection, screenplay upload, scene navigation, analysis progress and recovery from errors.
- [ ] Require director review of existing project constraints. Show inherited values, explicit unrestricted choices and per-scene overrides.
- [ ] Support shot editing, draft reordering and deletion, inline validation and reapproval after edits.
- [ ] Preview protected drafts and confirm once for all affected scenes. Refresh the preview after a stale confirmation.
- [ ] Support location correction, legacy opener review, insertion and establishing-shot approval before further approvals.
- [ ] Verify upload through approval, SSE progress and recovery, keyboard navigation, resizing and offline use before retiring the harness.

### 8.3 Windows desktop delivery

- [ ] Add Tauri 2 under `frontend/src-tauri/`. Use Rust for native integration and process management. Retain FastAPI for the backend.
- [ ] Prototype a packaged Python sidecar and both LiteRT services (embeddings on 8100, generation on 8101). Verify native dependencies and redistribution rights.
- [ ] Bind services to loopback, restrict access to the app, check readiness, handle startup failures and stop only owned processes on exit.
- [ ] Keep writable data in per-user application storage. Test upgrades, backups and migration of existing projects with one local Qdrant owner.
- [ ] Validate bundled models or a resumable first-launch download with integrity checks. Keep screenplay data local.
- [ ] Test the installer on a clean Windows machine without developer tools. Verify offline relaunch, generation, export and clean shutdown.

---

## Definition of Done (Backend MVP)

The backend is ready for frontend when it can:

1. [x] Ingest a screenplay document locally (PDF/DOCX/TXT)
2. [x] Extract and persist screenplay text
3. [x] Detect and persist scenes
4. [x] Produce structured scene understanding (characters, actions, dialogue, context)
5. [x] Generate a constraint-aware shot list augmented with RAG knowledge
6. [x] Validate and persist shots safely
7. [x] Allow shot data to be edited and approved through APIs
8. [x] Run without requiring a hosted AI provider
9. [x] Be tested module by module

---

## API Endpoint Checklist

| Endpoint                                   | Phase | Status |
| ------------------------------------------ | ----- | ------ |
| `GET /health`                            | 1     | DONE   |
| `POST /projects`                         | 1     | DONE   |
| `GET /projects`                          | 1     | DONE   |
| `GET /projects/{id}`                     | 1     | DONE   |
| `POST /screenplays/projects/{id}/upload` | 2     | DONE   |
| `GET /screenplays/projects/{id}`         | 2     | DONE   |
| `GET /screenplays/{id}`                  | 2     | DONE   |
| `GET /screenplays/{id}/scenes`           | 2     | DONE   |
| `POST /scenes/{id}/analyze`              | 3     | DONE   |
| `GET /scenes/{id}`                       | 3     | DONE   |
| `POST /screenplays/{id}/detect-scenes`   | 3     | DONE   |
| `POST /screenplays/{id}/full-pipeline`   | 3     | DONE   |
| `POST /screenplays/{id}/analyze`         | 3     | DONE   |
| `POST /shots/generate`                   | 4     | DONE   |
| `POST /shots/replacement-preview`         | 6.6   | DONE   |
| `PUT /scenes/{id}/location`               | IMP-02 | DONE |
| `GET /scenes/{id}/opening`                | IMP-02 | DONE |
| `POST /scenes/{id}/opening`               | IMP-02 | DONE |
| `GET /shots/{id}`                        | 4     | DONE   |
| `GET /scenes/{id}/shots`                 | 4     | DONE   |
| `PATCH /shots/{id}`                      | 5     | DONE   |
| `PUT /shots/{id}/reorder`                | 5     | DONE   |
| `DELETE /shots/{id}`                     | 5     | DONE   |
| `POST /shots/{id}/approve`               | 5     | DONE   |
| `POST /shots/{id}/storyboard`            | 7     | DONE   |
| `GET /shots/{id}/storyboard`             | 7     | TODO   |
| `PUT /projects/{id}/constraints`         | 4     | DONE   |
| `GET /projects/{id}/constraints`         | 4     | DONE   |
| `GET /projects/{id}/scenes/{scene_id}/constraints` | 4 | DONE |
| `PUT /projects/{id}/scenes/{scene_id}/constraints` | 4 | DONE |
| `DELETE /projects/{id}`                  | 1     | DONE   |
| `GET /export/json`                       | 7+    | STUB   |

---

## Research backlog

- Consider QLoRA fine-tuning only after evaluating the baseline pipeline.
