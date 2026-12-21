# OneShot: Cinematic Shot Planning

OneShot is a privacy-preserving, local-first cinematic shot planning tool. It streamlines the translation of screenplays into structured shot lists by leveraging on-device LLMs and vector-based cinematic knowledge retrieval.

## Project Brief
OneShot is designed for filmmakers who require a robust, structured way to decompose screenplays into shots while maintaining creative control. 
- **Privacy-Preserving**: All inference runs locally. No data leaves your machine.
- **Cinematic Knowledge (RAG)**: Uses a curated cinematic corpus (shot types, composition, camera techniques, lenses) to augment shot generation, ensuring shot suggestions adhere to professional film grammar.
- **LiteRT-Native**: Powered by Google’s LiteRT (on-device) inference, utilizing Gemma 4 E2B for generation and EmbeddingGemma 300M for knowledge retrieval.

## System Requirements
- **OS**: Windows, macOS, or Linux.
- **Python**: 3.11+ (development environment uses 3.13)
- **Tooling**: [uv](https://docs.astral.sh/uv/) (required for environment and dependency management).
- **Services**:
  - `litert_llm_service` (Gemma 4 E2B, `:8101`)
  - `embeddinggemma-service` (EmbeddingGemma 300M, `:8100`)

## Installation & Setup
1. **Clone the repository**:
   ```bash
   git clone <repo-url>
   cd OneShot
   ```
2. **Environment Setup**:
   The project uses `uv` to manage the virtual environment and dependencies defined in `pyproject.toml`.
   ```bash
   uv sync --locked --extra dev
   ```
3. **Configuration**:
   For a new installation, copy `.env.example` to `.env` and adjust the database URL and service endpoints.
   For an existing installation, [check the database revision and migrate](docs/MIGRATIONS.md) before starting the backend.

## External Embedding Service
The embedding functionality is handled by a separate repository: **[embeddinggemma-service](https://github.com/jsfl-24/embeddinggemma-service)**.
- This repository runs as a standalone HTTP service to provide 768-dimensional embeddings using LiteRT.
- Ensure the service is cloned, configured, and running on port `:8100` before starting the OneShot backend.
- Refer to the `embeddinggemma-service` README for model file downloads and specific setup instructions.

## Running the Application
Always run commands through `uv` to ensure the correct environment:
```bash
# Local Qdrant allows one process per store. Avoid reload and multiple workers.
uv run --locked uvicorn oneshot.main:app

# Run tests
uv run --locked --extra dev pytest
```

## Contributing
We follow a structured milestone-based development workflow.
1. **Milestones**: Tasks are tracked in `docs/plan.md`. Please do not start work on a milestone unless it is marked "Next".
2. **Code**: Adhere to the existing layout (`src/oneshot/`, `tests/`). All new features require unit tests.
3. **Linting**: Run `uv run --locked --extra dev ruff check src tests` before submitting any changes.
4. **Data**: Qdrant vector store files are located in `data/qdrant` and are excluded from git.

---
*OneShot © 2026. Built with LiteRT, FastAPI, SQLModel, and Qdrant.*
