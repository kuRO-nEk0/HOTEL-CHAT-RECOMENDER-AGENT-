"""Recall@5 over the labelled query set.

Measured against archetype labels rather than specific property IDs, because
the seed data is generated. It answers "did the right KIND of property
surface", which is the strongest claim synthetic data supports.
"""

from hotel_recsys.data.loader import get_property
from hotel_recsys.retrieval import search

K = 5
TARGET_RECALL = 0.80


def test_recall_at_k(retrieval_cases, capsys):
    hits, misses = 0, []
    for case in retrieval_cases:
        results = search(limit=K, vibe=case["query"], **case["args"])
        found = [get_property(r.property_id).get("archetype") for r in results]
        if case["expect_archetype"] in found:
            hits += 1
        else:
            misses.append(f"{case['id']}: expected {case['expect_archetype']}, got {found}")

    recall = hits / len(retrieval_cases)
    with capsys.disabled():
        print(f"\n  Recall@{K}: {hits}/{len(retrieval_cases)} = {recall:.0%}")
        for m in misses:
            print(f"    {m}")
    assert recall >= TARGET_RECALL, misses


def test_every_case_returns_something(retrieval_cases):
    for case in retrieval_cases:
        assert search(limit=K, vibe=case["query"], **case["args"]), f"{case['id']} returned nothing"


def test_results_carry_a_score_breakdown():
    results = search(city="Guwahati", vibe="quiet", limit=3)
    assert results
    for r in results:
        breakdown = r.scores.as_dict()
        assert set(breakdown) == {"semantic", "rating", "price_fit",
                                  "popularity", "final"}


def test_city_has_enough_properties(retrieval_cases):
    from hotel_recsys.data.loader import all_properties
    props = all_properties()
    for case in retrieval_cases:
        city = case["args"].get("city")
        if city:
            count = sum(1 for p in props if p.get("city") == city)
            assert count >= 2 * K, f"City {city} has {count} properties, need {2 * K}"


def test_total_property_count():
    from hotel_recsys.data.loader import all_properties
    from hotel_recsys import config
    assert len(all_properties()) == config.PROPERTY_COUNT
