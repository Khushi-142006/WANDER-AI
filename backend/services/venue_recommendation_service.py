"""
Stage 8C Venue + Offering Recommendation Engine for WANDER-AI Feature 1.

Combines the Stage 8B Venue + Offering dataset with legacy-adapted records,
enforces transparent hard constraints (categories, location/distance, operational
closures, bidirectional travel time, exact Decimal budget, group capacity, weather,
tri-state facilities), prevents duplicate venue recommendations, separates optional
offerings from billed offerings, and applies deterministic rule-based scoring.
"""

from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import Decimal
import re
from typing import Callable, Literal, Optional
import unicodedata
from zoneinfo import ZoneInfo

from data.legacy_adapter import adapt_legacy_activities
from data.venue_loader import (
    VenueDataset,
    load_sample_venues_and_offerings,
    validate_venue_dataset,
)
from models.schemas import (
    Coordinates,
    DiscoveryCategory,
    ExcludedInterestMatch,
    Offering,
    PlaceType,
    RecommendedOffering,
    RecommendedVenue,
    Venue,
    VenueFacilityFilters,
    VenueRecommendationRequest,
    VenueRecommendationResponse,
    VerificationStatus,
    WeatherCondition,
    WeatherContext,
)
from services.location_service import DistanceResult, LocationService, OpenRouteServiceProvider
from services.opening_hours_service import evaluate_published_opening_hours
from services.pricing_service import (
    PriceEvaluation,
    build_evaluated_offering,
    evaluate_price_info,
    evaluate_visit_cost_breakdown,
)
from services.weather_service import WeatherService

# Transparent rule-based scoring weights (total = 100.0 points; NOT machine learning)
WEIGHT_INTERESTS = 30.0
WEIGHT_DISTANCE = 15.0
WEIGHT_WEATHER = 5.0
WEIGHT_TIME = 15.0
WEIGHT_BUDGET = 15.0
WEIGHT_OPENING_HOURS = 10.0
WEIGHT_CATEGORY = 5.0
WEIGHT_FACILITIES = 5.0
IST = ZoneInfo("Asia/Kolkata")

_EXPERIENCE_KEYWORDS: dict[str, set[str]] = {
    "calm": {
        "calm",
        "peaceful",
        "quiet",
        "serene",
        "scenic",
        "nature",
        "waterfall",
        "reservoir",
        "lakefront",
        "river",
        "forest",
        "wildlife",
        "temple",
        "heritage",
        "garden",
        "cafe",
    },
    "peaceful": {
        "calm",
        "peaceful",
        "quiet",
        "serene",
        "scenic",
        "nature",
        "waterfall",
        "reservoir",
        "lakefront",
        "river",
        "forest",
        "wildlife",
        "temple",
        "heritage",
    },
    "quiet": {"calm", "peaceful", "quiet", "serene", "scenic", "nature", "library", "cafe"},
    "adventure": {"adventure", "trekking", "karting", "riding", "racing", "esports", "caves"},
    "energetic": {"adventure", "karting", "racing", "gaming", "esports", "pool", "group_gaming"},
    "cultural": {"heritage", "history", "fort", "temple", "museum", "architecture", "culture"},
    "heritage": {"heritage", "history", "fort", "temple", "museum", "architecture"},
}

# Controlled domain aliases & safe singular/plural equivalences (never broad fuzzy guessing)
_CONTROLLED_INTEREST_ALIASES: dict[str, set[str]] = {
    "waterfall": {"waterfall", "waterfalls", "water fall", "water falls", "falls"},
    "waterfalls": {"waterfall", "waterfalls", "water fall", "water falls", "falls"},
    "water fall": {"waterfall", "waterfalls", "water fall", "water falls", "falls"},
    "water falls": {"waterfall", "waterfalls", "water fall", "water falls", "falls"},
    "falls": {"waterfall", "waterfalls", "water fall", "water falls", "falls"},
    "hidden waterfall": {"waterfall", "waterfalls", "water fall", "water falls", "falls", "hidden waterfalls"},
    "hidden waterfalls": {"waterfall", "waterfalls", "water fall", "water falls", "falls", "hidden waterfalls"},
    "monsoon waterfall": {"waterfall", "waterfalls", "water fall", "water falls", "falls", "monsoon waterfalls"},
    "monsoon waterfalls": {"waterfall", "waterfalls", "water fall", "water falls", "falls", "monsoon waterfalls"},
    "forest waterfall": {"waterfall", "waterfalls", "water fall", "water falls", "falls", "forest waterfalls"},
    "forest waterfalls": {"waterfall", "waterfalls", "water fall", "water falls", "falls", "forest waterfalls"},
    "nature and waterfalls": {"waterfall", "waterfalls", "water fall", "water falls", "falls", "nature"},
    "nature & waterfalls": {"waterfall", "waterfalls", "water fall", "water falls", "falls", "nature"},
    "nature waterfalls": {"waterfall", "waterfalls", "water fall", "water falls", "falls", "nature"},
    "fort": {"fort", "forts"},
    "forts": {"fort", "forts"},
    "temple": {"temple", "temples"},
    "temples": {"temple", "temples"},
    "cafe": {"cafe", "cafes", "coffee"},
    "cafes": {"cafe", "cafes", "coffee"},
    "coffee": {"cafe", "cafes", "coffee"},
    "dam": {"dam", "dams", "reservoir", "reservoirs"},
    "dams": {"dam", "dams", "reservoir", "reservoirs"},
    "reservoir": {"dam", "dams", "reservoir", "reservoirs"},
    "reservoirs": {"dam", "dams", "reservoir", "reservoirs"},
    "restaurant": {"restaurant", "restaurants", "dining", "food"},
    "restaurants": {"restaurant", "restaurants", "dining", "food"},
    "trek": {"trek", "treks", "trekking", "hike", "hiking"},
    "trekking": {"trek", "treks", "trekking", "hike", "hiking"},
    "hike": {"trek", "treks", "trekking", "hike", "hiking"},
    "hiking": {"trek", "treks", "trekking", "hike", "hiking"},
    "wildlife": {"wildlife", "sanctuary", "forest"},
    "sanctuary": {"wildlife", "sanctuary", "forest"},
    "game": {"game", "games", "gaming"},
    "games": {"game", "games", "gaming"},
    "gaming": {"game", "games", "gaming"},
    "lake": {"lake", "lakes", "lakefront"},
    "lakes": {"lake", "lakes", "lakefront"},
    "lakefront": {"lake", "lakes", "lakefront"},
}


def _normalize_interest_term(raw: str) -> str:
    """Fold accents, replace separators with spaces, lowercase, and collapse whitespace."""
    ascii_text = (
        unicodedata.normalize("NFKD", raw)
        .encode("ascii", "ignore")
        .decode("ascii")
    )
    cleaned = re.sub(r"[-_]+", " ", ascii_text.lower())
    return re.sub(r"\s+", " ", cleaned).strip()


def _expand_interest_variants(raw_term: str) -> set[str]:
    """Return controlled normalized variants and singular/plural aliases for a term."""
    norm = _normalize_interest_term(raw_term)
    if not norm:
        return set()
    variants = {norm}
    if norm in _CONTROLLED_INTEREST_ALIASES:
        variants |= _CONTROLLED_INTEREST_ALIASES[norm]
    # Safe regular plural <-> singular without corrupting words ending in ss/us/is
    if len(norm) > 4 and norm.endswith("s") and not norm.endswith(("ss", "us", "is")):
        singular = norm[:-1]
        variants.add(singular)
        if singular in _CONTROLLED_INTEREST_ALIASES:
            variants |= _CONTROLLED_INTEREST_ALIASES[singular]
    return variants


def _venue_searchable_interest_tokens(
    venue: Venue,
    offerings: list[Offering],
) -> set[str]:
    """Collect normalized interest terms from stored tags, alternate names, location, place_type, and name."""
    tokens: set[str] = set()
    for tag in venue.interest_tags:
        tokens |= _expand_interest_variants(tag)
    for alt in getattr(venue, "alternate_names", []) or []:
        tokens |= _expand_interest_variants(alt)
        for word in re.findall(r"[a-z0-9]+", _normalize_interest_term(alt)):
            if len(word) >= 3:
                tokens |= _expand_interest_variants(word)
    geo_area = getattr(venue, "geographical_area", None)
    if geo_area:
        for word in re.findall(r"[a-z0-9]+", _normalize_interest_term(geo_area)):
            if len(word) >= 3:
                tokens |= _expand_interest_variants(word)
    if venue.location_details is not None:
        for loc_field in (
            venue.location_details.locality,
            venue.location_details.taluk,
            venue.location_details.district,
            venue.location_details.state,
        ):
            if loc_field:
                for word in re.findall(r"[a-z0-9]+", _normalize_interest_term(loc_field)):
                    if len(word) >= 3:
                        tokens |= _expand_interest_variants(word)
    tokens |= _expand_interest_variants(venue.place_type.value)
    for name_word in re.findall(r"[a-z0-9]+", _normalize_interest_term(venue.name)):
        if len(name_word) >= 3:
            tokens |= _expand_interest_variants(name_word)
    for off in offerings:
        for tag in off.interest_tags:
            tokens |= _expand_interest_variants(tag)
    return tokens


# Controlled related-domain interest map (never broad guessing or unrelated categories)
_CONTROLLED_RELATED_INTEREST_MAP: dict[str, tuple[set[str], str]] = {
    "waterfall": (
        {"cascade", "cascades", "rapids", "gorge", "stream"},
        "Related waterfall/cascade natural feature",
    ),
    "nature": (
        {"waterfall", "dam", "reservoir", "lake", "lakefront", "river", "valley", "wildlife", "sanctuary", "garden", "park", "outdoor"},
        "Related outdoor scenic nature attraction",
    ),
    "dam": (
        {"reservoir", "lake", "lakefront", "river"},
        "Related river dam or reservoir waterbody",
    ),
    "reservoir": (
        {"dam", "lake", "lakefront", "river"},
        "Related reservoir or river waterbody",
    ),
    "lake": (
        {"dam", "reservoir", "lakefront", "river"},
        "Related lakeside or river waterbody",
    ),
    "wildlife": (
        {"forest", "sanctuary", "nature", "waterfall", "valley", "trek", "trekking"},
        "Related forest/wildlife nature spot",
    ),
    "heritage": (
        {"fort", "monument", "history", "museum", "architecture", "palace", "historical"},
        "Related heritage and historical site",
    ),
    "historical": (
        {"fort", "monument", "history", "heritage", "museum", "architecture", "palace"},
        "Related historical site or fort",
    ),
    "history": (
        {"fort", "monument", "heritage", "museum", "architecture", "palace", "historical"},
        "Related historical landmark",
    ),
    "fort": (
        {"heritage", "history", "historical", "monument", "palace", "architecture", "museum"},
        "Related historical architecture landmark",
    ),
    "temple": (
        {"spiritual", "pilgrimage", "mandir", "religious", "basadi", "culture"},
        "Related spiritual and religious destination",
    ),
    "cafe": (
        {"coffee", "dessert", "desserts", "bakery", "bistro", "tea", "beverages", "brunch", "snacks", "wifi"},
        "Related coffee and cafe hangout",
    ),
    "food": (
        {"restaurant", "dining", "cafe", "cuisine", "biryani", "meals", "snacks", "desserts"},
        "Related restaurant or food spot",
    ),
    "gaming": (
        {"esports", "arcade", "sim_racing", "console_gaming", "pc_gaming", "pool", "billiards", "board_games", "vr"},
        "Related indoor gaming/recreation activity",
    ),
    "adventure": (
        {"trek", "trekking", "hiking", "go_karting", "karting", "horse_riding", "riding", "zipline", "caves", "sim_racing"},
        "Related adventure or active experience",
    ),
}


_WATERFALL_ONLY_QUERY_TOKENS = {
    "waterfall",
    "waterfalls",
    "water fall",
    "water falls",
    "falls",
    "hidden waterfall",
    "hidden waterfalls",
    "monsoon waterfall",
    "monsoon waterfalls",
    "forest waterfall",
    "forest waterfalls",
}


