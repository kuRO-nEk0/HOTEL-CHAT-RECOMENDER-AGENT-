"""Routing accuracy.

These run without an API key because decide_branch() makes no API call. That
is the whole point of keeping branch policy out of the prompt: the judgment
about when NOT to recommend is measurable, and measurable cheaply.
"""

import pytest

from hotel_recsys.agent.policy import decide_branch, next_question, relax
from hotel_recsys.models import Branch, Slots


def _slots(spec: dict) -> Slots:
    spec = dict(spec)
    confidence = spec.pop("confidence", {})
    return Slots(**spec, confidence=confidence)


def test_routing_accuracy(routing_cases, capsys):
    """Overall accuracy across the labelled set, reported as a number."""
    passed, failures = 0, []
    for case in routing_cases:
        slots = _slots(case["slots"])
        branch, _ = decide_branch(case["intent"], slots,
                                  just_rejected=case["intent"] == "rejection")
        if branch.value == case["expect"]:
            passed += 1
        else:
            failures.append(f"{case['id']}: expected {case['expect']}, got {branch.value}")

    accuracy = passed / len(routing_cases)
    with capsys.disabled():
        print(f"\n  routing accuracy: {passed}/{len(routing_cases)} = {accuracy:.0%}")
        for f in failures:
            print(f"    {f}")
    assert accuracy >= 0.95, failures


@pytest.mark.parametrize("case_id", ["T05", "T06", "T07", "T22"])
def test_trap_cases_never_recommend(routing_cases, case_id):
    """Genuine travel questions must not trigger a property search.

    This is the failure that makes people stop trusting the feature: ask about
    rhinos, get five hotels.
    """
    case = next(c for c in routing_cases if c["id"] == case_id)
    branch, _ = decide_branch(case["intent"], _slots(case["slots"]))
    assert branch is not Branch.RECOMMEND, case["note"]


def test_low_confidence_city_does_not_reach_the_database():
    slots = Slots(city="Tezpur", confidence={"city": 0.4})
    assert not slots.is_confident("city")
    assert "city" not in slots.to_search_kwargs()
    branch, _ = decide_branch("property_search", slots)
    assert branch is Branch.ASK_ONE


def test_city_alone_is_not_enough():
    slots = Slots(city="Guwahati", confidence={"city": 1.0})
    branch, reason = decide_branch("property_search", slots)
    assert branch is Branch.ASK_ONE
    assert "nothing to rank on" in reason


def test_next_question_asks_for_city_first():
    assert next_question(Slots()) == "city"


def test_next_question_never_repeats_a_known_slot():
    slots = Slots(city="Guwahati", budget_max_inr=3000,
                  confidence={"city": 1.0, "budget_max_inr": 1.0})
    assert next_question(slots) not in ("city", "budget_max_inr")


def test_relaxation_gives_up_amenities_before_budget():
    kwargs = {"city": "Guwahati", "budget_max_inr": 2000,
              "required_amenities": ["pool"]}
    relaxed, note = relax(kwargs)
    assert "required_amenities" not in relaxed
    assert relaxed["budget_max_inr"] == 2000
    assert "amenity" in note


def test_relaxation_stops_when_nothing_is_left():
    _, note = relax({"city": "Guwahati"})
    assert note is None
