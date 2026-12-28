"""
Tourist Crowd Predictor Engine for WANDER-AI.

Implements the dual-engine architecture alongside the Real-Time Context Engine:
- Loads official Karnataka / ASI / Belagavi annual crowd records (WR0001-WR0037).
- Supports All-India and Karnataka tourist destination discovery via Geoapify + verified
  Karnataka monument coordinates, generating geographical heatmap points [lat, lon, intensity].
- Strictly separates annual benchmarks (hourly_training_eligible=False) from
  hourly ML predictions so annual statistics are NEVER mislabeled as hourly forecasts.
- Never uses random numbers; optional synthetic preview mode uses explicit deterministic
  estimates strictly flagged synthetic_test (never presented as real-world data).
"""

from datetime import date as date_cls, datetime, timezone
from decimal import Decimal
import hashlib
import json
import math
from pathlib import Path
import re
from typing import Any, Optional

from data.crowd_dataset import (
    DEFAULT_CROWD_DATASET_PATH,
    CrowdAnnualRecord,
    load_tourist_crowd_annual_dataset,
    match_venue_to_crowd_record,
)
from models.schemas import (
    Coordinates,
    CostBreakdown,
    CrowdEstimate,
    CrowdPredictorSummary,
    DiscoveryCategory,
    LocationDetails,
    OpeningHoursInfo,
    OperationalStatusInfo,
    PlaceType,
    PriceInfo,
    PricingUnit,
    RecommendedVenue,
    SourceReference,
    SourceType,
    Venue,
    VenueRecommendationRequest,
    VenueRecommendationResponse,
    VerificationStatus,
    VisitingOrderStop,
    WeatherContext,
)
from services.geoapify_service import GeoapifyService

DEFAULT_KARNATAKA_GEO_PATH = (
    Path(__file__).resolve().parents[1] / "data" / "karnataka_india_places_geo.json"
)


def _percentile(sorted_vals: list[int], pct: float) -> float:
    if not sorted_vals:
        return 0.0
    if len(sorted_vals) == 1:
        return float(sorted_vals[0])
    idx = (len(sorted_vals) - 1) * (pct / 100.0)
    lo = int(idx)
    hi = min(lo + 1, len(sorted_vals) - 1)
    frac = idx - lo
    return float(sorted_vals[lo]) * (1.0 - frac) + float(sorted_vals[hi]) * frac


def _haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.atan2(math.sqrt(a), math.sqrt(1 - a))


def resolve_filter_mode(
    preferred_categories: Optional[list[str]] = None,
    interests: Optional[list[str]] = None,
) -> str:
    cats = [c.strip().lower() for c in (preferred_categories or []) if c and c.strip()]
    tags = [t.strip().lower() for t in (interests or []) if t and t.strip()]
    joined = " ".join(cats + tags)

    if any("food" in c or "caf" in c for c in cats) or any(
        k in tags for k in ("food", "cafe", "cafes", "coffee", "restaurant", "biryani")
    ):
        return "food"
    if any("adventure" in c for c in cats) or any(
        k in tags for k in ("adventure", "sim_racing", "gaming", "kart", "sport", "pool")
    ):
        return "adventure"
    if any("unique" in c for c in cats) or any(
        k in tags for k in ("unique", "museum", "planetarium", "gallery", "culture")
    ):
        return "unique"
    if any(k in joined for k in ("heritage", "fort", "temple", "monument", "history")):
        return "heritage"
    if any("nature" in c for c in cats) or any(
        k in tags for k in ("nature", "waterfall", "wildlife", "dam", "lake", "park", "hills")
    ):
        return "nature"
    return "all"


