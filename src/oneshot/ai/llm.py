"""LLM and embedding abstraction layer (LiteRT only).

All inference happens on-device through the LiteRT services:

- ``litert`` -> Gemma 4 E2B on ``LITERT_LLM_URL`` (OpenAI-compatible chat
  completions); EmbeddingGemma 300M on ``LITERT_EMBEDDING_URL``.

LiteRT is the only inference path; no other provider can be selected. Keep this
module the single integration point for model serving (spec §4, §9). Never call
providers directly from routes or services.
"""

import math
from ipaddress import ip_address

# pyrefly: ignore [missing-import]
import httpx

from oneshot.config import settings

_CONNECT_TIMEOUT = 10.0


class ModelReadinessError(RuntimeError):
    """A model check failed with a message suitable for diagnostics."""


def _readiness_url(base_url: str, setting: str, path: str) -> str:
    try:
        url = httpx.URL(base_url)
        if url.scheme in {"http", "https"} and url.host:
            return f"{base_url.rstrip('/')}{path}"
    except httpx.InvalidURL:
        pass
    raise ModelReadinessError(f"{setting} must be an HTTP or HTTPS service URL.")


def _check_readiness_response(
    response: httpx.Response, *, path_settings: str, url_setting: str,
) -> None:
    if response.status_code == 503:
        issue = response.headers.get("X-OneShot-Model-Issue")
        if issue == "missing_files":
            raise ModelReadinessError(
                f"Model files are missing. Check {path_settings} or ONESHOT_MODELS_DIR."
            )
        if issue == "invalid_config":
            raise ModelReadinessError(
                "The model service configuration is invalid. Check its .env and startup log."
            )
        if issue == "load_failed":
            raise ModelReadinessError(
                "The model files could not be loaded. Check the model files and startup log."
            )
        raise ModelReadinessError(
            "The service responded, but its model is not ready. Check its startup log."
        )
    if response.status_code == 404:
        raise ModelReadinessError(f"The model endpoint was not found. Check {url_setting}.")
    response.raise_for_status()


async def check_llm() -> str:
    """Check that the configured model is loaded without running generation."""
    url_setting = "LITERT_LLM_URL"
    url = _readiness_url(settings.LITERT_LLM_URL, url_setting, "/v1/models")
    async with httpx.AsyncClient(timeout=3, trust_env=False) as client:
        response = await client.get(url)
        _check_readiness_response(response, path_settings="MODEL_PATH", url_setting=url_setting)
    if response.json().get("model") != settings.LITERT_LLM_MODEL:
        raise ModelReadinessError("The service reports a different model. Check LITERT_LLM_MODEL.")
    return f"{settings.LITERT_LLM_MODEL} is loaded."


async def check_embeddings() -> str:
    """Check inference with fixed text. The models endpoint only reports configuration."""
    url_setting = "LITERT_EMBEDDING_URL"
    url = _readiness_url(settings.LITERT_EMBEDDING_URL, url_setting, "/v1/embeddings")
    async with httpx.AsyncClient(timeout=httpx.Timeout(10, connect=3), trust_env=False) as client:
        response = await client.post(
            url,
            json={"input": "OneShot readiness check", "normalize": False},
        )
        _check_readiness_response(
            response,
            path_settings="EMBEDDING_MODEL_PATH and TOKENIZER_PATH",
            url_setting=url_setting,
        )
    data = response.json()
    vector = data["embedding"]
    dimension = settings.EMBEDDING_DIMENSION
    if data.get("model") != settings.LITERT_EMBEDDING_MODEL:
        raise ModelReadinessError(
            "The service reports a different model. Check LITERT_EMBEDDING_MODEL."
        )
    if data.get("dimension") != dimension or len(vector) != dimension:
        raise ModelReadinessError(
            f"The service returned an unexpected embedding size. OneShot expects {dimension} values."
        )
    if (
        not all(isinstance(value, (int, float)) and math.isfinite(value) for value in vector)
        or not any(vector)
    ):
        raise ValueError("Unexpected EmbeddingGemma model or embedding")
    return f"{settings.LITERT_EMBEDDING_MODEL} returned a {dimension}-dimension embedding."


