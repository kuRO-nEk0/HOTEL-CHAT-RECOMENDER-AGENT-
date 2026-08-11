"""Central configuration. Every tunable number in the system lives here.

Kept in one file on purpose: when a reviewer asks why a property ranked first,
the answer is a handful of named constants they can read, not values scattered
across four modules.
"""

from __future__ import annotations

import os
from pathlib import Path

# --- paths ---------------------------------------------------------------
PACKAGE_ROOT = Path(__file__).resolve().parent
PROJECT_ROOT = PACKAGE_ROOT.parents[1]
DATA_DIR = PROJECT_ROOT / "data"
EVAL_DIR = DATA_DIR / "eval"

PROPERTIES_PATH = DATA_DIR / "properties.json"
EMBEDDING_CACHE_PATH = DATA_DIR / "embeddings.npy"

# --- seed data -----------------------------------------------------------
SEED = 47
PROPERTY_COUNT = 70

# --- embeddings ----------------------------------------------------------
EMBEDDING_MODEL = "BAAI/bge-small-en-v1.5"
EMBEDDING_DIM = 384

# --- ranking weights -----------------------------------------------------
# Must sum to 1.0. Asserted at import so a bad edit fails loudly rather than
# silently skewing every ranking in the system.
W_SEMANTIC = 0.50
W_RATING = 0.20
W_PRICE_FIT = 0.20
W_POPULARITY = 0.10
assert abs(W_SEMANTIC + W_RATING + W_PRICE_FIT + W_POPULARITY - 1.0) < 1e-9

# Review count at which popularity saturates. The gap between 8 and 80 reviews
# matters far more than 400 vs 600, hence the log scale.
POPULARITY_SATURATION = 500

# --- agent policy --------------------------------------------------------
# Below this, a slot is a guess: it may shape the reply but must not reach a
# WHERE clause. A confidently wrong filter returns wrong properties and the
# user never learns why.
CONFIDENCE_FLOOR = 0.7
MAX_AGENT_STEPS = 4
DEFAULT_RESULT_LIMIT = 5

# --- models --------------------------------------------------------------
# Model IDs and free-tier quotas have both changed more than once. Verify in
# AI Studio before relying on these.
ROUTER_MODEL = "gemini-2.5-flash-lite"   # fires every turn; classification only
REPLY_MODEL = "gemini-2.5-flash"         # fires less often; the only text a user reads

ROUTER_TEMPERATURE = 0.0
REPLY_TEMPERATURE = 0.4
RETRY_BACKOFF_SECONDS = (1, 2, 4)

# --- domain vocabulary ---------------------------------------------------
CITIES = ["Guwahati", "Kaziranga", "Jorhat", "Majuli", "Tezpur", "Sivasagar"]

AMENITY_CODES = [
    "wifi", "parking", "pool", "gym", "spa", "restaurant", "room_service",
    "air_conditioning", "power_backup", "elevator", "breakfast_included",
    "airport_shuttle", "laundry", "front_desk_24h", "kitchenette",
    "workspace", "bar", "banquet_hall", "garden",
]

POLICY_CODES = [
    "local_id_accepted", "unmarried_couples_allowed", "pets_allowed",
    "alcohol_permitted", "veg_only_kitchen", "wheelchair_accessible",
]

PROPERTY_TYPES = [
    "hotel", "resort", "homestay", "guesthouse",
    "hostel", "serviced_apartment", "villa", "lodge",
]


def api_key() -> str | None:
    return os.environ.get("GEMINI_API_KEY")
