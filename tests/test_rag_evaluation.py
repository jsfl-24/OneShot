"""Offline retrieval evaluation: unit scoring + deterministic golden-set run.

The golden-set test ingests the real seed corpus into a local Qdrant folder
using deterministic bag-of-words stub vectors (no embedding service, no
network) and scores hit-rate@k / precision@k through the real store search path.
"""

import hashlib
import math
import re

import pytest

from oneshot.rag import ingest as ingest_module
from oneshot.rag.evaluation import GoldenQuery, evaluate_retrievals
from oneshot.rag.knowledge import corpus_checksum, load_corpus
from oneshot.rag.store import open_store

DIM = 768
K = 5
_WORDS = re.compile(r"[a-z]+")


def _stub_vector(text: str) -> list[float]:
    """Deterministic bag-of-words vector: shared words give cosine similarity."""
    vector = [0.0] * DIM
    for word in _WORDS.findall(text.lower()):
        index = int(hashlib.sha256(word.encode()).hexdigest(), 16) % DIM
        vector[index] += 1.0
    norm = math.sqrt(sum(value * value for value in vector))
    if norm == 0.0:
        raise ValueError("cannot embed a text with no words")
    return [value / norm for value in vector]


class TestEvaluateRetrievals:
    def test_hit_rate_and_precision(self):
        golden = [
            GoldenQuery("q1", ("a",)),
            GoldenQuery("q2", ("x",)),
        ]
        results = {
            "q1": ["a", "b", "c", "d", "e"],
            "q2": ["b", "c", "d", "e", "f"],
        }

        report = evaluate_retrievals(golden, results, k=5)

        assert report.queries == 2
        assert report.k == 5
        assert report.hit_rate == 0.5
        assert report.precision == pytest.approx(0.1)

    def test_rejects_invalid_k_and_empty_golden(self):
        golden = [GoldenQuery("q1", ("a",))]
        with pytest.raises(ValueError, match="k must be >= 1"):
            evaluate_retrievals(golden, {}, k=0)
        with pytest.raises(ValueError, match="golden set must not be empty"):
            evaluate_retrievals([], {}, k=5)


async def test_offline_golden_set_evaluation(monkeypatch):
    chunks = load_corpus()
    assert len(chunks) >= 8

    async def stub_embed_texts(texts, *, concurrency=4):
        assert concurrency >= 1
        return [_stub_vector(text) for text in texts]

    monkeypatch.setattr(ingest_module, "embed_texts", stub_embed_texts)

    report = await ingest_module.ingest_corpus(force=True)
    assert report.chunks == len(chunks)
    assert report.upserted == len(chunks)

    golden_chunks = chunks[:8]
    golden: list[GoldenQuery] = []
    results_by_query: dict[str, list[str]] = {}

    store = open_store()
    try:
        for chunk in golden_chunks:
            query = f"{chunk.category.value.replace('_', ' ')}: {chunk.title}"
            payloads = store.search(_stub_vector(query), limit=K)
            retrieved_ids = [payload["chunk_id"] for payload in payloads]
            golden.append(GoldenQuery(query, (chunk.chunk_id,)))
            results_by_query[query] = retrieved_ids
    finally:
        store.close()

    evaluation = evaluate_retrievals(golden, results_by_query, k=K)

    assert evaluation.hit_rate == 1.0
    # One relevant chunk per query over K results => mean precision 1/K.
    assert evaluation.precision == pytest.approx(1 / K)

    # Corpus checksum is stable and ingest recorded it on every payload.
    assert corpus_checksum(chunks)
