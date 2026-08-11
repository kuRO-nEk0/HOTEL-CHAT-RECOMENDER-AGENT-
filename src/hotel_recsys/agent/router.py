"""Turn router — the Thought step.

Classifies intent and infers slots with confidence. It does NOT pick the
branch; that is policy.decide_branch(). The split is what makes routing
testable without an API key.

Two implementations behind one interface. The LLM router is the real one; the
keyword router stands in when no key is available. Retrieval and ranking are
identical either way — only understanding degrades.
"""

from __future__ import annotations

import re
from datetime import date

from .. import config
from ..llm import client, prompts
from ..models import Intent, Slots

ROUTER_SCHEMA = {
    "type": "object",
    "properties": {
        "intent": {"type": "string",
                   "enum": [i.value for i in Intent]},
        "slots": {
            "type": "object",
            "properties": {
                "city": {"type": "string", "nullable": True},
                "locality": {"type": "string", "nullable": True},
                "check_in": {"type": "string", "nullable": True},
                "nights": {"type": "integer", "nullable": True},
                "adults": {"type": "integer", "nullable": True},
                "children": {"type": "integer", "nullable": True},
                "budget_max_inr": {"type": "integer", "nullable": True},
                "required_amenities": {"type": "array", "items": {
                    "type": "string", "enum": config.AMENITY_CODES}},
                "policy_requirements": {"type": "array", "items": {
                    "type": "string", "enum": config.POLICY_CODES}},
                "vibe": {"type": "string", "nullable": True},
            },
        },
        "confidence": {"type": "object"},
        "rejected_property_ids": {"type": "array", "items": {"type": "string"}},
    },
    "required": ["intent", "slots", "confidence"],
}

# Keyword tables for the offline router.
AMENITY_WORDS = {
    "wifi": ["wifi", "internet"], "parking": ["parking"],
    "pool": ["pool", "swimming"], "restaurant": ["restaurant", "dining"],
    "breakfast_included": ["breakfast"], "air_conditioning": ["ac", "aircon"],
    "gym": ["gym"], "spa": ["spa"], "workspace": ["desk", "workspace"],
}
POLICY_WORDS = {
    "pets_allowed": ["pet", "pets", "dog"],
    "wheelchair_accessible": ["wheelchair", "accessible"],
    "veg_only_kitchen": ["vegetarian"],
    "unmarried_couples_allowed": ["couple", "couples"],
}
INFO_PHRASES = ["when", "best time", "how long", "weather", "festival",
                "how do i get", "season", "what should i pack"]
# Checked BEFORE the city slot. Without this, a carried-forward city from an
# earlier turn makes "write me a python script" look like a property search.
OUT_OF_SCOPE_PHRASES = ["python", "code", "script", "javascript", "sql query",
                        "news", "stock", "medicine", "diagnose", "lawyer",
                        "homework", "essay", "translate this"]
REJECTION_PHRASES = ["too expensive", "anything else", "not that", "something else",
                     "don't like", "other options"]


def _merge_confidence(slots: Slots, raw: dict) -> None:
    slots.confidence = {k: float(v) for k, v in (raw.get("confidence") or {}).items()
                        if isinstance(v, (int, float))}