def _classify_place_nature_or_type(name: str, cat_text: str) -> str:
    """Classify a raw place into one of: nature, food, adventure, unique, heritage."""
    combined = f"{name} {cat_text}".lower()
    if any(k in combined for k in ("cafe", "café", "coffee", "restaurant", "bistro", "bakery", "dining", "fast food", "catering")):
        return "food"
    if any(k in combined for k in ("adventure", "kart", "sport", "climbing", "riding", "theme park", "activity park", "water park", "stadium")):
        return "adventure"
    if any(k in combined for k in ("museum", "planetarium", "gallery", "science", "culture", "aquarium")):
        return "unique"
    if any(k in combined for k in ("fort", "temple", "palace", "church", "basadi", "rauza", "gumbaz", "tomb", "heritage", "monument", "caves", "cave", "matha", "ashram", "kshetra", "soudha", "gate", "haveli", "jantar", "mahal", "minar")):
        return "heritage"
    if any(k in combined for k in ("waterfall", "falls", "dam", "lake", "reservoir", "park", "garden", "wildlife", "sanctuary", "zoo", "hill", "forest", "mountain", "peak", "valley", "viewpoint", "natural", "river", "beach")):
        return "nature"
    return "heritage"


def _map_geoapify_category(
    cat_text: str,
    name: str = "",
    filter_mode: str = "all",
) -> tuple[PlaceType, DiscoveryCategory]:
    combined = f"{name} {cat_text}".lower()
    if filter_mode == "food" or "cafe" in combined or "coffee" in combined:
        if "cafe" in combined or "coffee" in combined:
            return PlaceType.CAFE, DiscoveryCategory.FOOD_AND_CAFES
        return PlaceType.RESTAURANT, DiscoveryCategory.FOOD_AND_CAFES
    if filter_mode == "adventure":
        return PlaceType.ADVENTURE_PARK, DiscoveryCategory.ADVENTURE_AND_FUN
    if filter_mode == "unique" or "museum" in combined:
        return PlaceType.MULTI_EXPERIENCE_VENUE, DiscoveryCategory.UNIQUE_EXPERIENCES
    if "waterfall" in combined or "falls" in combined:
        return PlaceType.WATERFALL, DiscoveryCategory.NATURE_AND_TOURIST
    if "lake" in combined or "dam" in combined or "reservoir" in combined:
        return PlaceType.LAKEFRONT, DiscoveryCategory.NATURE_AND_TOURIST
    if any(k in combined for k in ("park", "garden", "zoo", "forest", "wildlife")):
        return PlaceType.BOTANICAL_GARDEN, DiscoveryCategory.NATURE_AND_TOURIST
    if filter_mode == "heritage" or any(
        k in combined for k in ("heritage", "monument", "castle", "fort", "temple", "archaeological", "memorial", "palace", "church", "basadi", "gumbaz")
    ):
        return PlaceType.HERITAGE_SITE, DiscoveryCategory.NATURE_AND_TOURIST
    if "restaurant" in combined or "catering" in combined:
        return PlaceType.RESTAURANT, DiscoveryCategory.FOOD_AND_CAFES
    return PlaceType.VIEWPOINT, DiscoveryCategory.NATURE_AND_TOURIST


def _safe_venue_id(prefix: str, raw_id: str, idx: int) -> str:
    slug = re.sub(r"[^A-Z0-9-]+", "-", raw_id.upper()).strip("-")
    if len(slug) > 40:
        digest = hashlib.sha1(raw_id.encode("utf-8")).hexdigest()[:8].upper()
        slug = f"{slug[:28]}-{digest}"
    candidate = f"{prefix}-{slug}" if slug else f"{prefix}-{idx:03d}"
    return candidate[:60]


