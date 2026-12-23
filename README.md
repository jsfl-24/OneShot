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

Open [the temporary test interface](http://127.0.0.1:8000/ui/) or
[the API documentation](http://127.0.0.1:8000/docs) after starting FastAPI.
The [Vue + FastAPI + Tauri desktop skeleton](docs/plan.md#next-session)
is the next planned milestone. The commands above run the existing backend.

## Development guide

- [Product and architecture](docs/ONESHOT.md) covers domain rules and local services.
- [Roadmap](docs/plan.md) tracks tasks. [Status](docs/STATUS.md) records delivery and verification.
- [Design system](DESIGN.md) defines the interface and accessibility requirements.
- [Agent guide](AGENTS.md) covers engineering conventions, approved milestones and checks.
- [SQLite migrations](docs/MIGRATIONS.md) covers upgrades and recovery.


---
*OneShot © 2026. Built with LiteRT, FastAPI, SQLModel, and Qdrant.*
