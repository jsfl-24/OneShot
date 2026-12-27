# Set up OneShot on Windows

Install Git and [uv](https://docs.astral.sh/uv/getting-started/installation/).
Open PowerShell and run these commands. Keep this terminal at the repository root.

```powershell
git clone https://github.com/jsfl-24/OneShot.git
Set-Location OneShot
uv python install 3.13
Copy-Item .env.example .env
```

## Choose where the models come from

**Download the models.** The first install needs internet access for packages
and about 2.8 GB of model files. Sign in to Hugging Face, accept the
[EmbeddingGemma terms](https://huggingface.co/litert-community/embeddinggemma-300m)
and create a [read token](https://huggingface.co/settings/tokens) with access
to that repository. Enter it at the masked prompt in this terminal.

```powershell
$env:HF_TOKEN = [System.Net.NetworkCredential]::new('', (Read-Host 'Hugging Face token' -AsSecureString)).Password
```

**Reuse existing files.** If you have all three [pinned files](../models.json),
skip the token step. The default layout under the repository root is

```text
models/
  embeddinggemma-300m/
    embeddinggemma-300M_seq2048_mixed-precision.tflite
    sentencepiece.model
  gemma-4-E2B/
    gemma-4-E2B-it.litertlm
```

To use this layout elsewhere, add `ONESHOT_MODELS_DIR=D:/Models` to the
repository's local `.env`. For separate locations, set any of these overrides
in the same file. Each override must point to an existing file.

```dotenv
EMBEDDING_MODEL_PATH=D:/Embeddings/embeddinggemma-300M_seq2048_mixed-precision.tflite
TOKENIZER_PATH=D:/Embeddings/sentencepiece.model
MODEL_PATH=E:/LLM/gemma-4-E2B-it.litertlm
```

Relative paths start at the repository root. Keep tokens, local settings and
model files out of Git.

## Install and verify

```powershell
.\scripts\setup.ps1
```

Setup installs the three locked Python environments and Vue dependencies,
then verifies each file's size and SHA-256. It downloads missing files in the
shared folder and leaves mismatched files untouched. Correct any path errors
and rerun setup. If you set a temporary token, clear it after setup with
`Remove-Item Env:HF_TOKEN`.

To check offline reuse, disconnect from the network after setup and run

```powershell
uv run --offline --no-sync python scripts/download_models.py
```

Expect three `Verified existing file` messages. The `--offline` flag applies
to uv only. The downloader still tries to fetch missing files.

## Start and stop

Run `.\scripts\start-dev.ps1`. To launch offline after setup, set these
variables in the launcher terminal first:

```powershell
$env:UV_OFFLINE = '1'
$env:npm_config_offline = 'true'
.\scripts\start-dev.ps1
```

Open the
[Vue workspace](http://127.0.0.1:5173/) and check **Service diagnostics**.
If a model fails to load, check the affected service window for details.
Correct its settings, restart that service and choose **Retry checks**.
On a new workspace the cinematic knowledge index takes time to populate.
If it remains unavailable after EmbeddingGemma is ready, restart FastAPI
once with EmbeddingGemma running and retry the checks.

To stop OneShot, press **Ctrl+C** in each of the four windows for Vue (5173),
FastAPI (8000), EmbeddingGemma (8100) and LiteRT LLM (8101). Close the windows
once the prompts return. Stop an existing session before launching another.
