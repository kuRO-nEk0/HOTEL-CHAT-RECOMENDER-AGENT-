"""Reply composition — turning ranked rows into what the guest reads.

Every function has a deterministic template fallback. A missing key or an
exhausted quota changes the wording, never whether the user gets an answer.
"""

from __future__ import annotations

from .. import config
from ..llm import client, prompts
from ..models import SearchResult, Slots


def _rupees(amount: int) -> str:
    return f"{amount:,}"


def _facts(results: list[SearchResult]) -> str:
    """Only these facts go to the model. It cannot reference what it is not given."""
    lines = []
    for r in results[:3]:
        lines.append(
            f"- {r.name} | {r.locality}, {r.city} | INR {_rupees(r.price_per_night_inr)}/night "
            f"| rating {r.rating} from {r.review_count} reviews "
            f"| quietness {r.quietness}/5 | amenities: {', '.join(r.amenities)} "
            f"| {r.blurb}"
        )
    return "\n".join(lines)


def _template_recommendation(results: list[SearchResult], relaxed: list[str]) -> str:
    if not results:
        return ("I couldn't find anything matching that. Widening the budget "
                "or dropping one requirement would probably help.")

    parts = []
    if relaxed:
        parts.append("Nothing matched exactly, so I " + " and ".join(relaxed) + ".")
    shown = min(3, len(results))
    parts.append("Here's one that fits:\n" if shown == 1
                 else f"Here are {shown} that fit:\n")

    for r in results[:3]:
        reasons = []
        if r.quietness >= 4.0:
            reasons.append("very quiet")
        if r.rating >= 4.3:
            reasons.append(f"rated {r.rating} across {r.review_count} reviews")
        if not reasons:
            reasons.append(r.blurb.split(".")[1].strip().lower()
                           if "." in r.blurb else "a solid option")
        parts.append(f"  {r.name} — {r.locality}, INR {_rupees(r.price_per_night_inr)}/night"
                     f"\n    {'; '.join(reasons)}")
    return "\n".join(parts)


def compose_recommendation(results: list[SearchResult], relaxed: list[str],
                           user_message: str) -> str:
    if not results:
        return _template_recommendation(results, relaxed)

    user = (f"The guest said: {user_message}\n\n"
            f"Properties, already ranked — present them in this order:\n{_facts(results)}\n\n"
            + (f"Constraints relaxed to find these: {', '.join(relaxed)}\n"
               if relaxed else ""))

    text = client.generate_text(config.REPLY_MODEL, prompts.COMPOSE_SYSTEM, user)
    return text.strip() if text else _template_recommendation(results, relaxed)


def compose_clarifying_question(missing_slot: str, slots: Slots) -> str:
    """One question, never two. Asking for four things is what the current
    support widget does, and it is the thing this design improves on."""
    templates = {
        "city": "Happy to help — which part of Assam are you headed to?",
        "budget_max_inr": "Roughly what are you looking to spend per night?",
        "adults": "How many of you are travelling?",
        "check_in": "When are you planning to go?",
        "vibe": "Anything particular you want from the place — quiet, central, a view?",
    }
    base = templates.get(missing_slot, templates["vibe"])
    if slots.city and missing_slot != "city":
        return f"Got it, {slots.city}. {base}"
    return base


def compose_conversational(user_message: str, slots: Slots) -> str:
    text = client.generate_text(
        config.REPLY_MODEL, prompts.CONVERSATION_SYSTEM, user_message, max_tokens=300)
    if text:
        return text.strip()
    return ("Tell me where in Assam you're headed and roughly what you'd like "
            "to spend, and I'll suggest a few places to stay.")


def compose_decline() -> str:
    return "I only help with travel and stays in Assam — happy to help with that."
