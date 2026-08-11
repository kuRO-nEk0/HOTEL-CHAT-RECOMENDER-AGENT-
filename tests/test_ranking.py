"""Ranking behaviour: ordering, score bounds, and the price-fit curve."""

import pytest

from hotel_recsys import config
from hotel_recsys.retrieval import search
from hotel_recsys.retrieval.ranking import popularity, price_fit


def test_results_sorted_by_final_score_descending():
    results = search(city="Guwahati", vibe="quiet", limit=10)
    scores = [r.scores.final for r in results]
    assert scores == sorted(scores, reverse=True)


def test_weights_sum_to_one():
    total = (config.W_SEMANTIC + config.W_RATING
             + config.W_PRICE_FIT + config.W_POPULARITY)
    assert total == pytest.approx(1.0)


def test_scores_within_bounds():
    for r in search(city="Guwahati", vibe="river view", limit=10):
        for value in r.scores.as_dict().values():
            assert -1.0 <= value <= 1.0


def test_price_fit_rewards_being_under_budget():
    # Sitting at the ceiling should never beat sitting comfortably below it,
    # otherwise every result clusters at the maximum and reads as upselling.
    assert price_fit(1000, 4000) > price_fit(3800, 4000)


def test_price_fit_without_budget_is_neutral():
    assert price_fit(5000, None) == 0.7


def test_popularity_saturates():
    assert popularity(10_000) == 1.0
    assert popularity(8) < popularity(80) < popularity(800)


def test_limit_is_respected():
    assert len(search(city="Guwahati", limit=3)) <= 3
