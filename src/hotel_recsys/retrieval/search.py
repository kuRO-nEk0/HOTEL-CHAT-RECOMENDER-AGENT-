"""Public retrieval API: hard filter -> semantic rank -> weighted rerank.

No API key required. This module is fully testable offline, which is why it is
built before any LLM work — a failure here is a failure in retrieval, not an
ambiguous failure somewhere in a chain of model calls.
"""

from __future__ import annotations

import numpy as np

from .. import config
from ..data.loader import all_properties, get_property
from ..models import SearchResult
from . import embeddings, filters, ranking


def search(city: str | None = None,
           locality: str | None = None,
           budget_max_inr: int | None = None,
           vibe: str | None = None,
           guests: int | None = None,
           required_amenities: list[str] | None = None,
           policy_requirements: list[str] | None = None,
           exclude_ids: list[str] | None = None,
           limit: int = config.DEFAULT_RESULT_LIMIT) -> list[SearchResult]:
    """Find stays matching hard constraints, ranked by overall fit."""
    properties = all_properties()

    keep = filters.candidate_indices(
        properties, city=city, locality=locality,
        budget_max_inr=budget_max_inr, guests=guests,
        required_amenities=required_amenities,
        policy_requirements=policy_requirements,
        exclude_ids=exclude_ids,
    )
    if not keep:
        return []

    if vibe:
        matrix, encode, _ = embeddings.index()
        similarities = matrix[keep] @ encode(vibe)
    else:
        # Neutral score when the user expressed no preference, so ranking falls
        # through to rating, price fit and popularity rather than to noise.
        similarities = np.full(len(keep), 0.5, dtype=np.float32)

    results = [
        ranking.to_result(
            properties[idx],
            ranking.score(properties[idx], float(similarities[pos]), budget_max_inr),
        )
        for pos, idx in enumerate(keep)
    ]
    results.sort(key=lambda r: r.scores.final, reverse=True)
    return results[:limit]


def count(city: str | None = None, budget_max_inr: int | None = None) -> int:
    """Count matches without fetching them. Cheap enough to call speculatively."""
    return len(filters.candidate_indices(
        all_properties(), city=city, budget_max_inr=budget_max_inr))


def details(property_id: str) -> dict:
    return get_property(property_id)
