"""Bounded checks for the local services used by the workspace."""

import asyncio
from collections.abc import Awaitable, Callable

from httpx import ConnectError, TimeoutException

from oneshot.ai import llm
from oneshot.config import settings
from oneshot.rag.store import CollectionMismatchError, open_store
from oneshot.schemas import ServiceDiagnostic


def _indexed_points() -> int:
    if settings.RAG_QDRANT_MODE.strip().lower() == "local" and not (
        settings.RAG_QDRANT_PATH / "meta.json"
    ).is_file():
        return 0
    store = open_store(timeout=3)
    try:
        return store.indexed_points(settings.EMBEDDING_DIMENSION)
    finally:
        store.close()


async def _check_knowledge() -> str:
    points = await asyncio.to_thread(_indexed_points)
    if not points:
        raise RuntimeError("The cinematic knowledge index is empty or missing.")
    return f"Cinematic knowledge index opened with {points} stored entries."


async def _probe(
    service_id: str, label: str, check: Callable[[], Awaitable[str]], failure: str,
    *, timeout: int = 4,
) -> ServiceDiagnostic:
    status = "unavailable"
    try:
        async with asyncio.timeout(timeout):
            detail = await check()
    except (TimeoutError, TimeoutException):
        detail = "Check timed out. Retry."
    except ConnectError:
        detail = "Could not reach the local service. Start it or check its configured address."
    except llm.ModelReadinessError as error:
        detail = str(error)
    except CollectionMismatchError:
        detail = "The index dimension differs from the configured embedding dimension."
    except Exception:  # noqa: BLE001 - failed probes must not hide the other rows
        detail = failure
    else:
        status = "ready"
    return ServiceDiagnostic(id=service_id, label=label, status=status, detail=detail)


async def check_services() -> list[ServiceDiagnostic]:
    return list(
        await asyncio.gather(
            _probe(
                "llm", "LiteRT LLM", llm.check_llm,
                "Check that the LiteRT service has loaded the configured model.",
            ),
            _probe(
                "embedding", "EmbeddingGemma", llm.check_embeddings,
                "Check that EmbeddingGemma can serve the configured model and dimension.",
                timeout=10,
            ),
            _probe(
                "knowledge", "Cinematic knowledge", _check_knowledge,
                "The knowledge index is missing, empty, or inaccessible. Retry once it is available.",
            ),
        )
    )
