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

## Bundled AI services

The [EmbeddingGemma service](services/embedding-service/README.md) and
[LiteRT LLM service](services/llm-service/README.md) each use Python 3.13 and
their own uv lockfile. The default layout is:

```text
models/
├── embeddinggemma-300m/
│   ├── embeddinggemma-300M_seq2048_mixed-precision.tflite
│   └── sentencepiece.model
└── gemma-4-E2B/
    └── gemma-4-E2B-it.litertlm
```

[models.json](models.json) pins the Hugging Face repository, revision, size,
and SHA-256 for each file. EmbeddingGemma downloads require accepting
[Google's model terms on Hugging Face](https://huggingface.co/litert-community/embeddinggemma-300m).

To reuse this layout in a directory you already have, add to OneShot's `.env`:

```dotenv
ONESHOT_MODELS_DIR=D:/LLM/liteRT
```

For files stored separately, set `EMBEDDING_MODEL_PATH`, `TOKENIZER_PATH`, or
`MODEL_PATH`. Each file override takes precedence over the shared folder.
Relative paths start at the OneShot root. Process environment values override
the service's `.env`, which overrides OneShot's `.env` for each setting.
If a file is missing, check the setting and resolved path logged at startup.

### Download missing models

Run this from the OneShot root:

```powershell
uv run --locked python scripts/download_models.py
```

The downloader uses the configured models folder or `models/` by default.
It verifies existing files in place and saves missing files only after the
size and SHA-256 match the manifest. Individual file overrides must already
exist. If a file fails verification, pick a different models folder or correct
the path before running the command again.

Only if you need to download EmbeddingGemma, accept Google's model terms and
set `HF_TOKEN` to a Hugging Face token with read access in the current terminal.
Interrupted transfers retry up to three total attempts. Each retry starts
that file from the beginning and keeps files that have already been verified.

### Start the services

Run the bundled services from the OneShot root in separate terminals:

```powershell
uv run --project services/embedding-service --locked --extra server uvicorn embeddinggemma_service.main:app --host 127.0.0.1 --port 8100
uv run --project services/llm-service --locked --extra server uvicorn litert_llm_service.main:app --host 127.0.0.1 --port 8101
```

## Running the Application
On this Windows development machine, run all four local processes from the
repository root:

```powershell
.\scripts\start-dev.ps1
```

Open the [OneShot Vue workspace](http://127.0.0.1:5173/).
The launcher defaults to the external EmbeddingGemma and LiteRT LLM service directories,
then runs the OneShot API and Vite frontend in separate PowerShell processes.
Override the first two paths with `-EmbeddingPath` and `-LlmPath` if needed.
Set up the two model services before the first launch. For Vue, the launcher
uses the OneShot uv environment to run Node.js and npm, then installs the
locked frontend dependencies with the pinned pnpm version. Global Node.js
and pnpm installations are optional.

Always run commands through `uv` to ensure the correct environment:
```bash
# Local Qdrant allows one process per store. Avoid reload and multiple workers.
uv run --locked uvicorn oneshot.main:app

# Run tests
uv run --locked --extra dev pytest
```

Open [the API documentation](http://127.0.0.1:8000/docs) after starting FastAPI.
See the [Phase 8.1 roadmap](docs/plan.md#next-session) for the remaining desktop work.

### Optional storyboard images

Run [Stable Diffusion WebUI with its API enabled](https://github.com/AUTOMATIC1111/stable-diffusion-webui/wiki/API)
on the same machine, with an image checkpoint loaded. Add
`STORYBOARD_IMAGE_URL=http://127.0.0.1:7860` to `.env` and restart FastAPI.
In **Shot Planning → Storyboard**, generate a prompt for an approved shot,
then choose **Generate image**. The image stays in the open preview. Leave
the setting empty to disable image requests.

## Development guide

- [Product and architecture](docs/ONESHOT.md) covers domain rules and local services.
- [Roadmap](docs/plan.md) tracks tasks. [Status](docs/STATUS.md) records delivery and verification.
- [Design system](DESIGN.md) defines the interface and accessibility requirements.
- [Agent guide](AGENTS.md) covers engineering conventions, approved milestones and checks.
- [SQLite migrations](docs/MIGRATIONS.md) covers upgrades and recovery.


---
*OneShot © 2026. Built with LiteRT, FastAPI, SQLModel, and Qdrant.*