def route_llm(message: str, known: Slots, history: list[dict],
              today: date | None = None) -> tuple[Intent, Slots] | None:
    """LLM router. Returns None on any failure so the caller can fall back."""
    today = today or date.today()
    formatted = "\n".join(f"{t['role']}: {t['content']}" for t in history[-6:]) or "(none)"

    raw = client.generate_json(
        model=config.ROUTER_MODEL,
        system=prompts.router_system(today.isoformat()),
        user=prompts.ROUTER_USER.format(
            known=known.as_dict(), history=formatted, message=message),
        schema=ROUTER_SCHEMA,
    )
    if not raw:
        return None

    payload = raw.get("slots") or {}
    slots = Slots(
        city=payload.get("city"),
        locality=payload.get("locality"),
        check_in=payload.get("check_in"),
        nights=payload.get("nights"),
        adults=payload.get("adults"),
        children=payload.get("children"),
        budget_max_inr=payload.get("budget_max_inr"),
        # Enum filtering after parsing: a schema is a contract with a model,
        # not a guarantee, and nothing unvalidated reaches a query.
        required_amenities=[a for a in (payload.get("required_amenities") or [])
                            if a in config.AMENITY_CODES],
        policy_requirements=[p for p in (payload.get("policy_requirements") or [])
                             if p in config.POLICY_CODES],
        vibe=payload.get("vibe"),
        rejected_ids=list(known.rejected_ids) + list(raw.get("rejected_property_ids") or []),
    )
    _merge_confidence(slots, raw)

    try:
        intent = Intent(raw.get("intent", "chitchat"))
    except ValueError:
        intent = Intent.CHITCHAT
    return intent, slots


def route_keyword(message: str, known: Slots,
                  history: list[dict] | None = None) -> tuple[Intent, Slots]:
    """Deterministic router. Crude by design — it proves the pipeline.

    It cannot infer that "anniversary" implies two adults; the LLM router can.
    Everything it does find is marked confidence 1.0 because it only matches
    on literal words.
    """
    text = message.lower()
    slots = Slots(
        city=known.city, locality=known.locality, check_in=known.check_in,
        nights=known.nights, adults=known.adults, children=known.children,
        budget_max_inr=known.budget_max_inr,
        required_amenities=list(known.required_amenities),
        policy_requirements=list(known.policy_requirements),
        rejected_ids=list(known.rejected_ids),
        confidence=dict(known.confidence),
    )

    for city in config.CITIES:
        if city.lower() in text:
            slots.city = city
            slots.confidence["city"] = 1.0

    price = re.search(r"(?:under|below|max|budget|upto|up to)\s*(?:inr|rs\.?|₹)?\s*(\d{3,6})", text)
    if price:
        slots.budget_max_inr = int(price.group(1))
        slots.confidence["budget_max_inr"] = 1.0

    guests = re.search(r"(\d+)\s*(?:people|guests|adults|of us)", text)
    if guests:
        slots.adults = int(guests.group(1))
        slots.confidence["adults"] = 1.0

    def mentions(words: list[str]) -> bool:
        # Word boundaries, not substrings: "ac" must not match "place".
        return any(re.search(rf"\b{re.escape(w)}\b", text) for w in words)

    for code, words in AMENITY_WORDS.items():
        if mentions(words) and code not in slots.required_amenities:
            slots.required_amenities.append(code)
    for code, words in POLICY_WORDS.items():
        if mentions(words) and code not in slots.policy_requirements:
            slots.policy_requirements.append(code)

    # Vibe is the CURRENT request, not an accumulation. Concatenating past
    # messages drags stale context into unrelated searches.
    slots.vibe = message

    if any(p in text for p in OUT_OF_SCOPE_PHRASES):
        intent = Intent.OUT_OF_SCOPE
    elif any(p in text for p in REJECTION_PHRASES):
        intent = Intent.REJECTION
    elif any(p in text for p in INFO_PHRASES) and not slots.is_confident("city"):
        intent = Intent.TRIP_PLANNING
    elif slots.is_confident("city"):
        intent = Intent.PROPERTY_SEARCH
    else:
        intent = Intent.CHITCHAT
    return intent, slots


def route(message: str, known: Slots, history: list[dict] | None = None,
          prefer_llm: bool = True) -> tuple[Intent, Slots, str]:
    """Route a turn. Returns (intent, slots, backend used)."""
    history = history or []
    if prefer_llm and client.is_available():
        result = route_llm(message, known, history)
        if result:
            return result[0], result[1], "llm"
    intent, slots = route_keyword(message, known, history)
    return intent, slots, "keyword"
