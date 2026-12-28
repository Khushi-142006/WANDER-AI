"""
Loader and referential-integrity validator for Stage 8B Venue + Offering datasets.

Validates individual Venue and Offering objects via Stage 8A Pydantic models and
checks dataset-level invariants (unique IDs, valid venue references, and offerings
present for every non-standalone venue).
"""

from dataclasses import dataclass
import json
from pathlib import Path
from typing import Any, Optional

from models.schemas import Offering, Venue, VerificationStatus

DEFAULT_VENUE_DATASET_PATH = (
    Path(__file__).resolve().parent / "sample_venues_offerings.json"
)
DEFAULT_BELAGAVI_DATASET_PATH = (
    Path(__file__).resolve().parent / "belagavi_venues_offerings.json"
)


@dataclass(frozen=True)
class VenueDataset:
    """Validated container holding venues, offerings, and an indexed venue->offerings map."""

    venues: list[Venue]
    offerings: list[Offering]
    offerings_by_venue: dict[str, list[Offering]]


def validate_venue_dataset(
    venues: list[Venue],
    offerings: list[Offering],
) -> VenueDataset:
    """
    Verify dataset-level referential integrity across venues and offerings.

    Raises ValueError on duplicate IDs, dangling venue_id references, or
    non-standalone venues that have zero offerings.
    """
    venues_by_id: dict[str, Venue] = {}
    for venue in venues:
        if venue.id in venues_by_id:
            raise ValueError(f"Duplicate venue ID found: '{venue.id}'.")
        venues_by_id[venue.id] = venue

    offerings_by_id: set[str] = set()
    offerings_by_venue: dict[str, list[Offering]] = {venue.id: [] for venue in venues}

    for offering in offerings:
        if offering.id in offerings_by_id:
            raise ValueError(f"Duplicate offering ID found: '{offering.id}'.")
        offerings_by_id.add(offering.id)

        if offering.venue_id not in venues_by_id:
            raise ValueError(
                f"Offering '{offering.id}' references nonexistent venue_id '{offering.venue_id}'."
            )
        parent_venue = venues_by_id[offering.venue_id]
        if parent_venue.is_sample_data != offering.is_sample_data:
            raise ValueError(
                f"Offering '{offering.id}' (is_sample_data={offering.is_sample_data}) cannot link to "
                f"venue '{parent_venue.id}' (is_sample_data={parent_venue.is_sample_data})."
            )
        offerings_by_venue[offering.venue_id].append(offering)

    for venue in venues:
        if not venue.supports_standalone_visit and not offerings_by_venue[venue.id]:
            raise ValueError(
                f"Non-standalone venue '{venue.id}' must have at least one linked offering."
            )

    return VenueDataset(
        venues=venues,
        offerings=offerings,
        offerings_by_venue=offerings_by_venue,
    )


def load_sample_venues_and_offerings(
    dataset_path: Path = DEFAULT_VENUE_DATASET_PATH,
) -> VenueDataset:
    """Load, Pydantic-validate, and integrity-check the sample Venue + Offering dataset."""
    if not dataset_path.exists():
        raise FileNotFoundError(f"Venue dataset not found at: {dataset_path}")

    with dataset_path.open("r", encoding="utf-8") as file:
        raw_payload = json.load(file)

    venues = [Venue(**item) for item in raw_payload.get("venues", [])]
    offerings = [Offering(**item) for item in raw_payload.get("offerings", [])]
    return validate_venue_dataset(venues=venues, offerings=offerings)


