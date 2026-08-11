"""Domain types shared across retrieval and the agent.

These exist so a Property is the same shape everywhere. Passing raw dicts
between modules works until two modules disagree about whether the key is
`price` or `price_per_night_inr`, and then it fails at runtime in front of
an audience.
"""

from __future__ import annotations

from dataclasses import dataclass, field, asdict
from enum import Enum

from . import config


class Branch(str, Enum):
    """What the agent does with a turn."""
    OUT_OF_SCOPE = "out_of_scope"
    ANSWER_DIRECTLY = "answer_directly"
    ASK_ONE = "ask_one"
    RECOMMEND = "recommend"


class Intent(str, Enum):
    TRIP_PLANNING = "trip_planning"
    PROPERTY_SEARCH = "property_search"
    PROPERTY_QUESTION = "property_question"
    REJECTION = "rejection"
    CHITCHAT = "chitchat"
    OUT_OF_SCOPE = "out_of_scope"


@dataclass(frozen=True)
class ScoreBreakdown:
    """Why a property ranked where it did.

    Returned with every result deliberately: it is what lets the reply explain
    a choice, and what makes a bad ranking debuggable without a rerun.
    """
    semantic: float
    rating: float
    price_fit: float
    popularity: float
    final: float

    def as_dict(self) -> dict:
        return asdict(self)


@dataclass(frozen=True)
class SearchResult:
    property_id: str
    name: str
    city: str
    locality: str
    price_per_night_inr: int
    amenities: list[str]
    policies: list[str]
    rating: float
    review_count: int
    quietness: float
    blurb: str
    scores: ScoreBreakdown

    def as_dict(self) -> dict:
        d = asdict(self)
        d["scores"] = self.scores.as_dict()
        return d


@dataclass
class Slots:
    """Search parameters accumulated across a conversation.

    Slots are inferred, not interrogated. "Anniversary trip" implies two
    adults; the user should never be asked for something they already implied.
    """
    city: str | None = None
    locality: str | None = None
    check_in: str | None = None
    nights: int | None = None
    adults: int | None = None
    children: int | None = None
    budget_max_inr: int | None = None
    required_amenities: list[str] = field(default_factory=list)
    policy_requirements: list[str] = field(default_factory=list)
    vibe: str | None = None
    rejected_ids: list[str] = field(default_factory=list)

    # slot name -> 0.0-1.0
    confidence: dict[str, float] = field(default_factory=dict)

    def is_confident(self, name: str) -> bool:
        """Is this slot solid enough to put in a WHERE clause?"""
        return (getattr(self, name, None) is not None
                and self.confidence.get(name, 0.0) >= config.CONFIDENCE_FLOOR)

    def has_discriminator(self) -> bool:
        """Anything beyond a city to actually rank on.

        City alone returns a generic list no better than browsing, which burns
        the user's first impression of the feature.
        """
        return any([
            self.is_confident("budget_max_inr"),
            self.is_confident("adults"),
            self.is_confident("check_in"),
            bool(self.vibe),
            bool(self.required_amenities),
            bool(self.policy_requirements),
        ])

    def to_search_kwargs(self) -> dict:
        """Only high-confidence slots reach the database.

        Lower-confidence slots still shape the reply — the agent can say
        "I've assumed just the two of you" and be corrected.
        """
        kwargs: dict = {}
        for name in ("city", "locality", "budget_max_inr"):
            if self.is_confident(name):
                kwargs[name] = getattr(self, name)
        if self.is_confident("adults"):
            kwargs["guests"] = (self.adults or 0) + (self.children or 0)
        if self.required_amenities:
            kwargs["required_amenities"] = list(self.required_amenities)
        if self.policy_requirements:
            kwargs["policy_requirements"] = list(self.policy_requirements)
        if self.rejected_ids:
            kwargs["exclude_ids"] = list(self.rejected_ids)
        if self.vibe:
            kwargs["vibe"] = self.vibe      # soft ranking signal, never a filter
        return kwargs

    def as_dict(self) -> dict:
        return asdict(self)