_TEMPLE_ONLY_QUERY_TOKENS = {
    "temple",
    "temples",
    "religious",
    "religious place",
    "religious places",
    "temples & religious places",
    "pilgrimage",
    "mandir",
    "shrine",
    "basadi",
    "worship",
}

_HISTORICAL_ONLY_QUERY_TOKENS = {
    "fort",
    "forts",
    "palace",
    "palaces",
    "history",
    "historical",
    "historical place",
    "historical places",
    "heritage",
    "monument",
    "monuments",
    "archaeological",
}


def classify_canonical_category(venue: Venue) -> Literal[
    "waterfalls", "nature", "temples", "historical", "cafes", "gaming"
]:
    """
    Canonical category separation applied consistently across backend and frontend:
    - Waterfalls: ONLY actual waterfall venues (place_type == 'waterfall').
    - Nature & Scenic Places: viewpoints, hills, lakes, dams, gardens, sunset/sunrise points (never waterfalls).
    - Temples & Religious Places: temples and religious places (place_type == 'temple').
    - Historical Places: historical forts, palaces, heritage monuments (never temples).
    - Cafes & Restaurants: food & cafe venues.
    - Gaming & Entertainment: multi-experience & adventure entertainment venues.
    """
    if venue.place_type == PlaceType.WATERFALL:
        return "waterfalls"
    if venue.place_type == PlaceType.TEMPLE:
        return "temples"
    if venue.place_type == PlaceType.HERITAGE_SITE:
        return "historical"
    if venue.place_type in (PlaceType.CAFE, PlaceType.RESTAURANT):
        return "cafes"
    if venue.place_type in (PlaceType.MULTI_EXPERIENCE_VENUE, PlaceType.ADVENTURE_PARK):
        return "gaming"
    return "nature"


def _is_waterfall_query_term(raw_term: str) -> bool:
    norm = _normalize_interest_term(raw_term)
    if norm in _WATERFALL_ONLY_QUERY_TOKENS:
        return True
    return bool(re.search(r"\b(waterfall|waterfalls|water fall|water falls)\b", norm))


def _is_temple_query_term(raw_term: str) -> bool:
    norm = _normalize_interest_term(raw_term)
    if norm in _TEMPLE_ONLY_QUERY_TOKENS:
        return True
    return bool(re.search(r"\b(temple|temples|religious|pilgrimage|mandir|shrine|basadi)\b", norm))


def _is_historical_query_term(raw_term: str) -> bool:
    norm = _normalize_interest_term(raw_term)
    if norm in _HISTORICAL_ONLY_QUERY_TOKENS:
        return True
    return bool(re.search(r"\b(fort|forts|palace|history|historical|monument|monuments)\b", norm))


def _find_related_interest_matches(
    venue: Venue,
    offerings: list[Offering],
    requested_interests: list[str],
) -> tuple[list[str], Optional[str]]:
    """
    Find controlled domain-related traits when direct interest match is absent.
    Never links unrelated categories (e.g., waterfalls never pull viewpoints; temples & forts stay strictly separated).
    """
    if not requested_interests:
        return [], None
    searchable = _venue_searchable_interest_tokens(venue, offerings)
    matched_related_tokens: list[str] = []
    reasons: list[str] = []

    for req_term in requested_interests:
        if _is_waterfall_query_term(req_term) and venue.place_type != PlaceType.WATERFALL:
            continue
        if _is_temple_query_term(req_term) and venue.place_type != PlaceType.TEMPLE:
            continue
        if _is_historical_query_term(req_term) and venue.place_type != PlaceType.HERITAGE_SITE:
            continue
        variants = _expand_interest_variants(req_term)
        for key, (related_tokens, label) in _CONTROLLED_RELATED_INTEREST_MAP.items():
            if key == "waterfall" and venue.place_type != PlaceType.WATERFALL:
                continue
            if key == "temple" and venue.place_type != PlaceType.TEMPLE:
                continue
            if key in ("fort", "historical", "history", "heritage") and venue.place_type != PlaceType.HERITAGE_SITE:
                continue
            if key in variants:
                overlap = sorted(related_tokens & searchable)
                if overlap:
                    for tok in overlap:
                        if tok not in matched_related_tokens:
                            matched_related_tokens.append(tok)
                    if label not in reasons:
                        reasons.append(f"{label} for '{req_term}' ({', '.join(overlap[:3])})")

    if not matched_related_tokens:
        return [], None
    return matched_related_tokens, "; ".join(reasons)


def _match_requested_interests(
    venue: Venue,
    offerings: list[Offering],
    requested_interests: list[str],
) -> list[str]:
    """Return user interest terms that directly match stored venue/offering traits."""
    if not requested_interests:
        return []
    searchable = _venue_searchable_interest_tokens(venue, offerings)
    matched: list[str] = []
    for req_term in requested_interests:
        # Strict category barriers: waterfalls != viewpoints; temples != historical forts
        if _is_waterfall_query_term(req_term) and venue.place_type != PlaceType.WATERFALL:
            continue
        if _is_temple_query_term(req_term) and venue.place_type != PlaceType.TEMPLE:
            continue
        if _is_historical_query_term(req_term) and venue.place_type != PlaceType.HERITAGE_SITE:
            continue
        if _expand_interest_variants(req_term) & searchable:
            matched.append(req_term)
    return matched


class UnknownOfferingSelectionError(ValueError):
    """Raised when request.selected_offering_ids contains nonexistent offering IDs."""


def load_combined_sample_venue_dataset() -> VenueDataset:
    """
    Merge sample_venues_offerings.json (6 venues, 7 offerings) with
    adapt_legacy_activities() (9 venues, 7 offerings) and validate integrity.
    """
    native_dataset = load_sample_venues_and_offerings()
    legacy_dataset = adapt_legacy_activities()
    return validate_venue_dataset(
        venues=[*native_dataset.venues, *legacy_dataset.venues],
        offerings=[*native_dataset.offerings, *legacy_dataset.offerings],
    )


@dataclass
class _BidirectionalLocationEval:
    fits_constraints: bool
    distance_km: Optional[float]
    distance_type: Literal["straight_line_haversine", "road_routing", "unavailable"]
    approximate_proximity_km: Optional[float]
    travel_time_status: Literal["route_estimates_available", "partial_only", "unavailable"]
    time_fit_status: Literal[
        "travel_fit_user_controlled_stay",
        "confirmed_complete_outing",
        "conditional_activity_only",
    ]
    round_trip_travel_minutes: Optional[int]
    outbound_travel_minutes: Optional[int]
    return_travel_minutes: Optional[int]
    outbound_distance_km: Optional[float]
    return_distance_km: Optional[float]
    total_round_trip_distance_km: Optional[float]
    remaining_available_time_minutes: Optional[int]
    total_outing_minutes: Optional[int]
    departure_time_ist: Optional[datetime]
    expected_arrival_at_ist: Optional[datetime]
    expected_return_at_ist: Optional[datetime]
    route_provider: Optional[str]
    travel_mode: Optional[str]
    travel_time_is_estimate: bool
    score: float
    reason: str
    outbound_route_geometry: Optional[list[list[float]]] = None


