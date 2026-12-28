"""
Loader and validator for the WANDER-AI official tourist crowd annual dataset (WR0001-WR0037).

Enforces strict data-granularity provenance:
- Annual state, ASI monument, and Belagavi district records must keep
  hourly_training_eligible=False and observation_type='annual'.
- Never fabricates hourly counts or domestic/foreign splits when absent.
"""

import csv
from pathlib import Path
import re
from typing import Optional

from pydantic import BaseModel, Field

DEFAULT_CROWD_DATASET_PATH = (
    Path(__file__).resolve().parent / "tourist_crowd_annual_dataset.csv"
)

# Verified canonical mapping between Belagavi curated venues and WR0027-WR0037 records.
# Note: Kittur Fort & Palace (VEN-BGM-KITTUR-FORT) is NOT mapped to Kittur Zoo (WR0030).
VENUE_TO_CROWD_RECORD_ID: dict[str, str] = {
    "VEN-BGM-KAMALA-BASADI": "WR0027",
    "VEN-BGM-KAPILESHWARA-TEMPLE": "WR0029",
    "VEN-BGM-RAJHANSGAD-FORT": "WR0035",
}


class CrowdAnnualRecord(BaseModel):
    """Validated record from tourist_crowd_annual_dataset.csv."""

    record_id: str
    data_source: str
    geography_level: str
    state: str
    district: Optional[str] = None
    taluk: Optional[str] = None
    attraction_name: str
    year: int = Field(..., ge=2000, le=2100)
    reporting_period: str
    observation_type: str
    domestic_visitors: Optional[int] = Field(default=None, ge=0)
    foreign_visitors: Optional[int] = Field(default=None, ge=0)
    total_visitors: int = Field(..., ge=0)
    visitor_count_unit: str
    training_group: str
    hourly_training_eligible: bool
    source_url: str
    data_notes: str


def _parse_optional_int(raw: Optional[str]) -> Optional[int]:
    text = (raw or "").strip().replace(",", "")
    if not text:
        return None
    return int(text)


def _parse_bool(raw: Optional[str]) -> bool:
    return (raw or "").strip().lower() in {"true", "1", "yes"}


def _normalize_name(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", name.lower()).strip()


def load_tourist_crowd_annual_dataset(
    dataset_path: Path = DEFAULT_CROWD_DATASET_PATH,
) -> list[CrowdAnnualRecord]:
    """Load and validate the official Karnataka/ASI/Belagavi annual crowd dataset."""
    if not dataset_path.exists():
        raise FileNotFoundError(f"Tourist crowd dataset not found at: {dataset_path}")

    records: list[CrowdAnnualRecord] = []
    seen_ids: set[str] = set()

    with dataset_path.open("r", encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        for row in reader:
            rec = CrowdAnnualRecord(
                record_id=row["record_id"].strip(),
                data_source=row["data_source"].strip(),
                geography_level=row["geography_level"].strip(),
                state=row["state"].strip(),
                district=(row.get("district") or "").strip() or None,
                taluk=(row.get("taluk") or "").strip() or None,
                attraction_name=row["attraction_name"].strip(),
                year=int(row["year"].strip()),
                reporting_period=row["reporting_period"].strip(),
                observation_type=row["observation_type"].strip().lower(),
                domestic_visitors=_parse_optional_int(row.get("domestic_visitors")),
                foreign_visitors=_parse_optional_int(row.get("foreign_visitors")),
                total_visitors=int(row["total_visitors"].strip().replace(",", "")),
                visitor_count_unit=row["visitor_count_unit"].strip(),
                training_group=row["training_group"].strip(),
                hourly_training_eligible=_parse_bool(row.get("hourly_training_eligible")),
                source_url=row["source_url"].strip(),
                data_notes=row["data_notes"].strip(),
            )
            if rec.record_id in seen_ids:
                raise ValueError(f"Duplicate crowd record_id '{rec.record_id}'.")
            if rec.observation_type == "annual" and rec.hourly_training_eligible:
                raise ValueError(
                    f"Annual record '{rec.record_id}' cannot set hourly_training_eligible=True."
                )
            seen_ids.add(rec.record_id)
            records.append(rec)

    return records


def index_records_by_id(
    records: list[CrowdAnnualRecord],
) -> dict[str, CrowdAnnualRecord]:
    return {rec.record_id: rec for rec in records}


def match_venue_to_crowd_record(
    venue_id: str,
    venue_name: str,
    records: list[CrowdAnnualRecord],
) -> Optional[CrowdAnnualRecord]:
    """Match a WANDER-AI venue to its verified official annual record if one exists."""
    by_id = index_records_by_id(records)
    mapped_id = VENUE_TO_CROWD_RECORD_ID.get(venue_id)
    if mapped_id and mapped_id in by_id:
        return by_id[mapped_id]

    target_norm = _normalize_name(venue_name)
    attraction_rows = [
        r for r in records if r.geography_level in {"attraction", "monument"}
    ]
    # Pick latest year if multiple years exist for exact normalized name match
    matches = [
        r for r in attraction_rows if _normalize_name(r.attraction_name) == target_norm
    ]
    if not matches:
        return None
    matches.sort(key=lambda r: r.year, reverse=True)
    return matches[0]
