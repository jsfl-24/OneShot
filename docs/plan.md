# OneShot Development Plan

> Authoritative task checklist derived from `ONESHOT.md`.
> Mark phases/tasks done as they are completed. Next phase should not start until the current one passes verification.

---

## Project Goal

Build a local-first, AI-assisted filmmaking pre-production system that ingests screenplays (PDF/DOCX/TXT), parses scenes, generates cinematic shot plans, validates them, optionally generates storyboard images, and exports production plans — all without requiring hosted AI services.

---

## Tech Stack

| Layer                        | Technology                                                                                                                                           |
| ---------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------- |
| Language                     | Python                                                                                                                                               |
| Env/Package Mgmt             | uv — virtualenv + dependency manager                                                                                                                |
| API Framework                | FastAPI                                                                                                                                              |
| Validation/Schemas           | Pydantic                                                                                                                                             |
| DB                           | SQLite via SQLModel                                                                                                                                  |
| PDF Extraction               | PyMuPDF                                                                                                                                              |
| DOCX Extraction              | python-docx                                                                                                                                          |
| Vector DB                    | Qdrant                                                                                                                                               |
| LLM serving                  | LiteRT local serving — **Gemma 4 E2B** (`litert_llm_service` on :8101); only inference path                                                     |
| RAG Embeddings               | EmbeddingGemma 300M via LiteRT (`embeddinggemma-service` on :8100); 768-dim, pinned signature                                                     |
| Version Control              | Git + GitHub                                                                                                                                         |

---

## Architecture Rules (apply to ALL phases)

- [ ] API routes remain thin: `route -> service -> domain -> persistence -> AI layer`
- [ ] DB models (`db_models.py`) stay separate from Pydantic schemas (`schemas.py`)
- [ ] LLM calls are isolated behind `ai/llm.py` — never called directly from routes or services
- [ ] All AI output is structured JSON validated through Pydantic before persisting
- [ ] LLM never touches the database directly
- [ ] Every generated shot is validated before storage
- [ ] Errors surface clearly — no silent discards
- [ ] Each module has its own tests
- [ ] Privacy: no external AI/API calls by default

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
- [X] Scene `context` injection (`first_scene`, `location_changed`, `new_characters`) + cinematography rules: establishing shot on location change (and first scene), emotional Close-Up, Extreme Close-Up character intro (≤2/scene)
- [X] Pre-generation constraints dialog (per-scene + batch): Save & generate / Skip / Cancel; prefilled with effective constraints + per-field override state (applied iff differs from project defaults); scene edits → scene overrides, batch edits → project defaults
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
- Constraints: project defaults + per-scene field-level overrides; NULL DB columns mean "inherit" (project -> scene merge in `effective_constraints`); applied via prompt injection + post-generation validation (violations excluded and reported in `warnings`, never silently discarded)
- Regeneration: `replace_existing=false` default -> 409 unless shots replaced; approved shots are never deleted (drafts only)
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

**Status:** COMPLETE — M6.1–M6.2 approved; M6.3–M6.5 implemented and verified (suite 218 passed + live LiteRT evaluation 2026-12-16)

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

## Phase 7: Storyboard Generation

**Status:** NOT STARTED

### Goals

Generate storyboard prompts from approved shots and optionally generate images. Failures must not corrupt the shot plan.

### Tasks

- [ ] Define `StoryboardPrompt` and `StoryboardImage` DB models
- [ ] Generate DB migration
- [ ] Implement prompt builder: take approved shot -> generate image generation prompt
- [ ] Implement optional image generation (local model or placeholder)
- [ ] `POST /shots/{shot_id}/storyboard` — generate storyboard prompt for a shot
- [ ] `GET /shots/{shot_id}/storyboard` — retrieve storyboard for a shot
- [ ] Ensure storyboard failures are caught and logged without affecting shots
- [ ] Add tests

---

## Phase 8: Frontend

**Status:** NOT STARTED

### Goals

Build UI only after backend is stable. Prioritize core workflow over polish.

### Tasks

- [ ] Load `frontend-design` skill and establish design system (`DESIGN.md`)
- [ ] Project dashboard — list projects, create new project
- [ ] Screenplay upload view — drag-and-drop, format selection
- [ ] Scene browser — navigate scenes, view heading/location/raw text/analyzed data
- [ ] Shot list editor — view, edit, reorder, delete shots per scene
- [ ] Shot validation feedback — show errors/warnings inline
- [ ] Approval workflow — mark shots as approved
- [ ] Production constraints form — input and save constraints per project
- [ ] Export view — download JSON production plan
- [ ] Responsive layout, error states, loading states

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
| `GET /shots/{id}`                        | 4     | DONE   |
| `GET /scenes/{id}/shots`                 | 4     | DONE   |
| `PATCH /shots/{id}`                      | 5     | DONE   |
| `PUT /shots/{id}/reorder`                | 5     | DONE   |
| `DELETE /shots/{id}`                     | 5     | DONE   |
| `POST /shots/{id}/approve`               | 5     | DONE   |
| `POST /shots/{id}/storyboard`            | 7     | TODO   |
| `GET /shots/{id}/storyboard`             | 7     | TODO   |
| `PUT /projects/{id}/constraints`         | 4     | DONE   |
| `GET /projects/{id}/constraints`         | 4     | DONE   |
| `DELETE /projects/{id}`                  | 1     | DONE   |
| `GET /export/json`                       | 7+    | STUB   |

---

## Notes

- **Never skip phases.** Complete and verify each before starting the next.
- **LLM is replaceable** — the final model is not permanently selected. Keep `ai/llm.py` as the single abstraction point.
- **QLoRA fine-tuning** is optional and only considered after the baseline pipeline works and has been evaluated.
- **RAG is mandatory** — cinematic knowledge retrieval must be part of the shot-generation pipeline; the pipeline is not complete without it.
- **LLM/RAG inference** - LiteRT only (fully local, privacy-first): LLM via `litert_llm_service` (Gemma 4 E2B), embeddings via `embeddinggemma-service` (EmbeddingGemma 300M, 768-dim, pinned signature). No alternative model providers; changing the embedding model requires re-ingesting the knowledge collection.
- **Storyboard failures must not corrupt the shot plan.**
- **Privacy first** — no external AI/API calls unless the user explicitly configures them.
