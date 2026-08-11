"""
Seed data generator for the hotel chat recommender demo.

Produces 70 properties across Assam as properties.json.

The point of this file is NOT realistic data — it is *discriminating* data.
A recommender can only be evaluated if the properties actually differ on the
axes you want it to reason about. If every property is a mid-range hotel with
wifi and parking, every ranking looks equally good and your eval number is
meaningless.

So the generator varies deliberately along five axes:
    price tier      budget / mid / premium
    archetype       quiet-heritage, central-business, riverside, family,
                    backpacker, wildlife-lodge
    location        6 towns, with real localities where they exist
    policies        local ID, couples, pets, veg-only kitchen
    signals         rating, quietness score, distance to transport

Critical invariant: the blurb must be CONSISTENT with the structured fields.
The blurb is what gets embedded, so if a property has quietness 2.1 but its
blurb says "peaceful retreat", semantic search learns nothing and your eval
is measuring noise. Every descriptive phrase below is derived from the same
archetype that sets the numbers.

Deterministic — a fixed seed means your eval set stays valid between runs.

    python seed_data.py            -> writes properties.json
"""

import json
import random

from .. import config

random.seed(config.SEED)

# ----------------------------------------------------------------------
# Archetypes. Each one bundles the structured fields AND the vocabulary
# its blurb draws from, so the two can never drift apart.
# ----------------------------------------------------------------------

ARCHETYPES = {
    "quiet_heritage": {
        "types": ["homestay", "guesthouse"],
        "price_tier": "mid",
        "quietness": (4.2, 4.9),
        "rating": (4.1, 4.8),
        "amenities": ["wifi", "parking", "breakfast_included", "garden"],
        "optional": ["restaurant", "air_conditioning"],
        "phrases": [
            "restored family home on a quiet lane",
            "unhurried, low-rise, well away from traffic",
            "old teak interiors and a shaded courtyard",
            "suits guests who want calm over convenience",
        ],
        "good_for": "older travellers, couples, anyone who sleeps lightly",
    },
    "central_business": {
        "types": ["hotel"],
        "price_tier": "mid",
        "quietness": (2.4, 3.4),
        "rating": (3.8, 4.4),
        "amenities": ["wifi", "parking", "air_conditioning", "restaurant",
                      "front_desk_24h", "workspace", "elevator"],
        "optional": ["gym", "bar", "banquet_hall", "laundry"],
        "phrases": [
            "in the middle of the commercial district",
            "walking distance to offices, banks and the main market",
            "efficient rather than charming",
            "street noise is noticeable on lower floors",
        ],
        "good_for": "business travellers and short work trips",
    },
    "riverside": {
        "types": ["hotel", "resort"],
        "price_tier": "premium",
        "quietness": (3.8, 4.6),
        "rating": (4.2, 4.9),
        "amenities": ["wifi", "parking", "restaurant", "air_conditioning",
                      "room_service", "garden", "bar"],
        "optional": ["pool", "spa", "gym", "airport_shuttle"],
        "phrases": [
            "overlooking the Brahmaputra",
            "river-facing rooms and an evening terrace",
            "sunset views are the main reason people book",
            "spacious grounds, slower pace",
        ],
        "good_for": "anniversaries, slow weekends, guests who want a view",
    },
    "family": {
        "types": ["hotel", "serviced_apartment"],
        "price_tier": "mid",
        "quietness": (3.2, 4.1),
        "rating": (3.9, 4.6),
        "amenities": ["wifi", "parking", "air_conditioning", "restaurant",
                      "elevator", "power_backup", "laundry"],
        "optional": ["kitchenette", "pool", "room_service"],
        "phrases": [
            "large rooms with space for an extra bed",
            "ground-floor rooms available on request",
            "kitchen can do plain, non-spicy meals",
            "step-free access from the car park",
        ],
        "good_for": "families with children or elderly parents",
    },
    "backpacker": {
        "types": ["hostel", "lodge"],
        "price_tier": "budget",
        "quietness": (2.0, 3.2),
        "rating": (3.5, 4.4),
        "amenities": ["wifi", "front_desk_24h"],
        "optional": ["kitchenette", "laundry", "workspace"],
        "phrases": [
            "dorms and a few private rooms",
            "common area where people actually talk to each other",
            "basic, clean, cheap",
            "gets lively in the evenings",
        ],
        "good_for": "solo travellers on a tight budget",
    },
    "wildlife_lodge": {
        "types": ["resort", "lodge"],
        "price_tier": "premium",
        "quietness": (4.4, 5.0),
        "rating": (4.0, 4.8),
        "amenities": ["wifi", "parking", "restaurant", "garden",
                      "power_backup", "air_conditioning"],
        "optional": ["pool", "spa", "airport_shuttle"],
        "phrases": [
            "at the edge of the forest, cottages spread through the trees",
            "safari pickups arrange from reception before dawn",
            "no traffic, only birds",
            "patchy mobile signal, which most guests count as a feature",
        ],
        "good_for": "safari trips and anyone who wants to be off the grid",
    },
}

