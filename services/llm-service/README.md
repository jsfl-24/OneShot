# litert-llm-service

Local FastAPI HTTP service that serves a **Gemma 4 E2B** LiteRT Large Model (`.litertlm`) through the **`litert_lm` runtime** (`litert-lm-api`).

Exposes an OpenAI-compatible chat endpoint (`/v1/chat/completions`) plus health/metadata routes. No third-party hosted AI — inference runs fully on this machine.

## Requirements

- Python 3.13
- [uv](https://docs.astral.sh/uv/)
- Model files (downloaded separately, **not** bundled):
  - `models/gemma-4-E2B/gemma-4-E2B-it.litertlm` (~2.4 GB), a self-contained LiteRT-LM container with its own tokenizer and weights.

## Installation

```powershell
uv sync --locked --extra server --extra dev
```

This creates `.venv`, installs `litert-lm-api`, `fastapi`, `pydantic-settings`, `uvicorn`, and dev tooling (`pytest`).

## Configuration

See [OneShot model configuration](../../README.md#bundled-ai-services) to reuse an existing model file.

| Variable | Default | Description |
| --- | --- | --- |
| `HOST` | `127.0.0.1` | Bind address |
| `PORT` | `8101` | Bind port |
| `MODEL_PATH` | `models/gemma-4-E2B/gemma-4-E2B-it.litertlm` | Path to the `.litertlm` model |
| `MODEL_NAME` | `gemma-4-E2B-it` | Model name returned by the API |
| `MAX_NEW_TOKENS` | `256` | Default cap for generated tokens |
| `NUM_THREADS` | `4` | LiteRT CPU threads |
| `TEMPERATURE` | `0.0` | Sampling temperature (greedy when `0.0`) |
| `TOP_K` | `40` | Top-k sampling |
| `TOP_P` | `0.95` | Top-p sampling |

## Running the server

```powershell
uv run --locked --extra server uvicorn litert_llm_service.main:app --host 127.0.0.1 --port 8101
```

The model is loaded once at startup, reused for every request. If loading fails, the server still boots and serves `GET /health`; the failure is logged and `/v1/*` routes return `503`.

## API usage

Interactive docs at `http://127.0.0.1:8101/docs`.

### POST /v1/chat/completions

```bash
curl -X POST http://127.0.0.1:8101/v1/chat/completions \
  -H "Content-Type: application/json" \
  -d '{"model":"gemma-4-E2B-it","messages":[{"role":"system","content":"You are helpful."},{"role":"user","content":"Hello!"}],"max_tokens":64}'
```

Response (OpenAI-compatible):

```json
{
  "id": "chatcmpl-abc123",
  "object": "chat.completion",
  "created": 1700000000,
  "model": "gemma-4-E2B-it",
  "choices": [
    {"index": 0, "message": {"role": "assistant", "content": "..."},
     "finish_reason": "stop"}
  ],
  "usage": {"prompt_tokens": 5, "completion_tokens": 3, "total_tokens": 8}
}
```

### Other endpoints

- `GET /health` — always `200 {"status":"ok"}` even if the model failed to load.
- `GET /v1/models` — `{"model","max_new_tokens","runtime":"litert"}`, `503` if the model is not loaded.

## CLI usage

```powershell
uv run litert-llm-service "Explain quantum entanglement in one sentence."
# or
uv run python -m litert_llm_service.cli "Explain quantum entanglement in one sentence."
```

## Testing

```powershell
uv run pytest
```

Tests are unit-only (schema validation, healthy `TestClient` with the model loader stubbed, `LiteRTEngine` against a fake `litert_lm`) — the 2.4 GB model is **not** loaded during tests.

## Architecture

```text
FastAPI (api/)
    |
    v
LLMService (services/llm_service.py)      messages -> text
    |
    `--- LiteRTEngine (services/litert_engine.py)   litert_lm.Engine + Conversation
```

- `litert_lm.Engine` handles loading the `.litertlm` container, tokenization, KV-cache management and autoregressive decoding internally.
- A fresh `Conversation` is created per request (each call is stateless); history is seeded via `create_conversation(messages=...)` and the final message drives completion.
- Calls are serialized with a lock because the engine is not safe for concurrent conversation use.
- `temperature`/`top_k`/`top_p` are passed through to `litert_lm.SamplerConfig` when they deviate from greedy defaults.

## Troubleshooting

- **`503 model is not loaded`** — check `MODEL_PATH` exists; `/health` still answers.
- **Slow startup** — a 2.4 GB model takes a while to load at startup.
- **Never loads the model in tests** — tests monkeypatch `_build_services` and `litert_lm`.
