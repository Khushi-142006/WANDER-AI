"""
Loader utilities for the WANDER-AI sample activity dataset.

Every record loaded from JSON is validated against the Pydantic Activity schema
so malformed or missing fields fail fast with clear errors.
"""

import json
from pathlib import Path

from models.schemas import Activity

DEFAULT_DATASET_PATH = Path(__file__).resolve().parent / "sample_activities.json"


def load_sample_activities(dataset_path: Path = DEFAULT_DATASET_PATH) -> list[Activity]:
    """Load and Pydantic-validate activities from the sample JSON dataset."""
    if not dataset_path.exists():
        raise FileNotFoundError(f"Activity dataset not found at: {dataset_path}")

    with dataset_path.open("r", encoding="utf-8") as file:
        raw_payload = json.load(file)

    raw_activities = raw_payload.get("activities", [])
    return [Activity(**item) for item in raw_activities]