# Towns, with the archetypes that plausibly occur there and real localities.
TOWNS = {
    "Guwahati": {
        "state": "Assam",
        "localities": ["Uzan Bazar", "Paltan Bazar", "Zoo Road", "Beltola",
                       "Dispur", "Chandmari"],
        "archetypes": ["quiet_heritage", "central_business", "riverside",
                       "family", "backpacker"],
        "count": 20,
    },
    "Kaziranga": {
        "state": "Assam",
        "localities": ["Kohora", "Bagori", "Agoratoli"],
        "archetypes": ["wildlife_lodge", "family", "backpacker"],
        "count": 10,
    },
    "Jorhat": {
        "state": "Assam",
        "localities": ["Gar Ali", "Tarajan", "AT Road"],
        "archetypes": ["quiet_heritage", "central_business", "family"],
        "count": 10,
    },
    "Majuli": {
        "state": "Assam",
        "localities": ["Garamur", "Kamalabari"],
        "archetypes": ["quiet_heritage", "backpacker"],
        "count": 10,
    },
    "Tezpur": {
        "state": "Assam",
        "localities": ["Mission Chariali", "Kolibari"],
        "archetypes": ["riverside", "family", "central_business"],
        "count": 10,
    },
    "Sivasagar": {
        "state": "Assam",
        "localities": ["Joysagar", "AT Road"],
        "archetypes": ["quiet_heritage", "central_business"],
        "count": 10,
    },
}

PRICE_TIERS = {
    "budget":  (600, 1600),
    "mid":     (1800, 4200),
    "premium": (4500, 12000),
}

NAME_PARTS = {
    "quiet_heritage": ["Heritage", "Old House", "Baruah Bhawan", "Kalita Villa",
                       "Puratan", "Thaan"],
    "central_business": ["Grand", "Metro", "Executive", "Central", "Plaza",
                         "Crown"],
    "riverside": ["Riverview", "Brahmaputra", "Ghat", "Waterfront", "Sunset"],
    "family": ["Comfort", "Residency", "Family Inn", "Sunshine", "Green Park"],
    "backpacker": ["Backpackers", "Nest", "Bunk", "Wanderer", "Base"],
    "wildlife_lodge": ["Jungle", "Rhino", "Forest Edge", "Wild", "Canopy"],
}
SUFFIXES = ["Inn", "Lodge", "Retreat", "Stay", "House", "Resort", "Hotel"]


def _pick_price(tier: str) -> int:
    low, high = PRICE_TIERS[tier]
    # Round to the nearest 50 — real tariffs are never 2837.
    return round(random.randint(low, high) / 50) * 50


def _make_blurb(arch_key, arch, town, locality, price, policies) -> str:
    """Assemble the embedded text from the SAME facts that set the columns.

    Two phrases, not four. A long blurb dilutes the embedding — everything
    starts looking similar to everything else once you average enough tokens.
    """
    picked = random.sample(arch["phrases"], 2)
    parts = [f"{arch['types'][0].replace('_', ' ').title()} in {locality}, {town}."]
    parts.append(picked[0].capitalize() + ".")
    parts.append(picked[1].capitalize() + ".")
    parts.append(f"Good for {arch['good_for']}.")
    if "veg_only_kitchen" in policies:
        parts.append("Pure vegetarian kitchen.")
    if "pets_allowed" in policies:
        parts.append("Pets are welcome.")
    return " ".join(parts)


