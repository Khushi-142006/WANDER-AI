"""
Loader and validator for belagavi_peak_crowd_2010_2030.csv.

Strictly preserves every column and provenance field from the CSV without
fabricating or assuming external values.
"""

import csv
from pathlib import Path
import re
from typing import Literal, Optional

from pydantic import BaseModel, Field

_REPO_ROOT = Path(__file__).resolve().parents[2]
_ROOT_CSV_PATH = _REPO_ROOT / "belagavi_peak_crowd_2010_2030.csv"
_DATA_CSV_PATH = Path(__file__).resolve().parent / "belagavi_peak_crowd_2010_2030.csv"
DEFAULT_BELAGAVI_PEAK_CROWD_PATH = (
    _ROOT_CSV_PATH if _ROOT_CSV_PATH.exists() else _DATA_CSV_PATH
)

# Verified canonical mapping between curated Belagavi venue IDs and dataset Site names.
VENUE_ID_TO_BELAGAVI_SITE: dict[str, str] = {
    "VEN-BGM-RAJHANSGAD-FORT": "Rajahamsagad (Yellur) Fort",
    "VEN-BGM-GOKAK-FALLS": "Gokak Falls",
    "VEN-BGM-BELAGAVI-FORT": "Belagavi Fort & Fort Lake",
    "VEN-BGM-KAPILESHWARA-TEMPLE": "Kapileshwar Temple",
    "VEN-BGM-GODACHINMALKI-FALLS": "Godachinmalki Falls",
    "VEN-BGM-KITTUR-FORT": "Kittur Fort",
    "VEN-BGM-YELLAMMA-TEMPLE": "Saundatti (Yellamma Temple)",
    "VEN-BGM-VAJRAPOHA-FALLS": "Vajrapoha Falls",
}

BELAGAVI_SITE_TO_VENUE_ID: dict[str, str] = {
    site: venue_id for venue_id, site in VENUE_ID_TO_BELAGAVI_SITE.items()
}

_MONTH_ABBR_TO_NUM: dict[str, int] = {
    "jan": 1,
    "feb": 2,
    "mar": 3,
    "apr": 4,
    "may": 5,
    "jun": 6,
    "jul": 7,
    "aug": 8,
    "sep": 9,
    "oct": 10,
    "nov": 11,
    "dec": 12,
}


class BelagaviPeakCrowdRecord(BaseModel):
    """Single validated row from belagavi_peak_crowd_2010_2030.csv."""

    year: int = Field(..., ge=2000, le=2100)
    site: str = Field(..., min_length=1)
    category: str = Field(..., min_length=1)
    peak_season: str = Field(..., min_length=1)
    peak_window: str = Field(..., min_length=1)
    modeled_peak_crowd: int = Field(..., ge=0)
    data_status: Literal["synthetic_baseline", "estimated_current", "projected"]
    confidence_tier: str = Field(..., min_length=1)
    notes: str = Field(..., min_length=1)


def _normalize_text(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", text.lower()).strip()


def parse_peak_window_months(peak_window: str) -> list[int]:
    """Parse Peak_Window strings like 'Oct-Jan', 'Jul-Sep', 'Oct' into 1-12 month ints."""
    cleaned = peak_window.strip().lower()
    if "-" in cleaned:
        parts = [p.strip() for p in cleaned.split("-", 1)]
        start_m = _MONTH_ABBR_TO_NUM.get(parts[0][:3])
        end_m = _MONTH_ABBR_TO_NUM.get(parts[1][:3])
        if start_m is None or end_m is None:
            return []
        if start_m <= end_m:
            return list(range(start_m, end_m + 1))
        return list(range(start_m, 13)) + list(range(1, end_m + 1))
    single_m = _MONTH_ABBR_TO_NUM.get(cleaned[:3])
    return [single_m] if single_m is not None else []


def load_belagavi_peak_crowd_dataset(
    dataset_path: Path = DEFAULT_BELAGAVI_PEAK_CROWD_PATH,
) -> list[BelagaviPeakCrowdRecord]:
    """Load and validate belagavi_peak_crowd_2010_2030.csv."""
    if not dataset_path.exists():
        raise FileNotFoundError(
            f"Belagavi peak crowd dataset not found at: {dataset_path}"
        )

    records: list[BelagaviPeakCrowdRecord] = []
    seen_keys: set[tuple[int, str]] = set()

    with dataset_path.open("r", encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        for row in reader:
            rec = BelagaviPeakCrowdRecord(
                year=int(row["Year"].strip()),
                site=row["Site"].strip(),
                category=row["Category"].strip(),
                peak_season=row["Peak_Season"].strip(),
                peak_window=row["Peak_Window"].strip(),
                modeled_peak_crowd=int(row["Modeled_Peak_Crowd"].strip().replace(",", "")),
                data_status=row["Data_Status"].strip(),  # type: ignore[arg-type]
                confidence_tier=row["Confidence_Tier"].strip(),
                notes=row["Notes"].strip(),
            )
            key = (rec.year, rec.site)
            if key in seen_keys:
                raise ValueError(
                    f"Duplicate (Year, Site) entry in Belagavi peak crowd dataset: {key}"
                )
            seen_keys.add(key)
            records.append(rec)

    if not records:
        raise ValueError(f"Belagavi peak crowd dataset is empty: {dataset_path}")

    return records


def resolve_site_name(
    site_or_venue_id: str,
    known_sites: list[str],
) -> Optional[str]:
    """Resolve a site name, venue ID, or normalized alias to a canonical dataset Site."""
    cleaned = site_or_venue_id.strip()
    if not cleaned:
        return None

    if cleaned in VENUE_ID_TO_BELAGAVI_SITE:
        mapped = VENUE_ID_TO_BELAGAVI_SITE[cleaned]
        if mapped in known_sites:
            return mapped

    if cleaned in known_sites:
        return cleaned

    target_norm = _normalize_text(cleaned)
    for site in known_sites:
        if _normalize_text(site) == target_norm:
            return site

    # Check substring / partial alias match only when unambiguous
    candidates = [
        site
        for site in known_sites
        if target_norm in _normalize_text(site) or _normalize_text(site) in target_norm
    ]
    if len(candidates) == 1:
        return candidates[0]

    return None
