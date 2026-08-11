"""Shared fixtures. Everything here runs with no API key and no network."""

import json
import subprocess
import sys

import pytest

from hotel_recsys import config


@pytest.fixture(scope="session", autouse=True)
def ensure_properties():
    """Generate the seed data once if it is missing."""
    if not config.PROPERTIES_PATH.exists():
        subprocess.run([sys.executable, "-m", "hotel_recsys.data.generator"],
                       check=True)


@pytest.fixture(scope="session")
def properties():
    from hotel_recsys.data.loader import all_properties
    return all_properties()


@pytest.fixture(scope="session")
def retrieval_cases():
    with open(config.EVAL_DIR / "retrieval_queries.json", encoding="utf-8") as f:
        return json.load(f)


@pytest.fixture(scope="session")
def routing_cases():
    with open(config.EVAL_DIR / "routing_cases.json", encoding="utf-8") as f:
        return json.load(f)
