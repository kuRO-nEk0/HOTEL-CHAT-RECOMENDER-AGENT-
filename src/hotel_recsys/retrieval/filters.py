"""Hard constraints — Layer 1 of the property model.

Anything the user stated outright is honoured exactly. A budget ceiling is a
dealbreaker, not a preference: someone who says "under 3000" means it, and a
ranker that treats it as a soft signal will surface a 3400 property and lose
their trust.
"""

from __future__ import annotations


def passes(prop: dict,
           city: str | None = None,
           locality: str | None = None,
           budget_max_inr: int | None = None,
           guests: int | None = None,
           required_amenities: list[str] | None = None,
           policy_requirements: list[str] | None = None,
           exclude_ids: list[str] | None = None) -> bool:
    """True if the property satisfies every hard constraint."""
    if not prop.get("is_available", False):
        return False
    if exclude_ids and prop["id"] in exclude_ids:
        return False
    if city and prop["city"].lower() != str(city).lower():
        return False
    if locality and prop.get("locality", "").lower() != str(locality).lower():
        return False
    if budget_max_inr and prop["price_per_night_inr"] > budget_max_inr:
        return False
    if guests and prop["max_occupancy"] < guests:
        return False
    if required_amenities and not set(required_amenities) <= set(prop["amenities"]):
        return False
    if policy_requirements and not set(policy_requirements) <= set(prop["policies"]):
        return False
    return True


def candidate_indices(properties: list[dict], **constraints) -> list[int]:
    """Positions of properties passing the filter, preserving order."""
    return [i for i, p in enumerate(properties) if passes(p, **constraints)]
