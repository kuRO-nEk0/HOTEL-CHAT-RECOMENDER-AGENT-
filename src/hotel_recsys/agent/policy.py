"""Branch policy. Pure Python, no API call.

The most important design decision in the project: the model understands, the
code decides. Because nothing here calls an LLM, routing accuracy is testable
offline with no key and no quota spend, the rule is deterministic, and tuning
the readiness threshold costs nothing.

If this logic lived inside the prompt, you would be evaluating the model's mood
rather than your own policy.
"""

from __future__ import annotations

from ..models import Branch, Intent, Slots

# Ordered by how much each slot narrows the candidate set. Never ask for two
# things at once, and never ask for something already inferred at any
# confidence — confirm those inside the reply instead.
QUESTION_PRIORITY = ["city", "budget_max_inr", "adults", "check_in"]

# Relaxation ladder, applied one rung at a time when a search returns nothing.
RELAXATION_ORDER = [
    ("required_amenities", "dropped an amenity requirement"),
    ("policy_requirements", "dropped a policy requirement"),
    ("locality", "widened from the locality to the whole city"),
    ("budget_max_inr", "raised the budget by 25%"),
]


def decide_branch(intent: Intent | str, slots: Slots,
                  just_rejected: bool = False) -> tuple[Branch, str]:
    """Return (branch, reason).

    The reason string is not decoration. Log it on every turn: when the agent
    stays quiet on a turn it should have acted on, this explains why in one
    line without replaying the model call.
    """
    intent = Intent(intent) if not isinstance(intent, Intent) else intent

    if intent is Intent.OUT_OF_SCOPE:
        return Branch.OUT_OF_SCOPE, "outside the travel domain"

    if intent is Intent.CHITCHAT:
        return Branch.ANSWER_DIRECTLY, "no task in the message"

    if intent is Intent.PROPERTY_QUESTION:
        return Branch.ANSWER_DIRECTLY, "asking about something already shown"

    if intent is Intent.TRIP_PLANNING and not slots.is_confident("city"):
        # Still exploring. Recommending now would read as advertising.
        return Branch.ANSWER_DIRECTLY, "planning stage, no destination settled"

    if intent is Intent.REJECTION:
        # Search again with exclusions rather than interrogating the user.
        return Branch.RECOMMEND, "re-running with exclusions after rejection"

    if not slots.is_confident("city"):
        return Branch.ASK_ONE, "no confident city yet"

    if not slots.has_discriminator():
        return Branch.ASK_ONE, "city only, nothing to rank on"

    if just_rejected:
        return Branch.RECOMMEND, "showing alternatives"

    return Branch.RECOMMEND, "city plus at least one constraint"


def next_question(slots: Slots) -> str:
    """The single most valuable missing slot."""
    for name in QUESTION_PRIORITY:
        if not slots.is_confident(name):
            return name
    return "vibe"


def relax(kwargs: dict) -> tuple[dict, str | None]:
    """Give up one constraint. Returns (new kwargs, human-readable note).

    An empty result set is an Observation, not a dead end. Note is None when
    there is nothing left to relax — at which point saying so honestly beats
    inventing a match.
    """
    updated = dict(kwargs)
    for key, note in RELAXATION_ORDER:
        if updated.get(key):
            if key == "budget_max_inr":
                updated[key] = int(updated[key] * 1.25)
            else:
                updated.pop(key)
            return updated, note
    return updated, None