def _inference_timeout() -> httpx.Timeout:
    """Read timeout from settings (on-device LiteRT decodes slowly)."""
    return httpx.Timeout(float(settings.LLM_TIMEOUT_SECONDS), connect=_CONNECT_TIMEOUT)


def _client() -> httpx.AsyncClient:
    return httpx.AsyncClient(timeout=_inference_timeout())


async def generate(
    prompt: str,
    model: str | None = None,
    provider: str | None = None,
    temperature: float | None = None,
    max_tokens: int | None = None,
    json_schema: dict | None = None,
    *,
    local_only: bool = False,
) -> str:
    """Generate text using LiteRT.

    ``temperature`` is retained for API compatibility; the LiteRT payload does
    not send it. ``json_schema`` requests JSON output where supported
    (best-effort; parsing + Pydantic validation remains the enforcement point).
    """
    provider = provider or settings.LLM_PROVIDER
    if provider != "litert":
        raise ValueError(f"Unsupported provider {provider!r}: only 'litert' is supported.")
    if model is None:
        model = settings.LITERT_LLM_MODEL
    max_tokens = settings.LLM_MAX_TOKENS if max_tokens is None else max_tokens

    return await _generate_litert(prompt, model, max_tokens, json_schema, local_only=local_only)


async def embed(
    text: str,
    model: str | None = None,
    provider: str | None = None,
) -> list[float]:
    """Generate an embedding vector for ``text`` using LiteRT."""
    provider = provider or settings.EMBEDDING_PROVIDER
    if provider != "litert":
        raise ValueError(f"Unsupported provider {provider!r}: only 'litert' is supported.")
    if model is None:
        model = settings.LITERT_EMBEDDING_MODEL

    return await _embed_litert(text, model)


def _loopback_url() -> str:
    try:
        url = httpx.URL(settings.LITERT_LLM_URL)
        is_local = url.host == "localhost" or ip_address(url.host).is_loopback
    except (httpx.InvalidURL, ValueError):
        raise ValueError("Breakdown suggestions need a loopback LiteRT service URL.") from None
    if url.scheme not in {"http", "https"} or not is_local or url.query or url.fragment:
        raise ValueError("Breakdown suggestions need a loopback LiteRT service URL.")
    return str(url)


async def _generate_litert(
    prompt: str, model: str, max_tokens: int, json_schema: dict | None = None, *,
    local_only: bool = False,
) -> str:
    payload: dict = {
        "model": model,
        "messages": [{"role": "user", "content": prompt}],
        "max_tokens": max_tokens,
    }
    if json_schema is not None:
        payload["response_format"] = {"type": "json_object"}
    base_url = _loopback_url() if local_only else settings.LITERT_LLM_URL
    client = httpx.AsyncClient(timeout=_inference_timeout(), trust_env=False) if local_only else _client()
    async with client:
        response = await client.post(
            f"{base_url.rstrip('/')}/v1/chat/completions",
            json=payload,
        )
        response.raise_for_status()
    data = response.json()

    try:
        message = data["choices"][0].get("message", {})
        text = (message.get("content") or "").strip()
    except (KeyError, IndexError, TypeError):
        raise ValueError(f"LiteRT returned an unexpected payload: {data}")

    if not text:
        raise ValueError(f"LiteRT returned no text for model {model!r}: {data}")
    return text


async def _embed_litert(text: str, model: str) -> list[float]:
    async with _client() as client:
        response = await client.post(
            f"{settings.LITERT_EMBEDDING_URL}/v1/embeddings",
            json={"input": text, "normalize": False},
        )
        response.raise_for_status()
    data = response.json()

    if "embedding" in data:
        return [float(x) for x in data["embedding"]]
    raise ValueError(f"LiteRT returned an unexpected embedding payload: {data}")
