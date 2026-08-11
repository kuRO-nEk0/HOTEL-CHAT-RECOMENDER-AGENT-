"""Property loading. Single point of access to properties.json.

Every other module reads properties through here, so swapping the synthetic
seed data for a real export is a change to this file alone — no downstream
code moves.
"""

from __future__ import annotations

import json
from functools import lru_cache

from .. import config


@lru_cache(maxsize=1)
def all_properties() -> list[dict]:
    if not config.PROPERTIES_PATH.exists():
        raise FileNotFoundError(
            f"{config.PROPERTIES_PATH} not found. "
            f"Run: python -m hotel_recsys.data.generator"
        )
    with open(config.PROPERTIES_PATH, encoding="utf-8") as f:
        return json.load(f)


def get_property(property_id: str) -> dict:
    """Full record for one property, or {} if unknown."""
    return next((p for p in all_properties() if p["id"] == property_id), {})


def blurbs() -> list[str]:
    return [p["blurb"] for p in all_properties()]