class VenueRecommendationService:
    """Rule-based Venue + Offering context recommendation engine."""

    def __init__(
        self,
        dataset: Optional[VenueDataset] = None,
        weather_service: Optional[WeatherService] = None,
        location_service: Optional[LocationService] = None,
        now_provider: Optional[Callable[[], datetime]] = None,
        parallelize_routing: Optional[bool] = None,
    ) -> None:
        self._dataset = dataset
        self.weather_service = weather_service or WeatherService()
        self.location_service = location_service or LocationService()
        self.now_provider = now_provider or (lambda: datetime.now(IST))
        self._parallelize_routing = parallelize_routing

    def _should_parallelize_routing(self) -> bool:
        """
        Return True only when pooled production OpenRouteService routing is active.

        Injected non-thread-safe test clients (_http_client) and custom test stub
        providers always execute sequentially unless explicitly overridden.
        """
        if self._parallelize_routing is not None:
            return self._parallelize_routing
        provider = self.location_service.routing_provider
        if not isinstance(provider, OpenRouteServiceProvider):
            return False
        if getattr(provider, "_http_client", None) is not None:
            return False
        return bool(self.location_service.config.has_maps_config)

    def _prefetch_routes_for_candidates(
        self,
        candidates: list[Venue],
        request: VenueRecommendationRequest,
    ) -> dict[str, tuple[DistanceResult, DistanceResult]]:
        """
        Concurrently fetch outbound and return ORS legs using a single bounded pool
        (max_workers=4), safely degrading any unexpected future error to unavailable.
        """
        if not candidates or request.coordinates is None or not request.coordinates.is_verified:
            return {}

        tasks: list[tuple[str, str, Coordinates, Coordinates]] = []
        for venue in candidates:
            if venue.coordinates is None or not venue.coordinates.is_verified:
                continue
            straight = self.location_service.calculate_straight_line_distance(
                origin=request.coordinates,
                destination=venue.coordinates,
            )
            if (
                straight.available
                and straight.straight_line_distance_km is not None
                and straight.straight_line_distance_km > request.max_distance_km
            ):
                continue
            tasks.append((venue.id, "outbound", request.coordinates, venue.coordinates))
            tasks.append((venue.id, "return", venue.coordinates, request.coordinates))

        if not tasks:
            return {}

        def _fallback_error_result() -> DistanceResult:
            return DistanceResult(
                available=False,
                distance_type="unavailable",
                straight_line_distance_km=None,
                road_distance_km=None,
                estimated_travel_time_minutes=None,
                is_live_maps_data=False,
                provider=self.location_service.config.effective_maps_provider,
                message="Routing lookup failed unexpectedly; road distance and travel time unavailable.",
            )

        leg_results: dict[tuple[str, str], DistanceResult] = {}
        with ThreadPoolExecutor(max_workers=4) as executor:
            future_map = {
                executor.submit(
                    self.location_service.get_route_distance_and_time,
                    origin=src,
                    destination=dst,
                ): (venue_id, leg_name)
                for venue_id, leg_name, src, dst in tasks
            }
            for future, key in future_map.items():
                try:
                    leg_results[key] = future.result()
                except Exception:
                    leg_results[key] = _fallback_error_result()

        paired: dict[str, tuple[DistanceResult, DistanceResult]] = {}
        for venue in candidates:
            out_res = leg_results.get((venue.id, "outbound"))
            ret_res = leg_results.get((venue.id, "return"))
            if out_res is not None and ret_res is not None:
                paired[venue.id] = (out_res, ret_res)
        return paired

    @staticmethod
    def _parse_ist_datetime(raw: str) -> datetime:
        """Parse an ISO-8601 datetime string and normalize it to Asia/Kolkata."""
        parsed = datetime.fromisoformat(raw)
        if parsed.tzinfo is None:
            return parsed.replace(tzinfo=IST)
        return parsed.astimezone(IST)

    def _resolve_departure_context(
        self, request: VenueRecommendationRequest
    ) -> tuple[datetime, Optional[datetime]]:
        """Resolve departure clock time and optional planned return departure in Asia/Kolkata."""
        if not request.departure_time or request.departure_time.lower() == "now":
            current = self.now_provider()
            dep_dt = (
                current.replace(tzinfo=IST)
                if current.tzinfo is None
                else current.astimezone(IST)
            )
        else:
            dep_dt = self._parse_ist_datetime(request.departure_time)

        planned_ret_dt = (
            self._parse_ist_datetime(request.planned_return_departure_time)
            if request.planned_return_departure_time
            else None
        )
        return dep_dt, planned_ret_dt

    @staticmethod
    def _score_interests_and_experience(
        venue: Venue,
        billed_offerings: list[RecommendedOffering],
        request: VenueRecommendationRequest,
    ) -> tuple[
        float,
        str,
        list[str],
        Literal["direct_match", "related_match", "general_fallback", "no_preferences_neutral"],
        Optional[str],
    ]:
        """Score explicit interests, controlled related matches, and optional experience preference."""
        raw_billed = [item.offering for item in billed_offerings]
        combined_tags = set(venue.interest_tags)
        text_corpus_parts = [venue.description.lower(), venue.place_type.value.lower()]
        for off in raw_billed:
            combined_tags |= set(off.interest_tags)
            text_corpus_parts.append(off.description.lower())
        corpus_tokens = set(re.findall(r"[a-z0-9_]+", " ".join(text_corpus_parts))) | combined_tags

        matched_interests = _match_requested_interests(venue, raw_billed, request.interests)
        related_tokens: list[str] = []
        related_reason: Optional[str] = None
        if request.interests and not matched_interests:
            related_tokens, related_reason = _find_related_interest_matches(
                venue, raw_billed, request.interests
            )

        match_type: Literal[
            "direct_match", "related_match", "general_fallback", "no_preferences_neutral"
        ]
        if not request.interests:
            match_type = "no_preferences_neutral"
        elif matched_interests:
            match_type = "direct_match"
        elif related_tokens:
            match_type = "related_match"
        else:
            match_type = "general_fallback"

        exp_pref = request.experience_preference

        if not exp_pref:
            if not request.interests:
                return (
                    round(WEIGHT_INTERESTS / 2.0, 2),
                    "No specific interests or experience preferences provided; neutral baseline applied (15.0/30).",
                    [],
                    match_type,
                    None,
                )
            if matched_interests:
                pts = round((len(matched_interests) / len(request.interests)) * WEIGHT_INTERESTS, 2)
                return (
                    pts,
                    f"Direct interest match ({pts}/30): {', '.join(matched_interests)}.",
                    matched_interests,
                    match_type,
                    None,
                )
            if related_tokens:
                pts = round(min(14.0, 10.0 + len(related_tokens) * 1.25), 2)
                return (
                    pts,
                    f"Related interest match ({pts}/30): {related_reason}.",
                    related_tokens[:4],
                    match_type,
                    related_reason,
                )
            return (
                0.0,
                "General fallback recommendation (no direct or related interest overlap; 0.0/30).",
                [],
                match_type,
                None,
            )

        raw_tokens = [
            tok
            for tok in re.findall(r"[a-z0-9_]+", exp_pref.lower())
            if tok not in {"and", "or", "with", "the", "for", "a", "an", "to"}
        ]
        exp_candidates: set[str] = set(raw_tokens)
        for tok in raw_tokens:
            exp_candidates |= _EXPERIENCE_KEYWORDS.get(tok, set())
        exp_matched = sorted(exp_candidates & corpus_tokens)

        if not request.interests:
            base_pts = 15.0
            exp_pts = 7.5 if exp_matched else 0.0
            total_pts = round(min(WEIGHT_INTERESTS, base_pts + exp_pts), 2)
            exp_note = (
                f"Matches experience preference '{exp_pref}' via stored traits ({', '.join(exp_matched[:4])})"
                if exp_matched
                else f"Experience preference '{exp_pref}' had no direct stored-trait match"
            )
            return (
                total_pts,
                f"Neutral interest baseline (15.0/30); {exp_note} ({total_pts}/30).",
                [],
                match_type,
                None,
            )

        if matched_interests:
            interest_share = (len(matched_interests) / len(request.interests)) * 22.5
            exp_share = 7.5 if exp_matched else 0.0
            total_pts = round(min(WEIGHT_INTERESTS, interest_share + exp_share), 2)
            interest_note = f"direct interest match: {', '.join(matched_interests)}"
            ret_matched = matched_interests
        elif related_tokens:
            related_base = min(14.0, 10.0 + len(related_tokens) * 1.25)
            exp_share = 3.0 if exp_matched else 0.0
            total_pts = round(min(17.0, related_base + exp_share), 2)
            interest_note = f"related interest match ({related_reason})"
            ret_matched = related_tokens[:4]
        else:
            total_pts = 5.0 if exp_matched else 0.0
            interest_note = "general fallback (no direct or related interest overlap)"
            ret_matched = []

        exp_note = (
            f"experience '{exp_pref}' matched ({', '.join(exp_matched[:4])})"
            if exp_matched
            else f"no direct match for experience '{exp_pref}'"
        )
        return (
            total_pts,
            f"Matched {interest_note}; {exp_note} ({total_pts}/30).",
            ret_matched,
            match_type,
            related_reason,
        )

    def _get_dataset(self) -> VenueDataset:
        """Return injected dataset (for testing) or combined validated sample dataset."""
        if self._dataset is not None:
            return self._dataset
        return load_combined_sample_venue_dataset()

    def _resolve_weather_context(
        self, request: VenueRecommendationRequest
    ) -> WeatherContext:
        """Use Stage 4 WeatherService first, then optional user input, else unavailable."""
        live_result = self.weather_service.get_current_weather(
            coordinates=request.coordinates,
            location_name=request.location,
        )
        if live_result.available and live_result.condition is not None:
            return WeatherContext(
                available=True,
                status="live",
                condition=live_result.condition,
                is_live_data=True,
                source="live_api",
                note=live_result.message,
            )

        if request.weather_condition is not None:
            return WeatherContext(
                available=True,
                status="user_supplied",
                condition=request.weather_condition,
                is_live_data=False,
                source="user_input",
                note=(
                    f"Using user-supplied weather condition ('{request.weather_condition.value}'). "
                    f"Live weather service status: {live_result.message}"
                ),
            )

        return WeatherContext(
            available=False,
            status="unavailable",
            condition=None,
            is_live_data=False,
            source="unavailable",
            note=live_result.message,
        )

    @staticmethod
    def _is_weather_suitable(venue: Venue, weather_ctx: WeatherContext) -> bool:
        """Check weather suitability; unknown venue suitability is never treated as suitable."""
        if not venue.weather_suitability:
            return False
        if not weather_ctx.available or weather_ctx.condition is None:
            return True
        if weather_ctx.condition == WeatherCondition.ANY:
            return True
        return (
            WeatherCondition.ANY in venue.weather_suitability
            or weather_ctx.condition in venue.weather_suitability
        )

    @staticmethod
    def _matches_facility_filters(
        venue: Venue, filters: VenueFacilityFilters
    ) -> tuple[bool, float, str]:
        """
        Enforce tri-state facility filters.

        Unknown facility status (available=None) never satisfies a True or False filter.
        """
        requested = [
            ("pet_friendly", filters.pet_friendly, venue.facilities.pet_friendly),
            (
                "wheelchair_accessible",
                filters.wheelchair_accessible,
                venue.facilities.wheelchair_accessible,
            ),
            (
                "parking_available",
                filters.parking_available,
                venue.facilities.parking_available,
            ),
            ("wifi_available", filters.wifi_available, venue.facilities.wifi_available),
            (
                "outdoor_seating",
                filters.outdoor_seating,
                venue.facilities.outdoor_seating,
            ),
        ]
        active = [(name, want, status) for name, want, status in requested if want is not None]
        if not active:
            return True, 0.0, "No specific facility filters requested (0.0/5)."

        matched_labels: list[str] = []
        for name, want, status in active:
            if status.available is None or status.available != want:
                return False, 0.0, f"Excluded: facility filter '{name}={want}' not satisfied."
            matched_labels.append(f"{name}={want}")

        return True, WEIGHT_FACILITIES, f"Matches requested facilities: {', '.join(matched_labels)}."

    def _evaluate_location_and_time(
        self,
        venue: Venue,
        duration_minutes: Optional[int],
        request: VenueRecommendationRequest,
        departure_dt: datetime,
        planned_return_dt: Optional[datetime],
        prefetched_routes: Optional[tuple[DistanceResult, DistanceResult]] = None,
    ) -> _BidirectionalLocationEval:
        """
        Evaluate road distance, outbound/return ORS travel estimates, remaining exploration
        time, and Asia/Kolkata clock estimates without inventing visit durations or ETAs.

        Decision 1: When routing is configured and fails, mark road distance and travel time
        as unavailable; straight-line Haversine is stored only as approximate_proximity_km.
        Decision 2: travel_time_status distinguishes 'route_estimates_available' (both legs),
        'partial_only' (one leg), and 'unavailable' (neither leg).
        """
        if (
            request.coordinates is not None
            and request.coordinates.is_verified
            and (venue.coordinates is None or not venue.coordinates.is_verified)
        ):
            return _BidirectionalLocationEval(
                fits_constraints=False,
                distance_km=None,
                distance_type="unavailable",
                approximate_proximity_km=None,
                travel_time_status="unavailable",
                time_fit_status="conditional_activity_only",
                round_trip_travel_minutes=None,
                outbound_travel_minutes=None,
                return_travel_minutes=None,
                outbound_distance_km=None,
                return_distance_km=None,
                total_round_trip_distance_km=None,
                remaining_available_time_minutes=None,
                total_outing_minutes=None,
                departure_time_ist=departure_dt,
                expected_arrival_at_ist=None,
                expected_return_at_ist=None,
                route_provider=None,
                travel_mode=None,
                travel_time_is_estimate=False,
                score=0.0,
                reason=(
                    "Excluded: venue coordinates are missing or unverified and cannot "
                    "satisfy the supplied maximum-distance constraint."
                ),
            )

        maps_configured = bool(
            self.location_service.config.has_maps_config
            or self.location_service.routing_provider is not None
        )
        straight = self.location_service.calculate_straight_line_distance(
            origin=request.coordinates,
            destination=venue.coordinates,
        )
        approx_km: Optional[float] = (
            straight.straight_line_distance_km
            if straight.available and straight.straight_line_distance_km is not None
            else None
        )

        # Stage 1 safe pre-filter: when verified origin and venue coordinates exist,
        # if straight-line Haversine distance already exceeds max_distance_km, exclude
        # before invoking ORS (never labeling Haversine as road distance).
        if approx_km is not None and approx_km > request.max_distance_km:
            dist_km_pre = None if maps_configured else approx_km
            dist_type_pre: Literal["straight_line_haversine", "road_routing", "unavailable"] = (
                "unavailable" if maps_configured else "straight_line_haversine"
            )
            return _BidirectionalLocationEval(
                fits_constraints=False,
                distance_km=dist_km_pre,
                distance_type=dist_type_pre,
                approximate_proximity_km=approx_km,
                travel_time_status="unavailable",
                time_fit_status="conditional_activity_only",
                round_trip_travel_minutes=None,
                outbound_travel_minutes=None,
                return_travel_minutes=None,
                outbound_distance_km=None,
                return_distance_km=None,
                total_round_trip_distance_km=None,
                remaining_available_time_minutes=None,
                total_outing_minutes=None,
                departure_time_ist=departure_dt,
                expected_arrival_at_ist=None,
                expected_return_at_ist=None,
                route_provider=None,
                travel_mode=None,
                travel_time_is_estimate=False,
                score=0.0,
                reason=(
                    f"Excluded: approximate straight-line proximity ({approx_km} km) "
                    "exceeds max_distance_km."
                ),
            )

        if prefetched_routes is not None:
            outbound, return_leg = prefetched_routes
        else:
            outbound = self.location_service.get_route_distance_and_time(
                origin=request.coordinates,
                destination=venue.coordinates,
            )
            return_leg = self.location_service.get_route_distance_and_time(
                origin=venue.coordinates,
                destination=request.coordinates,
            )

        outbound_has_road = (
            outbound.available and outbound.road_distance_km is not None
        )
        return_has_road = (
            return_leg.available and return_leg.road_distance_km is not None
        )
        outbound_live = (
            outbound_has_road
            and outbound.is_live_maps_data is True
            and outbound.estimated_travel_time_minutes is not None
        )
        return_live = (
            return_has_road
            and return_leg.is_live_maps_data is True
            and return_leg.estimated_travel_time_minutes is not None
        )

        outbound_dist = outbound.road_distance_km if outbound_has_road else None
        return_dist = return_leg.road_distance_km if return_has_road else None
        total_round_trip_dist = (
            round(outbound_dist + return_dist, 2)
            if (outbound_dist is not None and return_dist is not None)
            else None
        )
        outbound_min = (
            outbound.estimated_travel_time_minutes if outbound_live else None
        )
        return_min = (
            return_leg.estimated_travel_time_minutes if return_live else None
        )
        route_provider = (
            (outbound.provider if outbound_live else None)
            or (return_leg.provider if return_live else None)
            or (outbound.provider if outbound_has_road else None)
            or (return_leg.provider if return_has_road else None)
        )
        travel_mode = (
            (outbound.travel_mode if outbound_live else None)
            or (return_leg.travel_mode if return_live else None)
        )
        travel_time_is_estimate = bool(outbound_live or return_live)

        if outbound_live and return_live:
            travel_time_status: Literal[
                "route_estimates_available", "partial_only", "unavailable"
            ] = "route_estimates_available"
        elif outbound_live or return_live:
            travel_time_status = "partial_only"
        else:
            travel_time_status = "unavailable"

        # 1. Resolve distance_km/distance_type cleanly without disguising Haversine as road routing
        distance_km: Optional[float]
        distance_type: Literal["straight_line_haversine", "road_routing", "unavailable"]
        if outbound_has_road:
            distance_km = outbound.road_distance_km
            distance_type = "road_routing"
        elif return_has_road:
            distance_km = return_leg.road_distance_km
            distance_type = "road_routing"
        elif maps_configured:
            # Decision 1: Configured routing failed -> road distance & ETA strictly unavailable
            distance_km = None
            distance_type = "unavailable"
        elif approx_km is not None:
            distance_km = approx_km
            distance_type = "straight_line_haversine"
        else:
            distance_km = None
            distance_type = "unavailable"

        expected_arrival_dt = (
            departure_dt + timedelta(minutes=outbound_min)
            if outbound_min is not None
            else None
        )
        # Never invent a return clock time unless user supplied planned_return_departure_time or planned_stay_minutes
        expected_return_dt: Optional[datetime] = None
        if return_min is not None:
            if planned_return_dt is not None:
                expected_return_dt = planned_return_dt + timedelta(minutes=return_min)
            elif request.planned_stay_minutes is not None and expected_arrival_dt is not None:
                expected_return_dt = expected_arrival_dt + timedelta(
                    minutes=request.planned_stay_minutes + return_min
                )

        # 2. Enforce max_distance_km (road distance first; approximate proximity only if road failed/unconfigured)
        radius_check_km = distance_km if distance_km is not None else approx_km
        if radius_check_km is not None and radius_check_km > request.max_distance_km:
            dist_desc = (
                f"{distance_type} distance ({radius_check_km} km)"
                if distance_km is not None
                else f"approximate straight-line proximity ({radius_check_km} km)"
            )
            return _BidirectionalLocationEval(
                fits_constraints=False,
                distance_km=distance_km,
                distance_type=distance_type,
                approximate_proximity_km=approx_km,
                travel_time_status=travel_time_status,
                time_fit_status="conditional_activity_only",
                round_trip_travel_minutes=None,
                outbound_travel_minutes=outbound_min,
                return_travel_minutes=return_min,
                outbound_distance_km=outbound_dist,
                return_distance_km=return_dist,
                total_round_trip_distance_km=total_round_trip_dist,
                remaining_available_time_minutes=None,
                total_outing_minutes=None,
                departure_time_ist=departure_dt,
                expected_arrival_at_ist=expected_arrival_dt,
                expected_return_at_ist=expected_return_dt,
                route_provider=route_provider,
                travel_mode=travel_mode,
                travel_time_is_estimate=travel_time_is_estimate,
                score=0.0,
                reason=f"Excluded: {dist_desc} exceeds max_distance_km.",
            )

        # Effective stay duration comes ONLY from user-supplied planned_stay_minutes or selected offering/venue duration
        effective_stay_minutes = (
            request.planned_stay_minutes
            if request.planned_stay_minutes is not None
            else duration_minutes
        )
        if (
            effective_stay_minutes is not None
            and effective_stay_minutes > request.available_time_minutes
        ):
            return _BidirectionalLocationEval(
                fits_constraints=False,
                distance_km=distance_km,
                distance_type=distance_type,
                approximate_proximity_km=approx_km,
                travel_time_status=travel_time_status,
                time_fit_status="conditional_activity_only",
                round_trip_travel_minutes=None,
                outbound_travel_minutes=outbound_min,
                return_travel_minutes=return_min,
                outbound_distance_km=outbound_dist,
                return_distance_km=return_dist,
                total_round_trip_distance_km=total_round_trip_dist,
                remaining_available_time_minutes=None,
                total_outing_minutes=None,
                departure_time_ist=departure_dt,
                expected_arrival_at_ist=expected_arrival_dt,
                expected_return_at_ist=expected_return_dt,
                route_provider=route_provider,
                travel_mode=travel_mode,
                travel_time_is_estimate=travel_time_is_estimate,
                score=0.0,
                reason="Excluded: visit/planned stay duration alone exceeds available_time_minutes.",
            )

        # 3. Evaluate round-trip ORS route estimates when BOTH legs succeeded
        if travel_time_status == "route_estimates_available":
            assert outbound_min is not None
            assert return_min is not None
            assert distance_km is not None

            round_trip = outbound_min + return_min
            if round_trip > request.available_time_minutes:
                return _BidirectionalLocationEval(
                    fits_constraints=False,
                    distance_km=distance_km,
                    distance_type="road_routing",
                    approximate_proximity_km=approx_km,
                    travel_time_status="route_estimates_available",
                    time_fit_status="conditional_activity_only",
                    round_trip_travel_minutes=round_trip,
                    outbound_travel_minutes=outbound_min,
                    return_travel_minutes=return_min,
                    outbound_distance_km=outbound_dist,
                    return_distance_km=return_dist,
                    total_round_trip_distance_km=total_round_trip_dist,
                    remaining_available_time_minutes=0,
                    total_outing_minutes=None,
                    departure_time_ist=departure_dt,
                    expected_arrival_at_ist=expected_arrival_dt,
                    expected_return_at_ist=expected_return_dt,
                    route_provider=route_provider,
                    travel_mode=travel_mode,
                    travel_time_is_estimate=True,
                    score=0.0,
                    reason=(
                        f"Excluded: round-trip road travel estimate ({round_trip} min) "
                        f"exceeds available_time_minutes ({request.available_time_minutes} min)."
                    ),
                )

            remaining_minutes = request.available_time_minutes - round_trip
            proximity_ratio = max(0.0, 1.0 - (distance_km / max(request.max_distance_km, 0.1)))
            dist_score = round(max(2.0, WEIGHT_DISTANCE * proximity_ratio), 2)
            provider_note = f" via {route_provider}" if route_provider else ""
            mode_note = f" ({travel_mode})" if travel_mode else ""
            round_trip_dist_note = (
                f" ({total_round_trip_dist} km round-trip)"
                if total_round_trip_dist is not None
                else ""
            )

            if effective_stay_minutes is not None:
                total_outing = effective_stay_minutes + round_trip
                if total_outing > request.available_time_minutes:
                    return _BidirectionalLocationEval(
                        fits_constraints=False,
                        distance_km=distance_km,
                        distance_type="road_routing",
                        approximate_proximity_km=approx_km,
                        travel_time_status="route_estimates_available",
                        time_fit_status="confirmed_complete_outing",
                        round_trip_travel_minutes=round_trip,
                        outbound_travel_minutes=outbound_min,
                        return_travel_minutes=return_min,
                        outbound_distance_km=outbound_dist,
                        return_distance_km=return_dist,
                        total_round_trip_distance_km=total_round_trip_dist,
                        remaining_available_time_minutes=remaining_minutes,
                        total_outing_minutes=total_outing,
                        departure_time_ist=departure_dt,
                        expected_arrival_at_ist=expected_arrival_dt,
                        expected_return_at_ist=expected_return_dt,
                        route_provider=route_provider,
                        travel_mode=travel_mode,
                        travel_time_is_estimate=True,
                        score=0.0,
                        reason="Excluded: outbound + activity/planned stay + return travel exceeds available time.",
                    )

                return _BidirectionalLocationEval(
                    fits_constraints=True,
                    distance_km=distance_km,
                    distance_type="road_routing",
                    approximate_proximity_km=approx_km,
                    travel_time_status="route_estimates_available",
                    time_fit_status="confirmed_complete_outing",
                    round_trip_travel_minutes=round_trip,
                    outbound_travel_minutes=outbound_min,
                    return_travel_minutes=return_min,
                    outbound_distance_km=outbound_dist,
                    return_distance_km=return_dist,
                    total_round_trip_distance_km=total_round_trip_dist,
                    remaining_available_time_minutes=remaining_minutes,
                    total_outing_minutes=total_outing,
                    departure_time_ist=departure_dt,
                    expected_arrival_at_ist=expected_arrival_dt,
                    expected_return_at_ist=expected_return_dt,
                    route_provider=route_provider,
                    travel_mode=travel_mode,
                    travel_time_is_estimate=True,
                    score=dist_score,
                    reason=(
                        f"Estimated complete outing ({total_outing} min = {outbound_min} min outbound + "
                        f"{effective_stay_minutes} min stay + {return_min} min return) "
                        f"at {distance_km} km road distance{round_trip_dist_note}{provider_note}{mode_note} "
                        "(route-based estimate, not live traffic)."
                    ),
                    outbound_route_geometry=outbound.route_geometry if outbound_has_road else None,
                )

            # User-controlled stay duration: travel fits, total_outing_minutes stays None
            return _BidirectionalLocationEval(
                fits_constraints=True,
                distance_km=distance_km,
                distance_type="road_routing",
                approximate_proximity_km=approx_km,
                travel_time_status="route_estimates_available",
                time_fit_status="travel_fit_user_controlled_stay",
                round_trip_travel_minutes=round_trip,
                outbound_travel_minutes=outbound_min,
                return_travel_minutes=return_min,
                outbound_distance_km=outbound_dist,
                return_distance_km=return_dist,
                total_round_trip_distance_km=total_round_trip_dist,
                remaining_available_time_minutes=remaining_minutes,
                total_outing_minutes=None,
                departure_time_ist=departure_dt,
                expected_arrival_at_ist=expected_arrival_dt,
                expected_return_at_ist=expected_return_dt,
                route_provider=route_provider,
                travel_mode=travel_mode,
                travel_time_is_estimate=True,
                score=dist_score,
                reason=(
                    f"Road travel estimates available{provider_note}{mode_note}: "
                    f"{outbound_min} min outbound + {return_min} min return = {round_trip} min round-trip"
                    f"{round_trip_dist_note} (route estimate, not live traffic). "
                    f"Remaining time for your own exploration: {remaining_minutes} min "
                    "(stay duration is user-controlled)."
                ),
                outbound_route_geometry=outbound.route_geometry if outbound_has_road else None,
            )

        # 4. Partial or unavailable route estimates fallback
        if distance_km is not None:
            proximity_ratio = max(0.0, 1.0 - (distance_km / max(request.max_distance_km, 0.1)))
            max_dist_pts = WEIGHT_DISTANCE if distance_type == "road_routing" else 10.0
            dist_score = round(max(2.0, max_dist_pts * proximity_ratio), 2)
            if travel_time_status == "partial_only":
                reason_text = (
                    f"Partial route estimate only ({distance_km} km): only one leg returned a road ETA; "
                    "round-trip travel time is unavailable."
                )
            elif distance_type == "straight_line_haversine":
                reason_text = (
                    f"Approximate straight-line proximity is {distance_km} km (not a road route or ETA); "
                    "routing service is unconfigured."
                )
            else:
                reason_text = (
                    f"Road distance is {distance_km} km, but live road travel ETA estimates are unavailable."
                )
            return _BidirectionalLocationEval(
                fits_constraints=True,
                distance_km=distance_km,
                distance_type=distance_type,
                approximate_proximity_km=approx_km,
                travel_time_status=travel_time_status,
                time_fit_status="conditional_activity_only",
                round_trip_travel_minutes=None,
                outbound_travel_minutes=outbound_min,
                return_travel_minutes=return_min,
                outbound_distance_km=outbound_dist,
                return_distance_km=return_dist,
                total_round_trip_distance_km=total_round_trip_dist,
                remaining_available_time_minutes=None,
                total_outing_minutes=None,
                departure_time_ist=departure_dt,
                expected_arrival_at_ist=expected_arrival_dt,
                expected_return_at_ist=expected_return_dt,
                route_provider=route_provider,
                travel_mode=travel_mode,
                travel_time_is_estimate=travel_time_is_estimate,
                score=dist_score,
                reason=reason_text,
                outbound_route_geometry=outbound.route_geometry if outbound_has_road else None,
            )

        if maps_configured and approx_km is not None:
            reason_text = (
                "Road distance and travel ETA estimates are unavailable (routing request failed); "
                f"approximate straight-line proximity is ~{approx_km} km (not a road route or ETA)."
            )
        else:
            reason_text = (
                "Geographic distance could not be verified and max_distance_km radius filtering "
                "could not be performed without verified origin coordinates (no distance points awarded); "
                "road travel ETA estimates are unavailable."
            )
        return _BidirectionalLocationEval(
            fits_constraints=True,
            distance_km=None,
            distance_type="unavailable",
            approximate_proximity_km=approx_km,
            travel_time_status="unavailable",
            time_fit_status="conditional_activity_only",
            round_trip_travel_minutes=None,
            outbound_travel_minutes=None,
            return_travel_minutes=None,
            outbound_distance_km=None,
            return_distance_km=None,
            total_round_trip_distance_km=None,
            remaining_available_time_minutes=None,
            total_outing_minutes=None,
            departure_time_ist=departure_dt if request.coordinates and request.coordinates.is_verified else None,
            expected_arrival_at_ist=None,
            expected_return_at_ist=None,
            route_provider=None,
            travel_mode=None,
            travel_time_is_estimate=False,
            score=0.0,
            reason=reason_text,
        )

    @staticmethod
    def _is_offering_compatible(
        offering: Offering,
        request: VenueRecommendationRequest,
        active_categories: set[DiscoveryCategory],
        enforce_category_match: bool,
    ) -> bool:
        """Check availability, group size, duration, and optionally category match."""
        if offering.availability.status in ("sold_out", "unavailable"):
            return False
        if not (offering.min_group_size <= request.group_size <= offering.max_group_size):
            return False
        if offering.estimated_duration_minutes > request.available_time_minutes:
            return False
        if enforce_category_match and not (
            set(offering.discovery_categories) & active_categories
        ):
            return False
        return True

    @staticmethod
    def _score_offering(
        offering: Offering,
        venue: Venue,
        interests: list[str],
        active_categories: set[DiscoveryCategory],
        request: VenueRecommendationRequest,
    ) -> tuple[float, list[str]]:
        """Score an individual offering by its own tags to rank options within a venue."""
        offering_tokens = set()
        for tag in offering.interest_tags:
            offering_tokens |= _expand_interest_variants(tag)
        matched_tags = [
            tag for tag in interests if (_expand_interest_variants(tag) & offering_tokens)
        ]
        interest_pts = (
            round((len(matched_tags) / len(interests)) * 60.0, 2)
            if interests
            else 30.0
        )
        cat_pts = (
            20.0
            if (set(offering.discovery_categories) & active_categories)
            else 0.0
        )
        avail_pts = (
            10.0
            if offering.availability.status in ("confirmed_available", "sample_available")
            else 5.0
        )
        score = round(min(100.0, interest_pts + cat_pts + avail_pts), 2)
        reasons = [
            f"Matches interests: {', '.join(matched_tags)}."
            if matched_tags
            else "Satisfies group size and duration limits."
        ]
        return score, reasons

    @staticmethod
    def _score_budget_fit(
        exact_per_person: Decimal,
        budget: Decimal,
        has_unknown_price: bool,
    ) -> tuple[float, str]:
        """
        Score confirmed vs conditional budget fit without giving free items automatic max.
        Handles budget == 0 cleanly without division by zero.
        """
        if has_unknown_price:
            return (
                4.0,
                "Conditional budget fit (4.0/15): known-cost subtotal fits budget, "
                "but unknown price component(s) may increase total cost.",
            )
        if exact_per_person == Decimal("0"):
            return (
                12.0,
                "Confirmed free entry/offering (12.0/15 budget points; free is not ranked above all paid matches).",
            )
        if budget > Decimal("0"):
            headroom = max(Decimal("0"), Decimal("1") - (exact_per_person / budget))
            pts = round(12.0 + float(headroom * Decimal("3")), 2)
            return (
                pts,
                f"Confirmed within budget ({pts}/15 budget points; "
                f"{exact_per_person.quantize(Decimal('0.01'))} <= {budget} per person).",
            )
        return (12.0, "Confirmed zero-cost match within zero budget (12.0/15).")

    @staticmethod
    def _score_opening_hours(
        venue: Venue,
        hours_status: str,
    ) -> tuple[float, str]:
        """Score compatibility with sourced opening hours without claiming live status."""
        if hours_status == "within_published_hours":
            return (
                WEIGHT_OPENING_HOURS,
                f"Estimated arrival falls within published hours ({WEIGHT_OPENING_HOURS}/10).",
            )
        if hours_status == "within_daylight_guidance":
            return (
                6.0,
                "Estimated arrival falls during daytime under verified daylight visiting guidance (6.0/10).",
            )
        if hours_status == "outside_daylight_guidance":
            return (
                0.5,
                "Estimated arrival is outside published daylight visiting guidance (0.5/10).",
            )
        if hours_status in ("before_opening", "during_closed_interval"):
            return (
                4.0,
                f"Published hours status is '{hours_status}' at expected arrival (4.0/10).",
            )
        if hours_status in ("after_closing", "closed_on_day"):
            return (
                0.0,
                f"Published hours indicate arrival is '{hours_status}' (0.0/10).",
            )
        if (
            venue.opening_hours.verification_status == VerificationStatus.VERIFIED
            and venue.opening_hours.schedule_text
        ):
            return (
                3.0,
                f"Verified non-numeric schedule '{venue.opening_hours.schedule_text}' (3.0/10).",
            )
        if venue.opening_hours.schedule_text:
            return (1.5, "Sample/unverified opening schedule only (1.5/10).")
        return (1.0, "Published opening hours are unknown (1.0/10).")

    @staticmethod
    def _compute_data_confidence(
        venue: Venue,
        billed_offerings: list[RecommendedOffering],
    ) -> tuple[float, Literal["high", "medium", "low"], list[str], list[str]]:
        """
        Compute transparent 0-100 data confidence independently of relevance match score.
        Reflects verified coordinates, pricing, opening hours, facilities, and duration/weather/ops.
        """
        score = 0.0
        verified_facts: list[str] = []
        unknown_facts: list[str] = []

        # 1. Coordinates (25 pts)
        if venue.coordinates is not None and venue.coordinates.is_verified:
            score += 25.0
            verified_facts.append("Verified geographic coordinates")
        else:
            unknown_facts.append("Coordinates missing or unverified")

        # 2. Pricing verification (25 pts)
        entry_v = venue.entry_charge.verification_status
        billed_v = [item.offering.price_info.verification_status for item in billed_offerings]
        all_price_statuses = [entry_v] + billed_v
        if all(st == VerificationStatus.VERIFIED for st in all_price_statuses):
            score += 25.0
            verified_facts.append("Verified entry/offering pricing")
        elif any(st == VerificationStatus.VERIFIED for st in all_price_statuses):
            score += 12.5
            verified_facts.append("Partially verified pricing")
            unknown_facts.append("Some entry or offering prices unknown")
        elif any(st == VerificationStatus.SAMPLE_DEMO for st in all_price_statuses):
            score += 12.5
            unknown_facts.append("Sample/demo pricing (not real-world verified)")
        else:
            unknown_facts.append("Entry or offering price unknown")

        # 3. Opening hours (20 pts)
        if (
            venue.opening_hours.verification_status == VerificationStatus.VERIFIED
            and venue.opening_hours.schedule_text
        ):
            score += 20.0
            verified_facts.append("Verified opening hours")
        elif (
            venue.opening_hours.verification_status == VerificationStatus.SAMPLE_DEMO
            and venue.opening_hours.schedule_text
        ):
            score += 10.0
            unknown_facts.append("Sample/demo opening schedule")
        else:
            unknown_facts.append("Opening hours unknown")

        # 4. Facilities (15 pts across 5 tri-state flags)
        facility_items = [
            venue.facilities.pet_friendly,
            venue.facilities.wheelchair_accessible,
            venue.facilities.parking_available,
            venue.facilities.wifi_available,
            venue.facilities.outdoor_seating,
        ]
        fac_pts = 0.0
        known_fac_count = 0
        for fac in facility_items:
            if fac.available is not None:
                known_fac_count += 1
                fac_pts += 3.0 if fac.verification_status == VerificationStatus.VERIFIED else 1.5
        score += fac_pts
        if known_fac_count > 0:
            verified_facts.append(f"{known_fac_count}/5 facility attributes known")
        else:
            unknown_facts.append("Facility attributes unknown")

        # 5. Duration, weather suitability, operational status (15 pts)
        has_duration = (
            venue.estimated_visit_duration_minutes is not None
            or any(item.offering.estimated_duration_minutes is not None for item in billed_offerings)
        )
        if has_duration:
            score += 5.0
            verified_facts.append("Visit/offering duration known")
        else:
            unknown_facts.append("Visit duration unknown (user-controlled)")

        if venue.weather_suitability:
            score += 5.0
            verified_facts.append("Weather suitability specified")
        else:
            unknown_facts.append("Weather suitability unknown")

        if venue.operational_status.status != "unknown":
            score += (
                5.0
                if venue.operational_status.verification_status == VerificationStatus.VERIFIED
                else 2.5
            )
            verified_facts.append(f"Operational status ({venue.operational_status.status})")
        else:
            unknown_facts.append("Live operational status unknown")

        confidence_score = round(min(100.0, score), 1)
        if confidence_score >= 70.0:
            level: Literal["high", "medium", "low"] = "high"
        elif confidence_score >= 40.0:
            level = "medium"
        else:
            level = "low"
        return confidence_score, level, verified_facts, unknown_facts

    @staticmethod
    def _apply_surprise_me_diversity(
        items: list[RecommendedVenue],
    ) -> list[RecommendedVenue]:
        """
        Promote category variety within each interest match tier in Surprise Me mode.
        Never introduces unsuitable items, changes scores, or elevates fallback above direct/related matches.
        """
        if len(items) <= 1:
            return items

        tier_order = ("direct_match", "related_match", "no_preferences_neutral", "general_fallback")
        final_list: list[RecommendedVenue] = []
        for tier in tier_order:
            tier_items = [item for item in items if item.interest_match_type == tier]
            if len(tier_items) <= 1:
                final_list.extend(tier_items)
                continue
            picked: list[RecommendedVenue] = []
            picked_ids: set[str] = set()
            seen_categories: set[DiscoveryCategory] = set()
            for item in tier_items:
                item_cats = (
                    item.primary_offering.offering.discovery_categories
                    if item.primary_offering is not None
                    else item.venue.discovery_categories
                )
                primary_cat = item_cats[0]
                if primary_cat not in seen_categories:
                    picked.append(item)
                    picked_ids.add(item.venue.id)
                    seen_categories.add(primary_cat)
            for item in tier_items:
                if item.venue.id not in picked_ids:
                    picked.append(item)
            final_list.extend(picked)

        return final_list

    def recommend(
        self, request: VenueRecommendationRequest
    ) -> VenueRecommendationResponse:
        """Run the 13-step Venue + Offering recommendation pipeline."""
        dataset = self._get_dataset()
        all_offerings_by_id = {o.id: o for o in dataset.offerings}

        # Safeguard C4: reject nonexistent selected_offering_ids clearly
        unknown_selected_ids = [
            oid for oid in request.selected_offering_ids if oid not in all_offerings_by_id
        ]
        if unknown_selected_ids:
            raise UnknownOfferingSelectionError(
                f"Unknown selected_offering_ids: {', '.join(unknown_selected_ids)}"
            )

        selected_ids_by_venue: dict[str, list[str]] = {}
        for oid in request.selected_offering_ids:
            offering_obj = all_offerings_by_id[oid]
            selected_ids_by_venue.setdefault(offering_obj.venue_id, []).append(oid)

        surprise_me_applied = request.surprise_me
        active_categories: set[DiscoveryCategory] = (
            set(DiscoveryCategory)
            if surprise_me_applied or not request.preferred_categories
            else set(request.preferred_categories)
        )
        has_explicit_category_filter = (
            bool(request.preferred_categories) and not surprise_me_applied
        )

        weather_ctx = self._resolve_weather_context(request)
        concrete_weather_active = (
            weather_ctx.available
            and weather_ctx.condition is not None
            and weather_ctx.condition != WeatherCondition.ANY
        )
        if weather_ctx.status == "live":
            weather_status: Literal["live_verified", "user_supplied", "unavailable"] = "live_verified"
            weather_pts = WEIGHT_WEATHER
            weather_reason = f"Verified suitable for live '{weather_ctx.condition.value}' weather."  # type: ignore[union-attr]
        elif weather_ctx.status == "user_supplied":
            weather_status = "user_supplied"
            weather_pts = 4.0
            weather_reason = (
                f"Matches user-supplied '{weather_ctx.condition.value}' weather "  # type: ignore[union-attr]
                "(live Weather API not connected)."
            )
        else:
            weather_status = "unavailable"
            weather_pts = 4.0
            weather_reason = "Weather suitability unverified (weather data unavailable)."

        recommendations: list[RecommendedVenue] = []
        extended_interest_matches: list[RecommendedVenue] = []
        excluded_interest_matches: list[ExcludedInterestMatch] = []
        rejected_selected_notes: list[str] = []
        any_travel_estimates_available = False
        departure_dt, planned_return_dt = self._resolve_departure_context(request)

        prefetched_routes_by_venue: dict[str, tuple[DistanceResult, DistanceResult]] = {}
        if (
            self._should_parallelize_routing()
            and request.coordinates is not None
            and request.coordinates.is_verified
        ):
            routing_candidates = [
                v
                for v in dataset.venues
                if v.operational_status.status not in ("temporarily_closed", "seasonally_closed")
                and request.group_size >= v.min_group_size
                and (v.max_group_size is None or request.group_size <= v.max_group_size)
                and self._matches_facility_filters(v, request.facility_filters)[0]
            ]
            prefetched_routes_by_venue = self._prefetch_routes_for_candidates(
                candidates=routing_candidates,
                request=request,
            )

        for venue in dataset.venues:
            venue_offerings = dataset.offerings_by_venue.get(venue.id, [])
            pre_matched_interests = _match_requested_interests(
                venue, venue_offerings, request.interests
            )

            def _classify_exclusion_reason(
                reason_text: str,
            ) -> tuple[
                Literal["radius", "budget", "available_time", "missing_coordinates", "other"],
                str,
            ]:
                lower = reason_text.lower()
                if (
                    "missing coordinate" in lower
                    or "unverified coordinate" in lower
                    or "without verified coordinate" in lower
                    or ("coordinate" in lower and ("missing" in lower or "unverified" in lower or "unavailable" in lower))
                ):
                    return ("missing_coordinates", "Missing Coordinates")
                if "max_distance_km" in lower or (
                    "exceeds" in lower and ("km" in lower or "radius" in lower)
                ):
                    return ("radius", "Outside Selected Radius")
                if (
                    "available_time" in lower
                    or "available time" in lower
                    or "exceeds your available time" in lower
                    or "round-trip" in lower
                    or "duration (" in lower
                ):
                    return ("available_time", "Exceeds Available Time")
                if (
                    "budget" in lower
                    or "unknown price" in lower
                    or "price is unknown" in lower
                    or "include_unknown_prices" in lower
                ):
                    return ("budget", "Budget / Unverified Cost")
                return ("other", "Other Constraint")

            def _build_unavailable_warnings(v: Venue) -> list[str]:
                warnings: list[str] = []
                if v.coordinates is None or not v.coordinates.is_verified:
                    warnings.append("Verified coordinates unavailable")
                if v.entry_charge.verification_status != VerificationStatus.VERIFIED:
                    warnings.append("Entry price unavailable")
                if v.opening_hours.verification_status != VerificationStatus.VERIFIED:
                    warnings.append("Opening hours unavailable")
                if v.place_type == "waterfall" and (
                    not v.seasonal_availability
                    or "unknown" in v.seasonal_availability.lower()
                    or "unavailable" in v.seasonal_availability.lower()
                ):
                    warnings.append("Current water flow unavailable")
                return warnings

            def _build_constraint_warnings(
                reason_text: str,
                cat_key: Literal[
                    "radius", "budget", "available_time", "missing_coordinates", "other"
                ],
                v: Venue,
                loc_res: Optional[_BidirectionalLocationEval],
            ) -> list[str]:
                warnings: list[str] = []
                if cat_key == "radius":
                    warnings.append("Outside selected radius.")
                elif cat_key == "available_time":
                    warnings.append("May exceed available time.")
                elif cat_key == "budget":
                    warnings.append("May exceed budget.")
                elif cat_key == "missing_coordinates":
                    warnings.append("Location coordinates unavailable.")
                else:
                    warnings.append(reason_text)

                if v.coordinates is None or not v.coordinates.is_verified:
                    if "Location coordinates unavailable." not in warnings:
                        warnings.append("Location coordinates unavailable.")
                elif loc_res is None or loc_res.distance_type != "road_routing":
                    warnings.append("Route estimate unavailable.")
                return warnings

            def _record_if_interest_matched(
                reason: str,
                loc_eval_arg: Optional[_BidirectionalLocationEval] = None,
            ) -> None:
                if pre_matched_interests:
                    cat_key, cat_label = _classify_exclusion_reason(reason)
                    excluded_interest_matches.append(
                        ExcludedInterestMatch(
                            venue_id=venue.id,
                            venue_name=venue.name,
                            matched_interests=pre_matched_interests,
                            exclusion_reason=reason,
                            constraint_category=cat_key,
                            constraint_label=cat_label,
                            constraint_warnings=_build_constraint_warnings(
                                reason, cat_key, venue, loc_eval_arg
                            ),
                            unavailable_warnings=_build_unavailable_warnings(venue),
                            distance_km=loc_eval_arg.distance_km if loc_eval_arg else None,
                            distance_type=(
                                loc_eval_arg.distance_type if loc_eval_arg else "unavailable"
                            ),
                            approximate_proximity_km=(
                                loc_eval_arg.approximate_proximity_km if loc_eval_arg else None
                            ),
                            outbound_travel_minutes=(
                                loc_eval_arg.outbound_travel_minutes if loc_eval_arg else None
                            ),
                            expected_arrival_at_ist=(
                                loc_eval_arg.expected_arrival_at_ist if loc_eval_arg else None
                            ),
                            venue=venue,
                        )
                    )

            # Operational closure check
            if venue.operational_status.status in (
                "temporarily_closed",
                "seasonally_closed",
            ):
                _record_if_interest_matched(
                    f"Excluded: operational status is '{venue.operational_status.status}'."
                )
                continue

            # Venue group capacity (Safeguard C7)
            if request.group_size < venue.min_group_size:
                _record_if_interest_matched(
                    f"Excluded: group_size ({request.group_size}) is below venue minimum ({venue.min_group_size})."
                )
                continue
            if venue.max_group_size is not None and request.group_size > venue.max_group_size:
                _record_if_interest_matched(
                    f"Excluded: group_size ({request.group_size}) exceeds venue maximum ({venue.max_group_size})."
                )
                continue

            # Weather check: unknown weather suitability is never treated as suitable,
            # but only verified/known unsuitable venues are excluded.
            # Unknown-suitability venues remain visible with 0/5 weather pts & explicit uncertainty notice.
            if not venue.weather_suitability:
                venue_weather_status: Literal["live_verified", "user_supplied", "unavailable"] = "unavailable"
                venue_weather_pts = 0.0
                if concrete_weather_active and weather_ctx.condition is not None:
                    venue_weather_reason = (
                        f"Weather condition '{weather_ctx.condition.value}' requested, but venue weather suitability "
                        "is unknown (0.0/5 weather points; kept with unverified weather compatibility — please check local conditions)."
                    )
                else:
                    venue_weather_reason = (
                        "Venue weather suitability is unknown (0.0/5 weather points; not treated as weather-suitable)."
                    )
            else:
                if not self._is_weather_suitable(venue, weather_ctx):
                    _record_if_interest_matched(
                        "Excluded: venue is not marked suitable for the requested weather condition."
                    )
                    continue
                venue_weather_status = weather_status
                venue_weather_pts = weather_pts
                venue_weather_reason = weather_reason

            # Tri-state facility filters
            fac_ok, fac_pts, fac_reason = self._matches_facility_filters(
                venue, request.facility_filters
            )
            if not fac_ok:
                _record_if_interest_matched(fac_reason)
                continue

            mandatory_raw = [o for o in venue_offerings if o.is_mandatory]
            non_mandatory_raw = [o for o in venue_offerings if not o.is_mandatory]
            user_selected_ids_for_venue = selected_ids_by_venue.get(venue.id, [])

            # Evaluate mandatory offerings first: ALL mandatory offerings must fit (Decision 3)
            mandatory_failed = False
            mandatory_pairs: list[tuple[RecommendedOffering, PriceEvaluation]] = []
            for m_off in mandatory_raw:
                if not self._is_offering_compatible(
                    m_off,
                    request=request,
                    active_categories=active_categories,
                    enforce_category_match=False,
                ):
                    mandatory_failed = True
                    break
                p_eval = evaluate_price_info(
                    m_off.price_info,
                    group_size=request.group_size,
                    duration_minutes=m_off.estimated_duration_minutes,
                )
                o_score, o_reasons = self._score_offering(
                    m_off, venue, request.interests, active_categories, request
                )
                rec_off = build_evaluated_offering(
                    offering=m_off,
                    price_eval=p_eval,
                    selection_source=(
                        "user_selected"
                        if m_off.id in user_selected_ids_for_venue
                        else "mandatory"
                    ),
                    match_score=o_score,
                    suitability_reasons=o_reasons,
                )
                mandatory_pairs.append((rec_off, p_eval))

            if mandatory_failed:
                _record_if_interest_matched(
                    "Excluded: mandatory offering is unavailable or incompatible with time/group constraints."
                )
                continue

            # Determine selected vs optional offerings without ever replacing failed user selections (Safeguard C6)
            selected_pairs: list[tuple[RecommendedOffering, PriceEvaluation]] = []
            optional_items: list[RecommendedOffering] = []
            primary_offering: Optional[RecommendedOffering] = None
            recommendation_mode: Literal["venue_only", "venue_with_offering"]

            if user_selected_ids_for_venue:
                # User explicitly selected specific offering IDs at this venue
                mandatory_id_set = {m.id for m in mandatory_raw}
                selection_failed = False
                for sel_id in user_selected_ids_for_venue:
                    sel_off = all_offerings_by_id[sel_id]
                    if not self._is_offering_compatible(
                        sel_off,
                        request=request,
                        active_categories=active_categories,
                        enforce_category_match=has_explicit_category_filter,
                    ):
                        selection_failed = True
                        rejected_selected_notes.append(
                            f"Selected offering '{sel_id}' is unavailable or incompatible with your constraints."
                        )
                        break

                    # Safeguard C5: if mandatory offering was selected by ID, keep it in mandatory_pairs only
                    if sel_id in mandatory_id_set:
                        continue

                    p_eval = evaluate_price_info(
                        sel_off.price_info,
                        group_size=request.group_size,
                        duration_minutes=sel_off.estimated_duration_minutes,
                    )
                    o_score, o_reasons = self._score_offering(
                        sel_off, venue, request.interests, active_categories, request
                    )
                    rec_off = build_evaluated_offering(
                        offering=sel_off,
                        price_eval=p_eval,
                        selection_source="user_selected",
                        match_score=o_score,
                        suitability_reasons=o_reasons,
                    )
                    selected_pairs.append((rec_off, p_eval))

                if selection_failed:
                    _record_if_interest_matched(
                        "Excluded: user-selected offering is unavailable or incompatible with your constraints."
                    )
                    continue

                recommendation_mode = "venue_with_offering"
                user_candidates = [item for item, _ in selected_pairs] + [
                    item for item, _ in mandatory_pairs if item.offering.id in user_selected_ids_for_venue
                ]
                primary_offering = max(user_candidates, key=lambda x: x.match_score)

                billed_id_set = {item.offering.id for item, _ in mandatory_pairs} | {
                    item.offering.id for item, _ in selected_pairs
                }
                for opt_off in non_mandatory_raw:
                    if opt_off.id in billed_id_set:
                        continue
                    if not self._is_offering_compatible(
                        opt_off,
                        request=request,
                        active_categories=active_categories,
                        enforce_category_match=False,
                    ):
                        continue
                    p_eval = evaluate_price_info(
                        opt_off.price_info,
                        group_size=request.group_size,
                        duration_minutes=opt_off.estimated_duration_minutes,
                    )
                    o_score, o_reasons = self._score_offering(
                        opt_off, venue, request.interests, active_categories, request
                    )
                    optional_items.append(
                        build_evaluated_offering(
                            offering=opt_off,
                            price_eval=p_eval,
                            selection_source="optional",
                            match_score=o_score,
                            suitability_reasons=o_reasons,
                        )
                    )
            else:
                # No explicit selected_offering_ids for this venue
                compatible_non_mandatory: list[tuple[RecommendedOffering, PriceEvaluation]] = []
                for opt_off in non_mandatory_raw:
                    if not self._is_offering_compatible(
                        opt_off,
                        request=request,
                        active_categories=active_categories,
                        enforce_category_match=has_explicit_category_filter,
                    ):
                        continue
                    p_eval = evaluate_price_info(
                        opt_off.price_info,
                        group_size=request.group_size,
                        duration_minutes=opt_off.estimated_duration_minutes,
                    )
                    o_score, o_reasons = self._score_offering(
                        opt_off, venue, request.interests, active_categories, request
                    )
                    rec_off = build_evaluated_offering(
                        offering=opt_off,
                        price_eval=p_eval,
                        selection_source="default_top_ranked",
                        match_score=o_score,
                        suitability_reasons=o_reasons,
                    )
                    compatible_non_mandatory.append((rec_off, p_eval))

                compatible_non_mandatory.sort(
                    key=lambda pair: (
                        -pair[0].match_score,
                        pair[1].exact_per_person_cost
                        if pair[1].exact_per_person_cost is not None
                        else Decimal("999999"),
                        pair[0].offering.estimated_duration_minutes,
                        pair[0].offering.id,
                    )
                )

                if mandatory_pairs:
                    recommendation_mode = "venue_with_offering"
                    primary_offering = max(
                        [item for item, _ in mandatory_pairs],
                        key=lambda x: x.match_score,
                    )
                    for item, _ in compatible_non_mandatory:
                        optional_items.append(item.model_copy(update={"selection_source": "optional"}))
                elif venue.supports_standalone_visit:
                    # Venue-only standalone visit (e.g. free waterfall or fort), optional offerings shown separately
                    if not (set(venue.discovery_categories) & active_categories):
                        _record_if_interest_matched(
                            "Excluded: venue does not match the selected discovery category filter."
                        )
                        continue
                    recommendation_mode = "venue_only"
                    primary_offering = None
                    for item, _ in compatible_non_mandatory:
                        optional_items.append(item.model_copy(update={"selection_source": "optional"}))
                else:
                    if not compatible_non_mandatory:
                        _record_if_interest_matched(
                            "Excluded: no compatible offering matches your category, group-size, or time constraints."
                        )
                        continue
                    recommendation_mode = "venue_with_offering"
                    # Pick highest-scoring compatible offering that also fits budget (try in ranked order)
                    chosen_idx = 0
                    for idx, (cand_item, cand_eval) in enumerate(compatible_non_mandatory):
                        cand_fits, _, _ = evaluate_visit_cost_breakdown(
                            venue=venue,
                            group_size=request.group_size,
                            budget=request.budget,
                            include_unknown_prices=request.include_unknown_prices,
                            mandatory_items=mandatory_pairs,
                            selected_items=[(cand_item, cand_eval)],
                        )
                        if cand_fits:
                            chosen_idx = idx
                            break
                    primary_pair = compatible_non_mandatory[chosen_idx]
                    primary_offering = primary_pair[0]
                    selected_pairs = [primary_pair]
                    for idx, (item, _) in enumerate(compatible_non_mandatory):
                        if idx != chosen_idx:
                            optional_items.append(
                                item.model_copy(update={"selection_source": "optional"})
                            )

            # Category check when mandatory-only venue_with_offering
            if has_explicit_category_filter and recommendation_mode == "venue_with_offering":
                billed_cats = set(venue.discovery_categories)
                for item, _ in mandatory_pairs + selected_pairs:
                    billed_cats |= set(item.offering.discovery_categories)
                if not (billed_cats & active_categories):
                    _record_if_interest_matched(
                        "Excluded: venue/selected offerings do not match selected discovery categories."
                    )
                    continue

            # Duration calculation (Decision 4)
            total_selected_duration: Optional[int]
            if recommendation_mode == "venue_only":
                total_selected_duration = venue.estimated_visit_duration_minutes
            else:
                total_selected_duration = sum(
                    item.offering.estimated_duration_minutes
                    for item, _ in mandatory_pairs + selected_pairs
                )

            if (
                total_selected_duration is not None
                and total_selected_duration > request.available_time_minutes
            ):
                _record_if_interest_matched(
                    f"Excluded: selected duration ({total_selected_duration} min) exceeds available_time_minutes ({request.available_time_minutes} min)."
                )
                continue

            # Location & bidirectional travel time check (Decision 1, 2 & Requirement 3)
            loc_eval = self._evaluate_location_and_time(
                venue=venue,
                duration_minutes=total_selected_duration,
                request=request,
                departure_dt=departure_dt,
                planned_return_dt=planned_return_dt,
                prefetched_routes=prefetched_routes_by_venue.get(venue.id),
            )
            if not loc_eval.fits_constraints:
                _record_if_interest_matched(loc_eval.reason, loc_eval_arg=loc_eval)
                if pre_matched_interests:
                    fits_budget_ext, exact_pp_ext, cost_bd_ext = evaluate_visit_cost_breakdown(
                        venue=venue,
                        group_size=request.group_size,
                        budget=request.budget,
                        include_unknown_prices=request.include_unknown_prices,
                        mandatory_items=mandatory_pairs,
                        selected_items=selected_pairs,
                    )
                    if fits_budget_ext:
                        billed_ext = [item for item, _ in mandatory_pairs + selected_pairs]
                        (
                            int_pts_ext,
                            int_reason_ext,
                            matched_ext,
                            match_type_ext,
                            rel_reason_ext,
                        ) = self._score_interests_and_experience(
                            venue=venue,
                            billed_offerings=billed_ext,
                            request=request,
                        )
                        if match_type_ext == "direct_match" and not (
                            not venue.is_sample_data
                            and venue.coordinates is not None
                            and venue.coordinates.is_verified
                            and not venue.coordinates.sources
                        ):
                            warnings_ext: list[str] = []
                            reason_lower = loc_eval.reason.lower()
                            if "max_distance_km" in reason_lower or "exceeds" in reason_lower and "km" in reason_lower:
                                warnings_ext.append("Outside your selected radius.")
                            if "available_time" in reason_lower or "available time" in reason_lower or "minutes" in reason_lower:
                                warnings_ext.append("May exceed your available time.")
                            if not warnings_ext:
                                warnings_ext.append(loc_eval.reason)
                            hours_ext = evaluate_published_opening_hours(
                                schedule_text=venue.opening_hours.schedule_text,
                                expected_arrival_at_ist=loc_eval.expected_arrival_at_ist,
                                verification_status=venue.opening_hours.verification_status,
                            )
                            dc_score_ext, dc_lvl_ext, vf_ext, uf_ext = self._compute_data_confidence(
                                venue=venue, billed_offerings=billed_ext
                            )
                            extended_interest_matches.append(
                                RecommendedVenue(
                                    venue=venue,
                                    recommendation_mode=recommendation_mode,
                                    primary_offering=primary_offering,
                                    mandatory_offerings=[item for item, _ in mandatory_pairs],
                                    selected_offerings=[item for item, _ in selected_pairs],
                                    optional_offerings=optional_items,
                                    cost_breakdown=cost_bd_ext,
                                    match_score=round(min(100.0, int_pts_ext + 4.0), 2),
                                    total_selected_duration_minutes=total_selected_duration,
                                    distance_km=loc_eval.distance_km,
                                    distance_type=loc_eval.distance_type,
                                    approximate_proximity_km=loc_eval.approximate_proximity_km,
                                    travel_time_status=loc_eval.travel_time_status,
                                    time_fit_status=loc_eval.time_fit_status,
                                    estimated_round_trip_travel_minutes=loc_eval.round_trip_travel_minutes,
                                    outbound_travel_minutes=loc_eval.outbound_travel_minutes,
                                    return_travel_minutes=loc_eval.return_travel_minutes,
                                    outbound_distance_km=loc_eval.outbound_distance_km,
                                    return_distance_km=loc_eval.return_distance_km,
                                    total_round_trip_distance_km=loc_eval.total_round_trip_distance_km,
                                    outbound_route_geometry=loc_eval.outbound_route_geometry,
                                    remaining_available_time_minutes=loc_eval.remaining_available_time_minutes,
                                    total_outing_minutes=loc_eval.total_outing_minutes,
                                    departure_time_ist=loc_eval.departure_time_ist,
                                    expected_arrival_at_ist=loc_eval.expected_arrival_at_ist,
                                    expected_return_at_ist=loc_eval.expected_return_at_ist,
                                    route_provider=loc_eval.route_provider,
                                    travel_mode=loc_eval.travel_mode,
                                    travel_time_is_estimate=loc_eval.travel_time_is_estimate,
                                    weather_data_status=venue_weather_status,
                                    opening_hours_verified_live=False,
                                    published_hours_status=hours_ext.status,
                                    published_hours_warning=hours_ext.warning,
                                    published_hours_note=hours_ext.note,
                                    interest_match_type=match_type_ext,
                                    related_match_reason=rel_reason_ext,
                                    matched_interests=matched_ext,
                                    data_confidence_score=dc_score_ext,
                                    data_confidence_level=dc_lvl_ext,
                                    verified_facts=vf_ext,
                                    unknown_or_unverified_facts=uf_ext,
                                    constraint_warnings=warnings_ext,
                                    score_breakdown={"interests": int_pts_ext},
                                    suitability_reasons=[int_reason_ext, loc_eval.reason],
                                )
                            )
                continue
            if loc_eval.travel_time_status == "route_estimates_available":
                any_travel_estimates_available = True

            # Budget check using exact Decimal (Decision 2 & 5)
            fits_budget, exact_per_person, cost_breakdown = evaluate_visit_cost_breakdown(
                venue=venue,
                group_size=request.group_size,
                budget=request.budget,
                include_unknown_prices=request.include_unknown_prices,
                mandatory_items=mandatory_pairs,
                selected_items=selected_pairs,
            )
            if not fits_budget:
                if cost_breakdown.budget_fit_status == "exceeds_budget":
                    _record_if_interest_matched(
                        f"Excluded: known per-person cost (₹{exact_per_person.quantize(Decimal('0.01'))}) "
                        f"exceeds your ₹{request.budget} budget.",
                        loc_eval_arg=loc_eval,
                    )
                else:
                    _record_if_interest_matched(
                        "Excluded: venue entry or selected offering price is unknown, "
                        "and include_unknown_prices is disabled "
                        "(enable include_unknown_prices=True to see it as a conditional match).",
                        loc_eval_arg=loc_eval,
                    )
                continue

            # Deterministic 100-point scoring
            billed_offerings = [item for item, _ in mandatory_pairs + selected_pairs]
            (
                interest_pts,
                interest_reason,
                matched_interests_list,
                interest_match_type,
                related_match_reason,
            ) = self._score_interests_and_experience(
                venue=venue,
                billed_offerings=billed_offerings,
                request=request,
            )

            if has_explicit_category_filter:
                category_pts = WEIGHT_CATEGORY
                category_reason = f"Matches selected discovery category ({category_pts}/5)."
            elif not request.interests:
                category_pts = round(WEIGHT_CATEGORY / 2.0, 2)
                category_reason = (
                    f"Included across all 4 discovery categories ({category_pts}/5)."
                )
            elif interest_match_type in ("direct_match", "related_match"):
                category_pts = 4.0
                category_reason = (
                    f"Discovery category aligns with queried interest domain ({category_pts}/5)."
                )
            else:
                category_pts = 1.5
                category_reason = (
                    f"Fallback discovery category outside direct/related interest match ({category_pts}/5)."
                )

            budget_pts, budget_reason = self._score_budget_fit(
                exact_per_person=exact_per_person,
                budget=request.budget,
                has_unknown_price=cost_breakdown.has_unknown_price_component,
            )

            if loc_eval.time_fit_status == "confirmed_complete_outing":
                time_pts = WEIGHT_TIME
                time_reason = f"Estimated complete outing fits available time ({time_pts}/15)."
            elif loc_eval.time_fit_status == "travel_fit_user_controlled_stay":
                rem_min = loc_eval.remaining_available_time_minutes or 0
                rem_ratio = rem_min / max(request.available_time_minutes, 1)
                time_pts = round(max(8.0, WEIGHT_TIME * rem_ratio), 2)
                time_reason = (
                    f"Round-trip road travel fits available time ({time_pts}/15); "
                    f"{rem_min} min remaining for user-controlled exploration."
                )
            elif total_selected_duration is not None:
                time_pts = 8.0
                time_reason = f"Conditional time fit ({time_pts}/15; round-trip road travel estimate unavailable)."
            elif loc_eval.travel_time_status == "partial_only":
                time_pts = 4.0
                time_reason = "Partial road route ETA available only (4.0/15 time-fit points)."
            else:
                time_pts = 0.0
                time_reason = (
                    "Visit duration is unknown (user-controlled) and round-trip road travel estimate "
                    "is unavailable (0.0/15 time-fit points)."
                )

            hours_eval = evaluate_published_opening_hours(
                schedule_text=venue.opening_hours.schedule_text,
                expected_arrival_at_ist=loc_eval.expected_arrival_at_ist,
                verification_status=venue.opening_hours.verification_status,
            )
            hours_pts, hours_score_reason = self._score_opening_hours(
                venue=venue,
                hours_status=hours_eval.status,
            )

            dist_pts = loc_eval.score
            total_score = round(
                min(
                    100.0,
                    interest_pts
                    + category_pts
                    + budget_pts
                    + time_pts
                    + dist_pts
                    + venue_weather_pts
                    + fac_pts
                    + hours_pts,
                ),
                2,
            )

            score_breakdown = {
                "interests": interest_pts,
                "category": category_pts,
                "budget_fit": budget_pts,
                "time_fit": time_pts,
                "opening_hours": hours_pts,
                "distance_weather": round(dist_pts + venue_weather_pts, 2),
                "facilities": fac_pts,
            }

            (
                data_confidence_score,
                data_confidence_level,
                verified_facts,
                unknown_or_unverified_facts,
            ) = self._compute_data_confidence(venue=venue, billed_offerings=billed_offerings)

            if not venue.opening_hours.schedule_text:
                hours_note = (
                    "Opening hours are unknown; real-time open/closed status is not verified."
                )
            elif venue.opening_hours.verification_status == VerificationStatus.VERIFIED:
                hours_note = (
                    f"Sourced opening hours ({venue.opening_hours.schedule_text}) are verified "
                    "from cited provenance; real-time open/closed status is not verified."
                )
            elif venue.opening_hours.verification_status == VerificationStatus.SAMPLE_DEMO:
                hours_note = (
                    f"Opening hours ({venue.opening_hours.schedule_text}) are sample/demo data; "
                    "real-time open/closed status is not verified."
                )
            else:
                hours_note = (
                    f"Opening hours ({venue.opening_hours.schedule_text}) are unverified; "
                    "real-time open/closed status is not verified."
                )

            if venue.operational_status.status == "unknown":
                operational_note = (
                    "Current operational status is unknown; whether the venue is open now has not been confirmed."
                )
            elif venue.operational_status.verification_status == VerificationStatus.VERIFIED:
                operational_note = (
                    f"Operational status ({venue.operational_status.status}) is sourced from cited "
                    "provenance; real-time open/closed status right now has not been confirmed."
                )
            elif venue.operational_status.verification_status == VerificationStatus.SAMPLE_DEMO:
                operational_note = (
                    f"Operational status ({venue.operational_status.status}) is sample/demo data; "
                    "current live open/closed status has not been confirmed."
                )
            else:
                operational_note = (
                    f"Operational status ({venue.operational_status.status}) is unverified; "
                    "current open/closed status has not been confirmed."
                )

            suitability_reasons = [
                interest_reason,
                category_reason,
                budget_reason,
                time_reason,
                loc_eval.reason,
                venue_weather_reason,
                hours_score_reason,
                fac_reason,
                hours_note,
                operational_note,
            ]
            if hours_eval.warning:
                suitability_reasons.append(hours_eval.warning)
            if venue.is_sample_data:
                suitability_reasons.append(
                    "Sample/demo data: verify real-world prices, hours, and availability before visiting."
                )

            recommendations.append(
                RecommendedVenue(
                    venue=venue,
                    recommendation_mode=recommendation_mode,
                    primary_offering=primary_offering,
                    mandatory_offerings=[item for item, _ in mandatory_pairs],
                    selected_offerings=[item for item, _ in selected_pairs],
                    optional_offerings=optional_items,
                    cost_breakdown=cost_breakdown,
                    match_score=total_score,
                    total_selected_duration_minutes=total_selected_duration,
                    distance_km=loc_eval.distance_km,
                    distance_type=loc_eval.distance_type,
                    approximate_proximity_km=loc_eval.approximate_proximity_km,
                    travel_time_status=loc_eval.travel_time_status,
                    time_fit_status=loc_eval.time_fit_status,
                    estimated_round_trip_travel_minutes=loc_eval.round_trip_travel_minutes,
                    outbound_travel_minutes=loc_eval.outbound_travel_minutes,
                    return_travel_minutes=loc_eval.return_travel_minutes,
                    outbound_distance_km=loc_eval.outbound_distance_km,
                    return_distance_km=loc_eval.return_distance_km,
                    total_round_trip_distance_km=loc_eval.total_round_trip_distance_km,
                    outbound_route_geometry=loc_eval.outbound_route_geometry,
                    remaining_available_time_minutes=loc_eval.remaining_available_time_minutes,
                    total_outing_minutes=loc_eval.total_outing_minutes,
                    departure_time_ist=loc_eval.departure_time_ist,
                    expected_arrival_at_ist=loc_eval.expected_arrival_at_ist,
                    expected_return_at_ist=loc_eval.expected_return_at_ist,
                    route_provider=loc_eval.route_provider,
                    travel_mode=loc_eval.travel_mode,
                    travel_time_is_estimate=loc_eval.travel_time_is_estimate,
                    weather_data_status=venue_weather_status,
                    opening_hours_verified_live=False,
                    published_hours_status=hours_eval.status,
                    published_hours_warning=hours_eval.warning,
                    published_hours_note=hours_eval.note,
                    interest_match_type=interest_match_type,
                    related_match_reason=related_match_reason,
                    matched_interests=matched_interests_list,
                    data_confidence_score=data_confidence_score,
                    data_confidence_level=data_confidence_level,
                    verified_facts=verified_facts,
                    unknown_or_unverified_facts=unknown_or_unverified_facts,
                    score_breakdown=score_breakdown,
                    suitability_reasons=suitability_reasons,
                )
            )

        match_tier_priority = {
            "direct_match": 0,
            "related_match": 1,
            "no_preferences_neutral": 2,
            "general_fallback": 3,
        }
        travel_tier_priority = {
            "route_estimates_available": 0,
            "partial_only": 1,
            "unavailable": 2,
        }
        recommendations.sort(
            key=lambda item: (
                match_tier_priority.get(item.interest_match_type, 9),
                -item.match_score,
                -item.data_confidence_score,
                travel_tier_priority.get(item.travel_time_status, 9),
                item.cost_breakdown.total_per_person_cost,
                item.total_selected_duration_minutes
                if item.total_selected_duration_minutes is not None
                else 999999,
                item.venue.id,
            )
        )

        if surprise_me_applied:
            recommendations = self._apply_surprise_me_diversity(recommendations)

        contains_sample = any(item.venue.is_sample_data for item in recommendations)
        contains_real_world = any(not item.venue.is_sample_data for item in recommendations)
        if contains_sample and contains_real_world:
            dataset_origin_label = "mixed sample and real-world "
        elif contains_sample:
            dataset_origin_label = "sample "
        elif contains_real_world:
            dataset_origin_label = "real-world "
        else:
            dataset_origin_label = ""

        if not recommendations:
            base_msg = (
                "No venues matched all of your current requirements. "
                "Try increasing your budget or available time, adjusting group size, "
                "or relaxing category/facility filters."
            )
            if rejected_selected_notes:
                message = f"{base_msg} Note: {' '.join(rejected_selected_notes)}"
            else:
                message = base_msg
        else:
            relevant_count = sum(
                1
                for item in recommendations
                if item.interest_match_type in ("direct_match", "related_match")
            )
            fallback_count = sum(
                1 for item in recommendations if item.interest_match_type == "general_fallback"
            )
            if not any_travel_estimates_available:
                has_unknown_duration = any(
                    item.total_selected_duration_minutes is None for item in recommendations
                )
                duration_clause = (
                    "Stay duration is user-controlled and round-trip road travel estimates are unavailable."
                    if has_unknown_duration
                    else "Visit/offering durations fit your available time, but bidirectional road travel estimates are unavailable."
                )
                message = (
                    f"Found {len(recommendations)} conditional {dataset_origin_label}venue match(es) for '{request.location}'. "
                    f"{duration_clause}"
                )
            else:
                message = (
                    f"Found {len(recommendations)} {dataset_origin_label}venue recommendation(s) for '{request.location}' "
                    "with road-route distance and travel-time estimates (not live traffic predictions)."
                )

            if request.interests:
                requested_joined = ", ".join(request.interests)
                if relevant_count == 0:
                    message += (
                        f" No direct or related matches were found for ({requested_joined}) within your selected filters; "
                        f"showing {fallback_count} general fallback venue(s) in the area only (they do not match your requested interest)."
                    )
                elif fallback_count > 0:
                    message += (
                        f" Ranked {relevant_count} direct/related match(es) first; "
                        f"{fallback_count} general fallback venue(s) do not match ({requested_joined})."
                    )

            unknown_weather_returned = sum(
                1 for item in recommendations if not item.venue.weather_suitability
            )
            if concrete_weather_active and unknown_weather_returned > 0 and weather_ctx.condition is not None:
                message += (
                    f" Note: weather suitability for '{weather_ctx.condition.value}' is unknown for "
                    f"{unknown_weather_returned} venue(s) (retained with unverified weather status and 0/5 weather points)."
                )

        extended_interest_matches.sort(
            key=lambda item: (
                item.distance_km
                if item.distance_km is not None
                else (
                    item.approximate_proximity_km
                    if item.approximate_proximity_km is not None
                    else 999999.0
                ),
                item.venue.id,
            )
        )

        return VenueRecommendationResponse(
            request_summary=request,
            weather_context=weather_ctx,
            travel_time_data_available=any_travel_estimates_available,
            surprise_me_applied=surprise_me_applied,
            total_matches=len(recommendations),
            recommendations=recommendations,
            excluded_interest_matches=excluded_interest_matches,
            extended_interest_matches=extended_interest_matches,
            message=message,
            contains_sample_data=contains_sample,
        )
