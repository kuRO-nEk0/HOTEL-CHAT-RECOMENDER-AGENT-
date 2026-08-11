"""Hard constraints must be absolute.

These are the tests that matter most. A ranking that is merely suboptimal
loses a little trust; a result above the stated budget loses all of it.
"""

from hotel_recsys.retrieval import search


def test_budget_is_never_exceeded(properties):
    for result in search(city="Guwahati", budget_max_inr=2000, limit=20):
        assert result.price_per_night_inr <= 2000


def test_required_amenities_all_present():
    required = ["wifi", "parking"]
    results = search(city="Guwahati", required_amenities=required, limit=20)
    assert results
    for r in results:
        assert set(required) <= set(r.amenities)


def test_policy_requirements_all_present():
    results = search(city="Guwahati", policy_requirements=["local_id_accepted"], limit=20)
    assert results
    for r in results:
        assert "local_id_accepted" in r.policies


def test_unavailable_properties_never_returned(properties):
    unavailable = {p["id"] for p in properties if not p["is_available"]}
    returned = {r.property_id for r in search(limit=50)}
    assert not (unavailable & returned)


def test_excluded_ids_never_returned():
    first = search(city="Guwahati", limit=3)
    assert first
    excluded = [first[0].property_id]
    again = search(city="Guwahati", exclude_ids=excluded, limit=20)
    assert excluded[0] not in {r.property_id for r in again}


def test_city_filter_is_exact():
    for r in search(city="Kaziranga", limit=20):
        assert r.city == "Kaziranga"


def test_guest_capacity_respected(properties):
    by_id = {p["id"]: p for p in properties}
    for r in search(city="Guwahati", guests=4, limit=20):
        assert by_id[r.property_id]["max_occupancy"] >= 4


def test_impossible_constraints_return_empty_not_error():
    assert search(city="Guwahati", budget_max_inr=1) == []