def validate_real_world_venue_dataset(
    venues: list[Venue],
    offerings: list[Offering],
    dataset_info: Optional[dict[str, Any]] = None,
) -> VenueDataset:
    """
    Validate real-world Venue + Offering records without permitting sample/demo records.

    Rejects sample flags, sample_demo verification statuses, sample_demo_data sources,
    duplicate IDs, dangling venue_id references, and non-standalone venues with no offerings.
    """
    if dataset_info is not None:
        if dataset_info.get("is_sample_data") is True:
            raise ValueError("Real-world dataset metadata cannot set is_sample_data=True.")
        if str(dataset_info.get("verification_status", "")).strip().lower() == "sample_demo":
            raise ValueError("Real-world dataset metadata cannot use verification_status='sample_demo'.")
        if str(dataset_info.get("data_source", "")).strip().lower() == "sample_demo_data":
            raise ValueError("Real-world dataset metadata cannot use data_source='sample_demo_data'.")

    for venue in venues:
        if venue.is_sample_data:
            raise ValueError(
                f"Real-world dataset cannot contain sample venue '{venue.id}' (is_sample_data=True)."
            )
        if venue.verification_status == VerificationStatus.SAMPLE_DEMO:
            raise ValueError(
                f"Real-world venue '{venue.id}' cannot use verification_status='sample_demo'."
            )
        if venue.data_source.strip().lower() == "sample_demo_data":
            raise ValueError(
                f"Real-world venue '{venue.id}' cannot use data_source='sample_demo_data'."
            )

    for offering in offerings:
        if offering.is_sample_data:
            raise ValueError(
                f"Real-world dataset cannot contain sample offering '{offering.id}' (is_sample_data=True)."
            )
        if offering.verification_status == VerificationStatus.SAMPLE_DEMO:
            raise ValueError(
                f"Real-world offering '{offering.id}' cannot use verification_status='sample_demo'."
            )
        if offering.data_source.strip().lower() == "sample_demo_data":
            raise ValueError(
                f"Real-world offering '{offering.id}' cannot use data_source='sample_demo_data'."
            )

    return validate_venue_dataset(venues=venues, offerings=offerings)


def load_real_world_venues_and_offerings(
    dataset_path: Path = DEFAULT_BELAGAVI_DATASET_PATH,
) -> VenueDataset:
    """Load, Pydantic-validate, and strictly check the Belagavi real-world dataset."""
    if not dataset_path.exists():
        raise FileNotFoundError(f"Real-world venue dataset not found at: {dataset_path}")

    with dataset_path.open("r", encoding="utf-8") as file:
        raw_payload = json.load(file)

    dataset_info = raw_payload.get("dataset_info")
    if dataset_info is not None and not isinstance(dataset_info, dict):
        raise ValueError("dataset_info must be a JSON object when provided.")

    venues = [Venue(**item) for item in raw_payload.get("venues", [])]
    offerings = [Offering(**item) for item in raw_payload.get("offerings", [])]
    return validate_real_world_venue_dataset(
        venues=venues,
        offerings=offerings,
        dataset_info=dataset_info,
    )


def merge_venue_datasets(*datasets: VenueDataset) -> VenueDataset:
    """
    Merge multiple validated VenueDataset instances and re-check global uniqueness
    and referential integrity across the combined records.
    """
    combined_venues: list[Venue] = []
    combined_offerings: list[Offering] = []
    for dataset in datasets:
        combined_venues.extend(dataset.venues)
        combined_offerings.extend(dataset.offerings)
    return validate_venue_dataset(venues=combined_venues, offerings=combined_offerings)


def load_merged_venue_dataset(
    real_world_path: Path = DEFAULT_BELAGAVI_DATASET_PATH,
    sample_path: Path = DEFAULT_VENUE_DATASET_PATH,
    include_legacy_sample: bool = True,
) -> VenueDataset:
    """
    Additive loader combining sample data and real-world Belagavi records with strict
    cross-dataset uniqueness validation. Not wired as the default recommendation source yet.
    """
    datasets: list[VenueDataset] = [
        load_sample_venues_and_offerings(dataset_path=sample_path),
    ]
    if include_legacy_sample:
        from data.legacy_adapter import adapt_legacy_activities

        datasets.append(adapt_legacy_activities())
    datasets.append(load_real_world_venues_and_offerings(dataset_path=real_world_path))
    return merge_venue_datasets(*datasets)
