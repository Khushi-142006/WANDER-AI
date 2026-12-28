"""Geocode official Karnataka ASI & Belagavi dataset places with strict Karnataka bounds validation."""

import json
from pathlib import Path
import sys

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from data.crowd_dataset import (  # noqa: E402
    VENUE_TO_CROWD_RECORD_ID,
    load_tourist_crowd_annual_dataset,
)
from data.venue_loader import load_real_world_venues_and_offerings  # noqa: E402
from services.geoapify_service import GeoapifyService, GeoapifyServiceError  # noqa: E402

OUT_PATH = BACKEND_DIR / "data" / "karnataka_india_places_geo.json"

QUERY_OVERRIDES = {
    "Jaina & Vaishnava Cave, Badami Cave": "Badami Cave Temples, Badami, Karnataka, India",
    "Group of Temples Monuments (WH), Pattadakal": "Pattadakal, Bagalkot, Karnataka, India",
    "Durga Temple, Aihole": "Durga Temple, Aihole, Bagalkot, Karnataka, India",
    "Jain Temple & Sculpture Gallery, Lakkundi": "Lakkundi, Gadag, Karnataka, India",
    "Tipu Sultan Palace": "Tipu Sultan Summer Palace, Bengaluru, Karnataka, India",
    "Keshav Temple, Somnathpur": "Somanathapura, Mysuru, Karnataka, India",
    "Kittur Rani Chennamma Zoo, Bhutaramanahatti": "Bhutaramanahatti, Belagavi, Karnataka, India",
    "Hidkal Dam": "Hidkal Dam, Hukkeri, Belagavi, Karnataka, India",
    "Nidasoshi Durdhundeshwar Matha": "Nidasoshi, Hukkeri, Belagavi, Karnataka, India",
    "Rajahamsagad Fort": "Rajahamsagad, Belagavi, Karnataka, India",
    "Kakati Fort": "Kakati, Belagavi, Karnataka, India",
    "Pant Balekundri Kshetra": "Balekundri, Belagavi, Karnataka, India",
}


def in_karnataka_bounds(lat: float, lon: float) -> bool:
    return 11.5 <= lat <= 18.6 and 74.0 <= lon <= 78.6


def main() -> None:
    records = load_tourist_crowd_annual_dataset()
    belagavi_dataset = load_real_world_venues_and_offerings()
    belagavi_by_id = {v.id: v for v in belagavi_dataset.venues}

    # Prefer verified OSM coordinates from belagavi_venues_offerings.json where mapped
    record_to_verified_coords: dict[str, tuple[float, float, str]] = {}
    for venue_id, rec_id in VENUE_TO_CROWD_RECORD_ID.items():
        v = belagavi_by_id.get(venue_id)
        if v and v.coordinates and v.coordinates.is_verified:
            record_to_verified_coords[rec_id] = (
                v.coordinates.latitude,
                v.coordinates.longitude,
                v.location,
            )

    geo = GeoapifyService()
    by_name: dict[str, dict] = {}
    for rec in records:
        if rec.geography_level not in {"monument", "attraction"}:
            continue
        key = rec.attraction_name.strip()
        if key in by_name:
            continue

        rec_ids = [r.record_id for r in records if r.attraction_name == key]
        verified_hit = next(
            (record_to_verified_coords[rid] for rid in rec_ids if rid in record_to_verified_coords),
            None,
        )
        if verified_hit:
            by_name[key] = {
                "attraction_name": rec.attraction_name,
                "record_ids": rec_ids,
                "training_group": rec.training_group,
                "state": rec.state,
                "district": rec.district,
                "latitude": verified_hit[0],
                "longitude": verified_hit[1],
                "display_name": verified_hit[2],
                "coordinate_source": "verified_belagavi_atlas_osm",
            }
            print(f"OSM {key}: {verified_hit[0]:.4f}, {verified_hit[1]:.4f}")
            continue

        query = QUERY_OVERRIDES.get(
            key,
            f"{rec.attraction_name}, {rec.district or ''}, {rec.state}, India",
        )
        try:
            res = geo.geocode_place(query)
            if not in_karnataka_bounds(res["lat"], res["lon"]):
                print(f"OUT_OF_BOUNDS {key}: {res['lat']:.4f}, {res['lon']:.4f}")
                continue
            by_name[key] = {
                "attraction_name": rec.attraction_name,
                "record_ids": rec_ids,
                "training_group": rec.training_group,
                "state": rec.state,
                "district": rec.district,
                "latitude": res["lat"],
                "longitude": res["lon"],
                "display_name": res["display_name"],
                "coordinate_source": "geoapify",
            }
            print(f"OK  {key}: {res['lat']:.4f}, {res['lon']:.4f}")
        except GeoapifyServiceError as exc:
            print(f"SKIP {key}: {exc.detail}")

    OUT_PATH.write_text(json.dumps(list(by_name.values()), indent=2), encoding="utf-8")
    print(f"Saved {len(by_name)} Karnataka-verified monuments/attractions -> {OUT_PATH}")


if __name__ == "__main__":
    main()
