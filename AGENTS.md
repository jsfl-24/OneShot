# OneShot agent guide

Shared instructions for Codex and OpenCode. Build OneShot
one approved milestone at a time. Validate each step and stop at the assigned scope.

## Before changing anything

- Start with [Next session](docs/plan.md#next-session) and the header of
  [STATUS.md](docs/STATUS.md). Read the relevant [architecture](docs/ONESHOT.md)
  sections. Consult historical logs and migration instructions only as needed.
  Update the handoff after each milestone and keep verification in STATUS.md.
- Check `git status --short`, inspect relevant code and tests, and verify documented
  claims. A planned endpoint or a stub does not establish working behavior.
  Ask concise questions when unresolved choices affect scope, design, stack,
  contracts or data safety. Do not ask again about approved requirements.
- Separate planning from implementation for architectural or multi-module work.
  Obtain approval before significant architecture or data-model changes. Keep
  isolated fixes small. Never silently change APIs, schemas or behavior.
- Delegate research and independent plan review first. Coordinate implementation
  through sub-agents, parallelizing independent work with clear file ownership.
  Review and verify the combined result. If delegation is unavailable, perform
  the same work and review directly.
- Preserve existing changes. Avoid unrelated refactors and verify disuse before
  removing code, dependencies or files. Never discard user work. Commit or push
  only when requested. Keep secrets, uploads, databases, backups and vector data
  out of commits. Leave existing local data untouched during routine checks.

## Backend boundaries

- Under `src/oneshot/`, keep FastAPI routes in `api/` thin. Put orchestration
  and business rules in `services/`, extraction in `parsers/`, and model calls
  and retrieval behind replaceable interfaces in `ai/` and `rag/`. Reuse existing
  utilities. Keep SQLModel tables in `db_models.py` separate from Pydantic API
  schemas in `schemas.py`.
- Keep screenplays private. Use only local LiteRT inference via Gemma 4 E2B
  on port 8101 and EmbeddingGemma 300M on port 8100. Never send screenplay
  content to hosted AI. Require structured JSON/Pydantic output, surface
  validation failures and validate generated shots before persistence.
  The LLM must never access the database directly.
- Retrieve cinematic knowledge before shot generation and augment the prompt.
  On retrieval failure, stop generation without fallback. Return HTTP 502 for
  single requests or emit an error event on an open SSE batch stream.
  Reject mismatched embeddings and require re-ingestion. The pinned identity
  is `litert/embeddinggemma-300m` with 768 dimensions.
- Respect production constraints. Preserve approved shots during regeneration,
  deletion and reordering of drafts. Build optional storyboards from approved
  shots and isolate failures from the shot plan.
- SQLite foreign-key enforcement is disabled. Implement and test explicit
  child-first cleanup in services for every new relationship.

## Environment and verification

Use uv from the repository root for Python operations. Follow `pyproject.toml`
and `uv.lock`. The test and lint tools belong to the optional `dev` extra.

| Task | Command |
| --- | --- |
| Set up development | `uv sync --locked --extra dev` |
| Add a dependency | `uv add <package>` or `uv add --optional dev <package>` |
| Run the backend | `uv run --locked uvicorn oneshot.main:app` |
| Run tests | `uv run --locked --extra dev pytest` |
| Run focused tests | `uv run --locked --extra dev pytest tests/test_rag_pipeline.py` |
| Lint | `uv run --locked --extra dev ruff check src tests` |
| Build distributions | `uv build` |

- Check defaults in `src/oneshot/config.py`. Starting the app initializes tables
  and may seed Qdrant. Local mode allows one process per store (`data/qdrant`
  by default). Avoid reload, multiple workers and concurrent ingestion against
  that directory. Use configured HTTP mode for shared access.
- Add focused tests for changed behavior and regression tests for bug fixes.
  Run relevant pytest paths and Ruff after code changes, the full suite for
  cross-module changes and milestone completion, and the build for packaging
  changes. No type checker is
  configured. For documentation alone, verify references and run `git diff --check`.
- Use temporary test data and offline fixtures in `tests/`. Report live LiteRT
  and Qdrant checks separately from mocked tests. Keep responses concise.
  List changed files, actual check results, skips with reasons and unresolved
  issues. Never claim verification without evidence.

## Schema changes

1. Confirm the database target and inspect `uv run alembic current` and
   `uv run alembic heads`. The first revision alters existing tables.
   Verify baseline compatibility before upgrading. Never blindly stamp a
   database or rely on startup `create_all` to migrate existing tables.
2. Generate with `uv run alembic revision --autogenerate -m "<description>"`
   against an isolated compatible database at the prior head. Review the
   revision for SQLite compatibility, unintended changes and data preservation.
3. Test `uv run alembic upgrade head` on the isolated database, verify the
   schema and existing data, then apply to the approved target and verify
   the resulting revision. Never push schema changes directly.

## UI and skills

- Keep `/ui` a temporary backend testing harness. Production frontend work
  belongs to Phase 8. Read `DESIGN.md` and `.agents/skills/frontend-design/SKILL.md`
  before creating or reviewing UI. Follow the OneShot design system.
- Use `.agents/skills/ai-sdk/SKILL.md` only for explicitly approved Vercel
  AI SDK work. Python LiteRT and RAG tasks do not require npm packages or
  hosted gateways. Repository skills are pinned in `skills-lock.json`.
