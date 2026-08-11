"""Weighted rerank — Layer 3 of the property model.

Weights live in config.py, not here, so there is exactly one place to point at
when someone asks why a property ranked first. Four named numbers beats a model
checkpoint nobody can interrogate.
"""

from __future__ import annotations

import math

from .. import config
from ..models import ScoreBreakdown, SearchResult


def price_fit(price: int, budget: int | None) -> float:
    """Reward sitting comfortably inside budget rather than at the ceiling.

    Without this, every result clusters at the maximum the user will tolerate,
    which reads as upselling.
    """
    if not budget:
        return 0.7
    return max(0.0, 1.0 - (price / budget))


def popularity(review_count: int) -> float:
    """Log-scaled so 8 vs 80 reviews matters more than 400 vs 600."""
    return min(1.0, math.log1p(review_count) / math.log(config.POPULARITY_SATURATION))


def score(prop: dict, semantic: float, budget_max_inr: int | None) -> ScoreBreakdown:
    signals = prop["signals"]
    rating_component = signals["avg_rating"] / 5.0
    fit = price_fit(prop["price_per_night_inr"], budget_max_inr)
    pop = popularity(signals["review_count"])

    final = (config.W_SEMANTIC * semantic
             + config.W_RATING * rating_component
             + config.W_PRICE_FIT * fit
             + config.W_POPULARITY * pop)

    return ScoreBreakdown(
        semantic=round(semantic, 4),
        rating=round(rating_component, 4),
        price_fit=round(fit, 4),
        popularity=round(pop, 4),
        final=round(final, 4),
    )


def to_result(prop: dict, breakdown: ScoreBreakdown) -> SearchResult:
    signals = prop["signals"]
    return SearchResult(
        property_id=prop["id"],
        name=prop["name"],
        city=prop["city"],
        locality=prop.get("locality", ""),
        price_per_night_inr=prop["price_per_night_inr"],
        amenities=prop["amenities"],
        policies=prop["policies"],
        rating=signals["avg_rating"],
        review_count=signals["review_count"],
        quietness=signals["quietness"],
        blurb=prop["blurb"],
        scores=breakdown,
    )