def generate() -> list[dict]:
    properties = []
    pid = 1

    for town, cfg in TOWNS.items():
        guaranteed = cfg["count"] // len(cfg["archetypes"])
        town_archetypes = []
        for arch in cfg["archetypes"]:
            town_archetypes.extend([arch] * guaranteed)
        while len(town_archetypes) < cfg["count"]:
            town_archetypes.append(random.choice(cfg["archetypes"]))
        random.shuffle(town_archetypes)

        for arch_key in town_archetypes:
            arch = ARCHETYPES[arch_key]
            locality = random.choice(cfg["localities"])

            # Most properties sit in their archetype's tier, but shift about
            # one in five. Perfectly correlated price and archetype would let
            # a lazy ranker cheat by using price alone.
            tier = arch["price_tier"]
            if random.random() < 0.2:
                tier = random.choice(list(PRICE_TIERS))

            amenities = list(arch["amenities"])
            amenities += random.sample(
                arch["optional"], random.randint(0, len(arch["optional"]))
            )

            policies = []
            # Budget properties are markedly less likely to accept local ID
            # or unmarried couples — this is a real pattern and it gives the
            # policy filter something to actually do.
            if random.random() < (0.85 if tier != "budget" else 0.45):
                policies.append("local_id_accepted")
            if random.random() < (0.7 if tier == "premium" else 0.4):
                policies.append("unmarried_couples_allowed")
            if random.random() < 0.18:
                policies.append("pets_allowed")
            if random.random() < 0.15:
                policies.append("veg_only_kitchen")
            if arch_key in ("family", "quiet_heritage") and random.random() < 0.5:
                policies.append("wheelchair_accessible")

            price = _pick_price(tier)
            name = f"{random.choice(NAME_PARTS[arch_key])} {random.choice(SUFFIXES)}"

            properties.append({
                "id": f"P{pid:03d}",
                "name": name,
                "archetype": arch_key,          # kept for eval only, not a feature
                "type": random.choice(arch["types"]),
                "city": town,
                "state": cfg["state"],
                "locality": locality,
                "star_rating": {"budget": 2, "mid": 3, "premium": 4}[tier],
                "price_per_night_inr": price,
                "max_occupancy": random.choice([2, 2, 3, 4]),
                "is_available": random.random() > 0.1,
                "amenities": sorted(set(amenities)),
                "policies": sorted(policies),
                "signals": {
                    "avg_rating": round(random.uniform(*arch["rating"]), 1),
                    "review_count": random.randint(8, 640),
                    "quietness": round(random.uniform(*arch["quietness"]), 1),
                    "distance_center_km": round(random.uniform(0.3, 14.0), 1),
                },
                "blurb": _make_blurb(arch_key, arch, town, locality, price, policies),
            })
            pid += 1

    return properties


def main() -> None:
    props = generate()
    config.PROPERTIES_PATH.parent.mkdir(parents=True, exist_ok=True)
    with open(config.PROPERTIES_PATH, "w", encoding="utf-8") as f:
        json.dump(props, f, indent=2, ensure_ascii=False)

    # Sanity check the spread. If any bucket here is near-empty, the eval set
    # you write against this data will have queries nothing can satisfy.
    from collections import Counter
    print(f"{len(props)} properties written to {config.PROPERTIES_PATH}\n")
    print("by city:      ", dict(Counter(p["city"] for p in props)))
    print("by archetype: ", dict(Counter(p["archetype"] for p in props)))
    print("by star:      ", dict(Counter(p["star_rating"] for p in props)))
    prices = sorted(p["price_per_night_inr"] for p in props)
    print(f"price range:   INR {prices[0]} - {prices[-1]}, median {prices[len(prices)//2]}")
    print("\nsample blurb:\n ", props[0]["blurb"])


if __name__ == "__main__":
    main()
