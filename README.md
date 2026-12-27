# OneShot

Local filmmaking pre-production. Import a screenplay, analyze scenes, plan and approve shots, then export the approved plan as CSV or PDF.

## Quick start on Windows

You’ll need Git, PowerShell, an internet connection for setup, and disk space for the dependencies and about 2.8 GB of models.

### 1. Install uv

Run the Windows installer in PowerShell, then open a new terminal and run `uv --version` to confirm it’s available. [Official uv installation guide](https://docs.astral.sh/uv/getting-started/installation/)

```powershell
powershell -ExecutionPolicy ByPass -Command "Invoke-RestMethod https://astral.sh/uv/install.ps1 | Invoke-Expression"
```

### 2. Clone OneShot

```powershell
git clone https://github.com/jsfl-24/OneShot.git
Set-Location OneShot
```

### 3. Set up OneShot

For a first model download, sign in to Hugging Face, accept the EmbeddingGemma terms, and create a token with read access to the model. Enter the token at the masked prompt in the same terminal. If you already have the pinned files, see [how to reuse them](#bundled-ai-services). [EmbeddingGemma access](https://huggingface.co/litert-community/embeddinggemma-300m) · [Hugging Face tokens](https://huggingface.co/settings/tokens)

```powershell
$env:HF_TOKEN = [System.Net.NetworkCredential]::new('', (Read-Host 'Hugging Face token' -AsSecureString)).Password
```

From the clone root, run one setup command.

```powershell
.\scripts\setup.ps1
```

Setup uses uv to create a separate `.venv` for OneShot and each bundled AI service from their committed `uv.lock` files. The services use Python 3.13, which uv can install as needed. Setup also installs the pinned Vue dependencies and downloads missing model files from the [manifest](models.json) into `models/`, verifying their SHA-256 checksums. A fresh clone recreates its environments locally. Run project commands with `uv run`.

### 4. Launch OneShot

```powershell
.\scripts\start-dev.ps1
```

Open [OneShot at localhost:5173](http://127.0.0.1:5173/). The launcher starts Vue, FastAPI, and both bundled AI services. To stop them, press **Ctrl+C** in each of the four PowerShell windows.

## Bundled AI services

Gemma 4 E2B handles local text generation. EmbeddingGemma 300M uses a separate tokenizer file and provides embeddings for the cinematic knowledge index.

To reuse an existing folder with the layout in the [contributor guide](docs/CONTRIBUTING.md#choose-where-the-models-come-from), copy `.env.example` to `.env` if you don’t already have one. Set `ONESHOT_MODELS_DIR` to that folder before running setup. The guide also covers individual file paths and offline reuse. Keep `.env`, model files, and virtual environments out of Git.

## Development

- Run backend tests with `uv run --locked --extra dev pytest`.
- For setup troubleshooting and offline use, see the [contributor guide](docs/CONTRIBUTING.md).
- For existing databases, check the [migration guide](docs/MIGRATIONS.md) before starting FastAPI.
- See the [architecture](docs/ONESHOT.md), [roadmap](docs/plan.md#next-session), and [design system](DESIGN.md).
