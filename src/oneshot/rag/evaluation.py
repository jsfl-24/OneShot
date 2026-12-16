"""Offline retrieval evaluation helpers (hit-rate@k and precision@k).

Pure scoring logic with no I/O, so retrieval quality can be measured with
deterministic stub vectors in tests and with real LiteRT vectors in M6.5.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass

__all__ = ["EvaluationReport", "GoldenQuery", "evaluate_retrievals"]


@dataclass(frozen=True)
class GoldenQuery:
    """One golden-set entry: a query and the chunk ids a good retrieval returns."""

    query: str
    expected_chunk_ids: tuple[str, ...]


@dataclass(frozen=True)
class EvaluationReport:
    """Aggregated retrieval quality over a golden set at a fixed ``k``."""

    k: int
    queries: int
    hit_rate: float
    precision: float


def evaluate_retrievals(
    golden: Sequence[GoldenQuery],
    results_by_query: Mapping[str, Sequence[str]],
    *,
    k: int,
) -> EvaluationReport:
    """Score retrieved chunk-id lists against ``golden`` at cutoff ``k``.

    ``hit_rate`` is the fraction of queries with at least one expected chunk in
    the top ``k``; ``precision`` is the mean fraction of the top ``k`` results
    that are expected chunks.
    """
    if k < 1:
        raise ValueError(f"k must be >= 1, got {k}")
    if not golden:
        raise ValueError("golden set must not be empty")

    hits = 0
    precisions: list[float] = []
    for entry in golden:
        retrieved = list(results_by_query.get(entry.query, ()))[:k]
        expected = set(entry.expected_chunk_ids)
        relevant = sum(1 for chunk_id in retrieved if chunk_id in expected)
        if relevant:
            hits += 1
        precisions.append(relevant / k)

    return EvaluationReport(
        k=k,
        queries=len(golden),
        hit_rate=hits / len(golden),
        precision=sum(precisions) / len(precisions),
    )
