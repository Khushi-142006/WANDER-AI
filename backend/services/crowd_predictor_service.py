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

from data.belagavi_peak_crowd_dataset import resolve_site_name
from data.crowd_dataset import (
    DEFAULT_CROWD_DATASET_PATH,
    CrowdAnnualRecord,
    load_tourist_crowd_annual_dataset,
    match_venue_to_crowd_record,
)
from models.schemas import (
    BelagaviPeakCrowdPrediction,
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

    has_waterfall_tag = any(
        t in ("waterfall", "waterfalls", "water fall", "water falls", "falls", "hidden waterfalls", "monsoon waterfalls", "forest waterfalls")
        for t in tags
    ) or any("waterfall" in c for c in cats)
    has_nature_scenic_tag = any(
        t in ("nature", "scenic", "viewpoint", "viewpoints", "sunset", "sunrise", "hill", "hills", "mountain", "valley", "wildlife", "dam", "lake", "lakefront", "park", "garden", "forest")
        for t in tags
    ) or any("scenic" in c for c in cats)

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
    if any("temple" in c or "religious" in c for c in cats) or any(
        k in tags for k in ("temple", "temples", "pilgrimage", "mandir", "religious", "basadi", "church", "mosque", "shrine")
    ):
        return "temples"
    if any(k in joined for k in ("heritage", "fort", "forts", "palace", "monument", "history", "historical")):
        return "heritage"
    if has_waterfall_tag and not has_nature_scenic_tag:
        return "waterfalls"
    if has_nature_scenic_tag:
        return "nature"
    if any("nature" in c for c in cats):
        return "nature_and_tourist"
    if has_waterfall_tag:
        return "waterfalls"
    return "all"


_VIEWPOINT_SCENIC_REGEX = re.compile(
    r"\b(view\s*point|viewpoint|sunset|sunrise|overlook|hilltop|hill\s+point|mountain|valley|peak|ridge|lake|lakefront|dam|reservoir|garden|park|wildlife|sanctuary|zoo|forest|beach)\b"
)
_WATERFALL_REGEX = re.compile(r"\b(water\s*falls?|falls)\b")
_TEMPLE_RELIGIOUS_REGEX = re.compile(
    r"\b(temple|temples|mandir|basadi|basti|church|mosque|masjid|gurudwara|matha|ashram|kshetra|shrine|devalaya|devasthana|place_of_worship|place of worship|iskcon)\b"
)
_HISTORICAL_MONUMENT_REGEX = re.compile(
    r"\b(fort|forts|palace|castle|monument|monuments|memorial|tomb|gumbaz|rauza|mahal|minar|haveli|soudha|ruins|archaeological|heritage|museum|jantar)\b"
)


def _classify_place_nature_or_type(name: str, cat_text: str) -> str:
    """Classify a destination strictly into: waterfalls, nature, food, adventure, unique, temples, or heritage."""
    name_low = (name or "").lower().strip()
    cat_low = (cat_text or "").lower().strip()
    combined = f"{name_low} {cat_low}"

    if any(k in combined for k in ("cafe", "café", "coffee", "restaurant", "bistro", "bakery", "dining", "fast food", "catering")):
        return "food"
    if any(k in combined for k in ("adventure", "kart", "sport", "climbing", "riding", "theme park", "activity park", "water park", "stadium", "gaming", "esports")):
        return "adventure"
    if any(k in combined for k in ("museum", "planetarium", "gallery", "science", "aquarium")):
        return "unique"

    # Strictly separate Temples & Religious Places from Historical Forts/Monuments using name/type metadata
    if _TEMPLE_RELIGIOUS_REGEX.search(combined):
        return "temples"
    if _HISTORICAL_MONUMENT_REGEX.search(combined) or any(k in combined for k in ("caves", "cave", "gate", "culture")):
        return "heritage"

    # Separate Waterfalls strictly from Nature & Scenic viewpoints/lakes/parks
    # Explicit viewpoint / sunset / sunrise / hill / dam / lake metadata or name takes precedence over generic "falls" text
    if "waterway=waterfall" in cat_low or cat_low == "waterfall":
        return "waterfalls"
    if _VIEWPOINT_SCENIC_REGEX.search(name_low) or _VIEWPOINT_SCENIC_REGEX.search(cat_low):
        return "nature"
    if "waterfall" in combined or (_WATERFALL_REGEX.search(name_low) and not _VIEWPOINT_SCENIC_REGEX.search(combined)):
        return "waterfalls"
    if _VIEWPOINT_SCENIC_REGEX.search(combined) or "natural" in combined or "river" in combined:
        return "nature"
    return "heritage"


def _map_geoapify_category(
    cat_text: str,
    name: str = "",
    filter_mode: str = "all",
) -> tuple[PlaceType, DiscoveryCategory]:
    name_low = (name or "").lower().strip()
    cat_low = (cat_text or "").lower().strip()
    combined = f"{name_low} {cat_low}"

    if filter_mode == "food" or "cafe" in combined or "coffee" in combined:
        if "cafe" in combined or "coffee" in combined:
            return PlaceType.CAFE, DiscoveryCategory.FOOD_AND_CAFES
        return PlaceType.RESTAURANT, DiscoveryCategory.FOOD_AND_CAFES
    if filter_mode == "adventure":
        return PlaceType.ADVENTURE_PARK, DiscoveryCategory.ADVENTURE_AND_FUN
    if filter_mode == "unique" or "museum" in combined:
        return PlaceType.MULTI_EXPERIENCE_VENUE, DiscoveryCategory.UNIQUE_EXPERIENCES

    bucket = _classify_place_nature_or_type(name, cat_text)
    if bucket == "temples" or filter_mode == "temples":
        return PlaceType.TEMPLE, DiscoveryCategory.NATURE_AND_TOURIST
    if bucket == "waterfalls":
        return PlaceType.WATERFALL, DiscoveryCategory.NATURE_AND_TOURIST
    if "lake" in combined or "dam" in combined or "reservoir" in combined:
        return PlaceType.LAKEFRONT, DiscoveryCategory.NATURE_AND_TOURIST
    if any(k in combined for k in ("park", "garden", "zoo", "forest", "wildlife", "sanctuary")):
        return PlaceType.BOTANICAL_GARDEN, DiscoveryCategory.NATURE_AND_TOURIST
    if bucket == "nature" or any(k in combined for k in ("viewpoint", "view point", "sunset", "sunrise", "hill", "mountain", "peak", "valley", "scenic")):
        return PlaceType.VIEWPOINT, DiscoveryCategory.NATURE_AND_TOURIST
    if filter_mode == "heritage" or bucket == "heritage" or _HISTORICAL_MONUMENT_REGEX.search(combined):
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
        """Attach Crowd Estimates, ML Peak Crowd Predictions, Heatmap Points, Suggested Visiting Order, and Dataset Summary."""
        from services.belagavi_crowd_model_service import BelagaviCrowdModelService

        now_utc = datetime.now(timezone.utc)
        target_year = now_utc.year
        target_month: Optional[int] = now_utc.month
        raw_dep = getattr(response.request_summary, "departure_time", None)
        if isinstance(raw_dep, str) and raw_dep.strip().lower() not in {"", "now"}:
            try:
                parsed_dep = datetime.fromisoformat(raw_dep.strip())
                target_year = parsed_dep.year
                target_month = parsed_dep.month
            except ValueError:
                pass

        try:
            belagavi_model = BelagaviCrowdModelService.get_cached()
        except (FileNotFoundError, ValueError):
            belagavi_model = None

        def _is_belagavi_dataset_venue(rec: RecommendedVenue) -> bool:
            if rec.venue.is_sample_data or rec.venue.id.startswith("VEN-IN-"):
                return False
            loc_blob = " ".join(
                filter(
                    None,
                    [
                        rec.venue.location,
                        rec.venue.location_details.district if rec.venue.location_details else None,
                        rec.venue.location_details.state if rec.venue.location_details else None,
                    ],
                )
            ).lower()
            non_belagavi_cities = (
                "dharwad",
                "hubballi",
                "hubli",
                "mysuru",
                "mysore",
                "bengaluru",
                "bangalore",
                "bagalkot",
                "vijayapura",
                "bijapur",
                "davanagere",
                "goa",
                "panaji",
                "mangalore",
                "mangaluru",
                "hampi",
            )
            if any(city in loc_blob for city in non_belagavi_cities):
                return False
            return rec.venue.id.startswith("VEN-BGM-")

        def _enrich_item(rec: RecommendedVenue) -> RecommendedVenue:
            ml_pred: Optional[BelagaviPeakCrowdPrediction] = None
            if belagavi_model is not None and _is_belagavi_dataset_venue(rec):
                matched_site = resolve_site_name(
                    rec.venue.id, belagavi_model.model.known_sites
                ) or resolve_site_name(rec.venue.name, belagavi_model.model.known_sites)
                if matched_site is not None:
                    ml_pred = BelagaviPeakCrowdPrediction(
                        **belagavi_model.predict(
                            matched_site, target_year, month=target_month
                        )
                    )

            return rec.model_copy(
                update={
                    "crowd_estimate": self.estimate_for_venue(
                        venue_id=rec.venue.id,
                        venue_name=rec.venue.name,
                        category=" ".join(rec.venue.discovery_categories),
                        hour=hour,
                        include_synthetic_preview=include_synthetic_preview,
                    ),
                    "belagavi_peak_crowd_prediction": ml_pred,
                }
            )

        enriched_recs = [_enrich_item(rec) for rec in response.recommendations]
        enriched_extended = [
            _enrich_item(rec) for rec in response.extended_interest_matches
        ]
        enriched_waterfalls = [
            _enrich_item(rec) for rec in response.all_waterfalls_catalogue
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
                "extended_interest_matches": enriched_extended,
                "all_waterfalls_catalogue": enriched_waterfalls,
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
        origin_location: Optional[str] = None,
        origin_coordinates: Optional[Coordinates] = None,
        available_time_minutes: Optional[int] = None,
        max_distance_km: Optional[float] = None,
        departure_time: Optional[str] = None,
        location_service: Optional[Any] = None,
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
            if filter_mode == "nature_and_tourist":
                return bucket in {"nature", "waterfalls"}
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
                        "data_source": "official_dataset",
                    }
                )

            if filter_mode in {"waterfalls", "nature", "nature_and_tourist", "food", "adventure", "unique"}:
                svc = geo_service or GeoapifyService(allow_osm_fallback=True)
                hubs = (
                    ("Jog Falls, Karnataka", "Gokak Falls, Karnataka")
                    if filter_mode == "waterfalls"
                    else ("Jog Falls, Karnataka", "Coorg, Karnataka", "Nandi Hills, Karnataka")
                    if filter_mode in {"nature", "nature_and_tourist"}
                    else ("Bengaluru, Karnataka", "Mysuru, Karnataka")
                )
                geo_cat_key = "nature" if filter_mode in {"nature_and_tourist", "waterfalls"} else filter_mode
                for hub in hubs:
                    try:
                        discovered = svc.discover_destination(hub, category_key=geo_cat_key)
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
                                    "description": f"{item['category']} in {item.get('city') or 'Karnataka'} (discovered via {item.get('data_source') or 'Geoapify'}).",
                                    "opening_hours": item.get("opening_hours"),
                                    "state": item.get("state") or "Karnataka",
                                    "data_source": item.get("data_source") or "geoapify",
                                }
                            )
                    except Exception:
                        continue
        elif lower in {"india", "all india"}:
            origin_coords = Coordinates(latitude=20.5937, longitude=78.9629, is_verified=True)
            origin_source = "All-India & Karnataka Dataset + Live Place Discovery"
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
                        "data_source": "official_dataset",
                    }
                )
            svc = geo_service or GeoapifyService(allow_osm_fallback=True)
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
                                "description": f"{item['category']} discovered via {item.get('data_source') or 'Geoapify'} in {item.get('city') or city_name}.",
                                "opening_hours": item.get("opening_hours"),
                                "state": item.get("state"),
                                "data_source": item.get("data_source") or "geoapify",
                            }
                        )
                except Exception:
                    continue
        else:
            svc = geo_service or GeoapifyService(allow_osm_fallback=True)
            discovered = svc.discover_destination(cleaned, category_key=filter_mode)
            center = discovered["center"]
            origin_coords = Coordinates(
                latitude=center["lat"],
                longitude=center["lon"],
                is_verified=True,
            )
            used_provider = discovered.get("provider_used") or "Geoapify"
            origin_source = f"{used_provider} ({center['display_name']})"

            # Deduplicate against curated Belagavi dataset names
            curated_names: set[str] = set()
            try:
                from data import DEFAULT_BELAGAVI_DATASET_PATH, load_real_world_venues_and_offerings

                curated_ds = load_real_world_venues_and_offerings(DEFAULT_BELAGAVI_DATASET_PATH)
                curated_names = {v.name.strip().lower() for v in curated_ds.venues}
            except Exception:
                pass

            seen_names = set(curated_names)
            for idx, entry in enumerate(geo_lookup, start=1):
                dist = _haversine_km(center["lat"], center["lon"], entry["latitude"], entry["longitude"])
                if dist <= 35.0 and matches_filter(entry["attraction_name"], "Heritage Monument"):
                    if entry["attraction_name"].lower() in seen_names:
                        continue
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
                            "state": entry.get("state"),
                            "data_source": "official_dataset",
                            "dist_km": round(dist, 2),
                        }
                    )

            for idx, item in enumerate(discovered.get("attractions", []), start=1):
                if item["name"].lower() in seen_names:
                    continue
                if filter_mode in {"waterfalls", "nature", "nature_and_tourist", "heritage", "food", "adventure", "unique"} and not matches_filter(item["name"], item["category"]):
                    continue
                seen_names.add(item["name"].lower())
                dist = _haversine_km(center["lat"], center["lon"], item["latitude"], item["longitude"])
                src_used = item.get("data_source") or used_provider
                raw_places.append(
                    {
                        "id": _safe_venue_id("VEN-IN", item["external_id"], idx),
                        "name": item["name"],
                        "category": item["category"],
                        "latitude": item["latitude"],
                        "longitude": item["longitude"],
                        "location": f"{item.get('city') or cleaned}, {item.get('state') or 'India'}",
                        "address": item.get("address"),
                        "description": f"{item['category']} in {item.get('city') or cleaned} (source: {src_used}).",
                        "opening_hours": item.get("opening_hours"),
                        "state": item.get("state"),
                        "data_source": src_used,
                        "dist_km": round(dist, 2),
                    }
                )

        # Resolve user origin (when provided) for shared nationwide road routing & ETA calculation
        from datetime import timedelta
        from zoneinfo import ZoneInfo
        from services.location_service import LocationService
        from services.opening_hours_service import evaluate_published_opening_hours

        loc_svc = location_service or LocationService()
        resolved_user_origin: Optional[Coordinates] = None
        user_origin_status: Literal[
            "user_coordinates", "geocoded_locality", "failed_or_missing", "not_attempted"
        ] = "not_attempted"
        user_origin_source = origin_source

        if origin_coordinates is not None and origin_coordinates.is_verified:
            resolved_user_origin = origin_coordinates
            user_origin_status = "user_coordinates"
            user_origin_source = origin_location or "Verified User GPS"
        elif origin_location and origin_location.strip():
            g_res = loc_svc.geocode_location(origin_location.strip(), scope_bounds=None)
            if g_res.resolved and g_res.coordinates is not None:
                resolved_user_origin = g_res.coordinates
                user_origin_status = "geocoded_locality"
                user_origin_source = g_res.provider or origin_location.strip()
            else:
                user_origin_status = "failed_or_missing"

        ist = ZoneInfo("Asia/Kolkata")
        dep_dt = datetime.now(ist)
        if departure_time and departure_time.strip().lower() != "now":
            dep_raw = departure_time.strip()
            try:
                p_dep = datetime.fromisoformat(dep_raw)
                dep_dt = p_dep.astimezone(ist) if p_dep.tzinfo else p_dep.replace(tzinfo=ist)
            except ValueError:
                # Also accept HTML time-input strings like "10:00" or "10:00:00"
                parts = dep_raw.split(":")
                if len(parts) in (2, 3) and parts[0].isdigit() and parts[1].isdigit():
                    target_date = dep_dt.date()
                    if date_str:
                        try:
                            target_date = date_cls.fromisoformat(date_str)
                        except ValueError:
                            pass
                    dep_dt = datetime(
                        target_date.year,
                        target_date.month,
                        target_date.day,
                        int(parts[0]),
                        int(parts[1]),
                        int(parts[2]) if len(parts) == 3 and parts[2].isdigit() else 0,
                        tzinfo=ist,
                    )

        recs: list[RecommendedVenue] = []
        any_road_routes = False
        routed_count = 0
        effective_hour = min(23, hour + (1 if is_weekend_selected else 0))

        for place in raw_places:
            place_type, disc_cat = _map_geoapify_category(
                place["category"], place["name"], filter_mode=filter_mode
            )
            verified_now = datetime.now(timezone.utc)
            item_src = place.get("data_source") or "geoapify"
            src_url = (
                "https://www.openstreetmap.org/"
                if "openstreetmap" in item_src
                else "https://www.geoapify.com/"
            )
            source_ref = SourceReference(
                source_name=(
                    "OpenStreetMap Overpass Discovery"
                    if "openstreetmap" in item_src
                    else "Geoapify / Verified Tourism Location"
                ),
                source_type=SourceType.VERIFIED_MAP_LISTING,
                source_url=src_url,
                last_verified_at=verified_now,
            )
            dest_coords = Coordinates(
                latitude=place["latitude"],
                longitude=place["longitude"],
                is_verified=True,
                sources=[source_ref],
                last_verified_at=verified_now,
            )
            sched = place.get("opening_hours")
            oh_info = OpeningHoursInfo(
                schedule_text=sched if sched else None,
                verification_status=(
                    VerificationStatus.VERIFIED if sched else VerificationStatus.UNKNOWN
                ),
                sources=[source_ref] if sched else [],
                last_verified_at=verified_now if sched else None,
            )
            venue = Venue(
                id=place["id"],
                name=place["name"],
                place_type=place_type,
                discovery_categories=[disc_cat],
                geographical_area=place.get("state") or cleaned,
                description=place["description"] if len(place["description"]) >= 10 else f"{place['name']} in {place['location']}.",
                location=place["location"][:120],
                location_details=LocationDetails(
                    address=place.get("address"),
                    state=place.get("state"),
                ),
                coordinates=dest_coords,
                indoor_outdoor="outdoor",
                opening_hours=oh_info,
                operational_status=OperationalStatusInfo(),
                entry_charge=PriceInfo(
                    pricing_unit=PricingUnit.UNKNOWN,
                    verification_status=VerificationStatus.UNKNOWN,
                ),
                supports_standalone_visit=True,
                is_sample_data=False,
                verification_status=VerificationStatus.VERIFIED,
                data_source=item_src,
                sources=[source_ref],
                last_verified_at=verified_now,
            )

            dist_km: Optional[float] = None
            dist_type: Literal["road_routing", "straight_line_haversine", "unavailable"] = "unavailable"
            out_min: Optional[int] = None
            arr_dt: Optional[datetime] = None
            route_geom: Optional[list[list[float]]] = None
            route_prov: Optional[str] = None
            approx_km = place.get("dist_km")

            if resolved_user_origin is not None and routed_count < 12:
                routed_count += 1
                rt = loc_svc.get_route_distance_and_time(
                    origin=resolved_user_origin,
                    destination=dest_coords,
                )
                if rt.available and rt.distance_type == "road_routing" and rt.road_distance_km is not None:
                    any_road_routes = True
                    dist_km = rt.road_distance_km
                    dist_type = "road_routing"
                    out_min = rt.estimated_travel_time_minutes
                    if out_min is not None:
                        arr_dt = dep_dt + timedelta(minutes=out_min)
                    route_geom = rt.route_geometry
                    route_prov = rt.provider

            hrs_eval = evaluate_published_opening_hours(
                schedule_text=venue.opening_hours.schedule_text,
                expected_arrival_at_ist=arr_dt,
                verification_status=venue.opening_hours.verification_status,
            )

            warnings: list[str] = []
            if max_distance_km is not None and dist_km is not None and dist_km > max_distance_km:
                warnings.append("Outside selected radius.")
            if available_time_minutes is not None and out_min is not None and out_min * 2 > available_time_minutes:
                warnings.append("May exceed available time.")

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
                    match_score=84.0 if not warnings else 68.0,
                    distance_km=dist_km,
                    distance_type=dist_type,
                    approximate_proximity_km=approx_km,
                    outbound_distance_km=dist_km,
                    outbound_travel_minutes=out_min,
                    departure_time_ist=dep_dt if arr_dt else None,
                    expected_arrival_at_ist=arr_dt,
                    outbound_route_geometry=route_geom,
                    route_provider=route_prov,
                    travel_time_status="partial_only" if out_min is not None else "unavailable",
                    travel_time_is_estimate=bool(dist_type == "road_routing"),
                    published_hours_status=hrs_eval.status,
                    published_hours_warning=hrs_eval.warning,
                    published_hours_note=hrs_eval.note,
                    constraint_warnings=warnings,
                    suitability_reasons=[
                        f"Discovered in {place['location']} ({item_src})."
                    ],
                )
            )

        req_summary = VenueRecommendationRequest(
            location=origin_location.strip() if origin_location and origin_location.strip() else cleaned,
            coordinates=resolved_user_origin or origin_coords,
            available_time_minutes=available_time_minutes or 180,
            budget=Decimal("500.00"),
            group_size=2,
            max_distance_km=max_distance_km or 30.0,
            include_unknown_prices=True,
        )
        base_resp = VenueRecommendationResponse(
            request_summary=req_summary,
            weather_context=WeatherContext(),
            travel_time_data_available=any_road_routes,
            surprise_me_applied=False,
            total_matches=len(recs),
            recommendations=recs,
            origin_resolution_status=(
                user_origin_status if user_origin_status != "not_attempted" else "geocoded_locality"
            ),
            resolved_origin_coordinates=resolved_user_origin or origin_coords,
            origin_coordinates_source=user_origin_source,
            contains_sample_data=False,
            message=(
                f"Showing {len(recs)} attractions for '{cleaned}' across India"
                + (" with road route estimates (not live traffic)." if any_road_routes else ".")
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