class CrowdPredictorService:
    """Evaluates crowd estimates, heatmap intensities, and suggested visiting order."""

    def __init__(
        self,
        dataset_path: Path = DEFAULT_CROWD_DATASET_PATH,
        geo_lookup_path: Path = DEFAULT_KARNATAKA_GEO_PATH,
    ) -> None:
        self.dataset_path = dataset_path
        self.geo_lookup_path = geo_lookup_path
        self.records: list[CrowdAnnualRecord] = load_tourist_crowd_annual_dataset(dataset_path)
        self._belagavi_totals = sorted(
            r.total_visitors
            for r in self.records
            if r.training_group == "belagavi_attraction_annual"
        )
        self._asi_totals = sorted(
            r.total_visitors
            for r in self.records
            if r.training_group == "asi_monument_annual"
        )

    @property
    def hourly_eligible_count(self) -> int:
        return sum(
            1
            for r in self.records
            if r.hourly_training_eligible and r.observation_type == "hourly"
        )

    def _load_geo_lookup(self) -> list[dict[str, Any]]:
        if not self.geo_lookup_path.exists():
            return []
        try:
            return json.loads(self.geo_lookup_path.read_text(encoding="utf-8"))
        except Exception:
            return []

    def _classify_against_group(
        self,
        total_visitors: int,
        training_group: str,
    ) -> tuple[str, float]:
        pool = (
            self._belagavi_totals
            if training_group == "belagavi_attraction_annual" and self._belagavi_totals
            else self._asi_totals
        )
        if not pool:
            return "Moderate", 0.5

        p25 = _percentile(pool, 25.0)
        p50 = _percentile(pool, 50.0)
        p75 = _percentile(pool, 75.0)
        min_v = float(pool[0])
        max_v = max(float(pool[-1]), p75 + 1.0)

        if total_visitors <= p25:
            span = max(1.0, p25 - min_v)
            score = 0.14 + 0.11 * max(0.0, total_visitors - min_v) / span
            return "Low", round(min(1.0, max(0.0, score)), 3)
        if total_visitors <= p50:
            span = max(1.0, p50 - p25)
            score = 0.25 + 0.25 * (total_visitors - p25) / span
            return "Moderate", round(min(1.0, max(0.0, score)), 3)
        if total_visitors <= p75:
            span = max(1.0, p75 - p50)
            score = 0.50 + 0.25 * (total_visitors - p50) / span
            return "High", round(min(1.0, max(0.0, score)), 3)
        span = max(1.0, max_v - p75)
        score = 0.75 + 0.25 * min(1.0, (total_visitors - p75) / span)
        return "Very High", round(min(1.0, max(0.0, score)), 3)

    def _deterministic_synthetic_estimate(
        self,
        venue_name: str,
        category: str,
        hour: int,
    ) -> CrowdEstimate:
        """
        Deterministic (non-random) synthetic_test estimate strictly for UI/heatmap
        preview when real historical data is missing and the user explicitly enables
        synthetic preview mode. Never presented as real-world data.
        """
        digest = int(hashlib.sha256(venue_name.lower().encode("utf-8")).hexdigest()[:8], 16)
        base_tier = (digest % 4)  # 0..3 deterministic spread across Low..Very High
        diurnal = math.sin(math.pi * max(0.0, min(1.0, (hour - 6) / 15.0)))
        cat_boost = 0.12 if any(k in category.lower() for k in ("heritage", "museum", "fort", "temple")) else 0.0
        raw_score = 0.16 + base_tier * 0.20 + diurnal * 0.18 + cat_boost
        norm = round(min(0.96, max(0.12, raw_score)), 3)

        if norm < 0.25:
            lvl = "Low"
        elif norm < 0.50:
            lvl = "Moderate"
        elif norm <= 0.75:
            lvl = "High"
        else:
            lvl = "Very High"

        return CrowdEstimate(
            crowd_estimate_status="synthetic_test",
            crowd_level=lvl,
            normalized_crowd_score=norm,
            prediction_label=f"Synthetic Test Estimate ({lvl} · NOT real data)",
            hourly_training_eligible=False,
            hourly_prediction_status="insufficient_data",
            data_source="synthetic_test_simulation",
            limitations=(
                "Synthetic pipeline-test estimate (deterministic, not real historical counts) "
                "generated because no real visitor dataset exists for this attraction yet."
            ),
        )

    def estimate_for_venue(
        self,
        venue_id: str,
        venue_name: str,
        *,
        category: str = "",
        hour: int = 11,
        include_synthetic_preview: bool = False,
    ) -> CrowdEstimate:
        """Produce a transparent annual-reference, synthetic_test preview, or Insufficient-data estimate."""
        matched = match_venue_to_crowd_record(
            venue_id=venue_id,
            venue_name=venue_name,
            records=self.records,
        )
        if matched is None:
            if include_synthetic_preview:
                return self._deterministic_synthetic_estimate(venue_name, category, hour)
            return CrowdEstimate(
                crowd_estimate_status="insufficient_data",
                crowd_level="Insufficient data",
                normalized_crowd_score=None,
                prediction_label="Insufficient data",
                hourly_training_eligible=False,
                hourly_prediction_status="insufficient_data",
                limitations=(
                    "No annual or hourly visitor count dataset is available for this venue yet. "
                    "Marked as Insufficient data rather than guessing crowd counts."
                ),
            )

        crowd_level, norm_score = self._classify_against_group(
            matched.total_visitors,
            matched.training_group,
        )
        return CrowdEstimate(
            crowd_estimate_status="annual_reference_only",
            crowd_level=crowd_level,
            normalized_crowd_score=norm_score,
            prediction_label=(
                f"Annual Reference Estimate ({crowd_level} · {matched.total_visitors:,} visits in {matched.year})"
            ),
            record_id=matched.record_id,
            matched_attraction_name=matched.attraction_name,
            reporting_period=matched.reporting_period,
            year=matched.year,
            annual_visitors=matched.total_visitors,
            domestic_visitors=matched.domestic_visitors,
            foreign_visitors=matched.foreign_visitors,
            training_group=matched.training_group,
            hourly_training_eligible=matched.hourly_training_eligible,
            hourly_prediction_status="insufficient_data",
            data_source=matched.data_source,
            source_url=matched.source_url,
            data_notes=matched.data_notes,
            limitations=(
                f"Derived from official {matched.reporting_period} annual count ({matched.total_visitors:,} visits; "
                "hourly_training_eligible=FALSE). Hourly crowd prediction is marked Insufficient data."
            ),
        )

    def build_state_trend_note(self) -> Optional[str]:
        state_rows = sorted(
            [r for r in self.records if r.training_group == "state_annual_trend"],
            key=lambda r: r.year,
        )
        if len(state_rows) >= 2:
            prev, curr = state_rows[-2], state_rows[-1]
            pct = ((curr.total_visitors - prev.total_visitors) / max(1, prev.total_visitors)) * 100.0
            return (
                f"Karnataka state-wide tourist visits grew from {prev.total_visitors:,} ({prev.year}) "
                f"to {curr.total_visitors:,} ({curr.year}, +{pct:.2f}% YoY) per Ministry of Tourism 2026."
            )
        if len(state_rows) == 1:
            r = state_rows[0]
            return f"Karnataka state-wide visits ({r.year}): {r.total_visitors:,}."
        return None

    def build_suggested_visiting_order(
        self,
        enriched_recs: list[RecommendedVenue],
    ) -> list[VisitingOrderStop]:
        hours_rank = {
            "within_published_hours": 0,
            "within_daylight_guidance": 1,
            "unknown_or_indeterminate": 2,
            "before_opening": 3,
            "during_closed_interval": 4,
            "after_closing": 5,
            "outside_daylight_guidance": 6,
            "closed_on_day": 7,
        }

        def sort_key(rec: RecommendedVenue) -> tuple:
            est = rec.crowd_estimate
            crowd_weight = (
                est.normalized_crowd_score
                if est is not None and est.normalized_crowd_score is not None
                else 0.45
            )
            dist = rec.outbound_distance_km if rec.outbound_distance_km is not None else 9999.0
            return (
                hours_rank.get(rec.published_hours_status, 2),
                round(crowd_weight, 2),
                dist,
                -rec.match_score,
                rec.venue.id,
            )

        ordered = sorted(enriched_recs, key=sort_key)
        stops: list[VisitingOrderStop] = []

        for idx, rec in enumerate(ordered, start=1):
            est = rec.crowd_estimate
            crowd_lvl = est.crowd_level if est else "Insufficient data"
            annual_cnt = est.annual_visitors if est else None
            norm_score = est.normalized_crowd_score if est else None

            reasons: list[str] = []
            if est and est.annual_visitors is not None:
                reasons.append(f"{crowd_lvl} annual reference ({est.annual_visitors:,}/yr)")
            elif est and est.crowd_estimate_status == "synthetic_test":
                reasons.append(f"{crowd_lvl} (synthetic test estimate)")
            else:
                reasons.append("Crowd data insufficient (ranked by schedule & fit)")

            if rec.outbound_distance_km is not None:
                eta_part = (
                    f"~{rec.outbound_travel_minutes} min"
                    if rec.outbound_travel_minutes is not None
                    else "road route"
                )
                reasons.append(f"{rec.outbound_distance_km} km ({eta_part})")

            if rec.published_hours_status in {"within_published_hours", "within_daylight_guidance"}:
                reasons.append("currently within open/daylight window")

            stops.append(
                VisitingOrderStop(
                    stop_number=idx,
                    venue_id=rec.venue.id,
                    venue_name=rec.venue.name,
                    crowd_level=crowd_lvl,
                    annual_visitors=annual_cnt,
                    normalized_crowd_score=norm_score,
                    outbound_distance_km=rec.outbound_distance_km,
                    outbound_travel_minutes=rec.outbound_travel_minutes,
                    published_hours_status=rec.published_hours_status,
                    order_reason=" · ".join(reasons),
                )
            )

        return stops

    def _extract_heatmap_points(self, recs: list[RecommendedVenue]) -> list[list[float]]:
        points: list[list[float]] = []
        for rec in recs:
            est = rec.crowd_estimate
            coords = rec.venue.coordinates
            if (
                est is not None
                and est.normalized_crowd_score is not None
                and coords is not None
                and coords.is_verified
            ):
                points.append([coords.latitude, coords.longitude, est.normalized_crowd_score])
        return points

    def enrich_recommendation_response(
        self,
        response: VenueRecommendationResponse,
        *,
        include_synthetic_preview: bool = False,
        hour: int = 11,
    ) -> VenueRecommendationResponse:
        """Attach Crowd Estimates, Heatmap Points, Suggested Visiting Order, and Dataset Summary."""
        enriched_recs = [
            rec.model_copy(
                update={
                    "crowd_estimate": self.estimate_for_venue(
                        venue_id=rec.venue.id,
                        venue_name=rec.venue.name,
                        category=" ".join(rec.venue.discovery_categories),
                        hour=hour,
                        include_synthetic_preview=include_synthetic_preview,
                    )
                }
            )
            for rec in response.recommendations
        ]

        visiting_order = self.build_suggested_visiting_order(enriched_recs)
        heatmap_points = self._extract_heatmap_points(enriched_recs)
        matched_annual = sum(
            1
            for rec in enriched_recs
            if rec.crowd_estimate is not None
            and rec.crowd_estimate.crowd_estimate_status == "annual_reference_only"
        )
        insufficient = sum(
            1
            for rec in enriched_recs
            if rec.crowd_estimate is None
            or rec.crowd_estimate.crowd_estimate_status == "insufficient_data"
        )

        summary = CrowdPredictorSummary(
            dataset_record_count=len(self.records),
            hourly_training_eligible_records=self.hourly_eligible_count,
            hourly_model_status="not_trained_annual_only"
            if self.hourly_eligible_count == 0
            else "trained",
            matched_venues_with_annual_data=matched_annual,
            venues_with_insufficient_data=insufficient,
            state_annual_trend_note=self.build_state_trend_note(),
            methodology_note=(
                "Annual visitor totals from Ministry of Tourism / ASI / Belagavi District 2024 "
                "are used strictly as annual popularity benchmarks (hourly_training_eligible=FALSE). "
                "Hourly crowd forecasting requires hourly-eligible ticketing/sensor records."
            ),
        )

        return response.model_copy(
            update={
                "recommendations": enriched_recs,
                "suggested_visiting_order": visiting_order,
                "crowd_predictor_summary": summary,
                "heatmap_points": heatmap_points,
                "is_synthetic_preview": include_synthetic_preview,
            }
        )

    def build_india_karnataka_heatmap(
        self,
        *,
        destination: str,
        date_str: Optional[str] = None,
        hour: int = 11,
        preferred_categories: Optional[list[str]] = None,
        interests: Optional[list[str]] = None,
        include_synthetic_preview: bool = False,
        geo_service: Optional[GeoapifyService] = None,
    ) -> VenueRecommendationResponse:
        """
        Discover attractions across Karnataka or All-India for any searched place name
        and category filter, returning a VenueRecommendationResponse with heatmap_points.
        """
        cleaned = destination.strip()
        lower = cleaned.lower()
        filter_mode = resolve_filter_mode(preferred_categories, interests)
        is_weekend_selected = False
        if date_str:
            try:
                is_weekend_selected = date_cls.fromisoformat(date_str).weekday() >= 5
            except ValueError:
                pass

        geo_lookup = self._load_geo_lookup()
        origin_coords: Optional[Coordinates] = None
        origin_source = "Karnataka & All-India Official Dataset"
        raw_places: list[dict[str, Any]] = []

        def matches_filter(name: str, category: str) -> bool:
            if filter_mode == "all":
                return True
            bucket = _classify_place_nature_or_type(name, category)
            return bucket == filter_mode

        if lower in {"karnataka", "all karnataka", "karnataka state"}:
            origin_coords = Coordinates(latitude=15.3173, longitude=75.7139, is_verified=True)
            seen_names: set[str] = set()
            for idx, entry in enumerate(geo_lookup, start=1):
                cat_guess = (
                    "Heritage Monument"
                    if entry["training_group"] == "asi_monument_annual"
                    else "Tourist Attraction"
                )
                if not matches_filter(entry["attraction_name"], cat_guess):
                    continue
                seen_names.add(entry["attraction_name"].lower())
                raw_places.append(
                    {
                        "id": _safe_venue_id("VEN-KA", entry["attraction_name"], idx),
                        "name": entry["attraction_name"],
                        "category": cat_guess,
                        "latitude": entry["latitude"],
                        "longitude": entry["longitude"],
                        "location": f"{entry.get('district') or entry['state']}, Karnataka",
                        "address": entry.get("display_name"),
                        "description": f"Official dataset destination in {entry.get('district') or 'Karnataka'}, tracked in WANDER-AI annual statistics.",
                        "opening_hours": None,
                    }
                )

            if filter_mode in {"nature", "food", "adventure", "unique"}:
                svc = geo_service or GeoapifyService()
                hubs = (
                    ("Jog Falls, Karnataka", "Coorg, Karnataka", "Nandi Hills, Karnataka")
                    if filter_mode == "nature"
                    else ("Bengaluru, Karnataka", "Mysuru, Karnataka")
                )
                for hub in hubs:
                    try:
                        discovered = svc.discover_destination(hub, category_key=filter_mode)
                        for idx, item in enumerate(discovered.get("attractions", [])[:8], start=1):
                            if item["name"].lower() in seen_names:
                                continue
                            if filter_mode == "nature" and not matches_filter(item["name"], item["category"]):
                                continue
                            seen_names.add(item["name"].lower())
                            raw_places.append(
                                {
                                    "id": _safe_venue_id("VEN-KA", item["external_id"], idx),
                                    "name": item["name"],
                                    "category": item["category"],
                                    "latitude": item["latitude"],
                                    "longitude": item["longitude"],
                                    "location": f"{item.get('city') or hub}, Karnataka",
                                    "address": item.get("address"),
                                    "description": f"{item['category']} in {item.get('city') or 'Karnataka'} (discovered via Geoapify).",
                                    "opening_hours": item.get("opening_hours"),
                                }
                            )
                    except Exception:
                        continue
        elif lower in {"india", "all india"}:
            origin_coords = Coordinates(latitude=20.5937, longitude=78.9629, is_verified=True)
            origin_source = "All-India & Karnataka Dataset + Geoapify"
            seen_names = set()
            for idx, entry in enumerate(geo_lookup, start=1):
                cat_guess = (
                    "Heritage Monument"
                    if entry["training_group"] == "asi_monument_annual"
                    else "Tourist Attraction"
                )
                if not matches_filter(entry["attraction_name"], cat_guess):
                    continue
                seen_names.add(entry["attraction_name"].lower())
                raw_places.append(
                    {
                        "id": _safe_venue_id("VEN-IN", entry["attraction_name"], idx),
                        "name": entry["attraction_name"],
                        "category": cat_guess,
                        "latitude": entry["latitude"],
                        "longitude": entry["longitude"],
                        "location": f"{entry.get('district') or entry['state']}, India",
                        "address": entry.get("display_name"),
                        "description": f"Official dataset destination in {entry.get('district') or entry['state']}, India.",
                        "opening_hours": None,
                    }
                )
            svc = geo_service or GeoapifyService()
            for city_name in ("Jaipur", "Agra", "New Delhi"):
                try:
                    discovered = svc.discover_destination(city_name, category_key=filter_mode)
                    for idx, item in enumerate(discovered.get("attractions", [])[:6], start=1):
                        if item["name"].lower() in seen_names:
                            continue
                        if filter_mode == "nature" and not matches_filter(item["name"], item["category"]):
                            continue
                        seen_names.add(item["name"].lower())
                        raw_places.append(
                            {
                                "id": _safe_venue_id("VEN-IN", item["external_id"], idx),
                                "name": item["name"],
                                "category": item["category"],
                                "latitude": item["latitude"],
                                "longitude": item["longitude"],
                                "location": f"{item.get('city') or city_name}, India",
                                "address": item.get("address"),
                                "description": f"{item['category']} discovered via Geoapify in {item.get('city') or city_name}.",
                                "opening_hours": item.get("opening_hours"),
                            }
                        )
                except Exception:
                    continue
        else:
            svc = geo_service or GeoapifyService()
            discovered = svc.discover_destination(cleaned, category_key=filter_mode)
            center = discovered["center"]
            origin_coords = Coordinates(
                latitude=center["lat"],
                longitude=center["lon"],
                is_verified=True,
            )
            origin_source = f"Geoapify ({center['display_name']})"

            seen_names = set()
            for idx, entry in enumerate(geo_lookup, start=1):
                dist = _haversine_km(center["lat"], center["lon"], entry["latitude"], entry["longitude"])
                if dist <= 35.0 and matches_filter(entry["attraction_name"], "Heritage Monument"):
                    seen_names.add(entry["attraction_name"].lower())
                    raw_places.append(
                        {
                            "id": _safe_venue_id("VEN-DS", entry["attraction_name"], idx),
                            "name": entry["attraction_name"],
                            "category": "Heritage Monument",
                            "latitude": entry["latitude"],
                            "longitude": entry["longitude"],
                            "location": f"{entry.get('district') or entry['state']}, India",
                            "address": entry.get("display_name"),
                            "description": f"Official dataset monument/attraction near {cleaned} ({dist:.1f} km from center).",
                            "opening_hours": None,
                            "dist_km": round(dist, 2),
                        }
                    )

            for idx, item in enumerate(discovered.get("attractions", []), start=1):
                if item["name"].lower() in seen_names:
                    continue
                if filter_mode in {"nature", "heritage"} and not matches_filter(item["name"], item["category"]):
                    continue
                seen_names.add(item["name"].lower())
                dist = _haversine_km(center["lat"], center["lon"], item["latitude"], item["longitude"])
                raw_places.append(
                    {
                        "id": _safe_venue_id("VEN-IN", item["external_id"], idx),
                        "name": item["name"],
                        "category": item["category"],
                        "latitude": item["latitude"],
                        "longitude": item["longitude"],
                        "location": f"{item.get('city') or cleaned}, India",
                        "address": item.get("address"),
                        "description": f"{item['category']} discovered via Geoapify in {item.get('city') or cleaned}.",
                        "opening_hours": item.get("opening_hours"),
                        "dist_km": round(dist, 2),
                    }
                )

        recs: list[RecommendedVenue] = []
        effective_hour = min(23, hour + (1 if is_weekend_selected else 0))
        for place in raw_places:
            place_type, disc_cat = _map_geoapify_category(
                place["category"], place["name"], filter_mode=filter_mode
            )
            verified_now = datetime.now(timezone.utc)
            source_ref = SourceReference(
                source_name="Geoapify / Verified Tourism Location",
                source_type=SourceType.VERIFIED_MAP_LISTING,
                source_url="https://www.geoapify.com/",
                last_verified_at=verified_now,
            )
            venue = Venue(
                id=place["id"],
                name=place["name"],
                place_type=place_type,
                discovery_categories=[disc_cat],
                description=place["description"] if len(place["description"]) >= 10 else f"{place['name']} in {place['location']}.",
                location=place["location"][:120],
                location_details=LocationDetails(address=place.get("address")),
                coordinates=Coordinates(
                    latitude=place["latitude"],
                    longitude=place["longitude"],
                    is_verified=True,
                    sources=[source_ref],
                    last_verified_at=verified_now,
                ),
                indoor_outdoor="outdoor",
                opening_hours=OpeningHoursInfo(),
                operational_status=OperationalStatusInfo(),
                entry_charge=PriceInfo(
                    pricing_unit=PricingUnit.UNKNOWN,
                    verification_status=VerificationStatus.UNKNOWN,
                ),
                supports_standalone_visit=True,
                is_sample_data=False,
                verification_status=VerificationStatus.VERIFIED,
                data_source="geoapify",
                sources=[source_ref],
                last_verified_at=verified_now,
            )

            dist_km = place.get("dist_km")
            recs.append(
                RecommendedVenue(
                    venue=venue,
                    recommendation_mode="venue_only",
                    cost_breakdown=CostBreakdown(
                        venue_entry_group_cost=None,
                        venue_entry_per_person_cost=None,
                        total_group_cost=Decimal("0.00"),
                        total_per_person_cost=Decimal("0.00"),
                        has_unknown_price_component=True,
                        venue_entry_price_known=False,
                        budget_fit_status="not_evaluated",
                        is_final_total_confirmed=False,
                    ),
                    match_score=82.0,
                    distance_km=dist_km,
                    distance_type="straight_line_haversine" if dist_km is not None else "unavailable",
                    approximate_proximity_km=dist_km,
                    suitability_reasons=[
                        f"Discovered in {place['location']} for All-India / Karnataka crowd heatmap."
                    ],
                )
            )

        req_summary = VenueRecommendationRequest(
            location=cleaned,
            coordinates=origin_coords,
            available_time_minutes=180,
            budget=Decimal("500.00"),
            group_size=2,
            include_unknown_prices=True,
        )
        base_resp = VenueRecommendationResponse(
            request_summary=req_summary,
            weather_context=WeatherContext(),
            travel_time_data_available=False,
            surprise_me_applied=False,
            total_matches=len(recs),
            recommendations=recs,
            origin_resolution_status="geocoded_locality",
            resolved_origin_coordinates=origin_coords,
            origin_coordinates_source=origin_source,
            contains_sample_data=False,
            message=(
                f"Showing {len(recs)} tourist attractions for '{cleaned}' across Karnataka / All-India."
            ),
        )
        return self.enrich_recommendation_response(
            base_resp,
            include_synthetic_preview=include_synthetic_preview,
            hour=effective_hour,
        )

    def get_benchmarks_by_group(self, training_group: str) -> list[dict[str, Any]]:
        rows = [r for r in self.records if r.training_group == training_group]
        out: list[dict[str, Any]] = []
        for r in rows:
            if r.geography_level in {"attraction", "monument"}:
                level, score = self._classify_against_group(r.total_visitors, r.training_group)
            else:
                level, score = "State Benchmark", None
            out.append(
                {
                    **r.model_dump(),
                    "relative_crowd_level": level,
                    "normalized_crowd_score": score,
                }
            )
        return out

    def train_hourly_model_if_eligible(self, records: list[CrowdAnnualRecord]) -> None:
        eligible = [
            r
            for r in records
            if r.hourly_training_eligible and r.observation_type == "hourly"
        ]
        if not eligible:
            raise ValueError(
                "Hourly RandomForest training blocked: 0 records have "
                "hourly_training_eligible=True and observation_type='hourly'. "
                "Annual records (WR0001-WR0037) cannot train an hourly model."
            )
