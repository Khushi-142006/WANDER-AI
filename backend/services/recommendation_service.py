"""
Rule-based recommendation engine for WANDER-AI Feature 1
("What Can I Do Right Now?" – Real-Time Context Engine).

This module uses explicit, transparent, deterministic rules (not machine learning)
to filter unsuitable activities and rank suitable matches from 0 to 100.

Scoring breakdown (100 points total):
- Interest match:          up to 40 points (neutral 20 if no interests supplied)
- Preferred category:      up to 20 points (neutral 10 if no category filter supplied)
- Weather suitability:     up to 20 points (20 live-verified, 15 user-supplied, 10 unavailable)
- Distance & travel-time:  up to 20 points (up to 20 verified routing, up to 15 straight-line, 10 unavailable)
"""

from dataclasses import dataclass
from typing import Literal, Optional

from data.loader import load_sample_activities
from models.schemas import (
    Activity,
    RecommendationRequest,
    RecommendationResponse,
    RecommendedActivity,
    WeatherCondition,
    WeatherContext,
)
from services.location_service import DistanceResult, LocationService
from services.weather_service import WeatherService

# Explicit documented rule-based scoring weights (total = 100.0)
WEIGHT_INTEREST = 40.0
WEIGHT_CATEGORY = 20.0
WEIGHT_WEATHER = 20.0
WEIGHT_DISTANCE = 20.0


@dataclass
class _EvaluatedLocation:
    """Internal result of distance and complete-outing time checks for one activity."""

    fits_constraints: bool
    distance_km: Optional[float]
    distance_type: Literal["straight_line_haversine", "road_routing", "unavailable"]
    travel_time_status: Literal["verified", "unavailable"]
    time_fit_status: Literal["confirmed_complete_outing", "conditional_activity_only"]
    round_trip_travel_minutes: Optional[int]
    total_outing_minutes: Optional[int]
    score: float
    reason: str


class RecommendationService:
    """Filters and ranks activities using transparent rule-based context checks."""

    def __init__(
        self,
        activities: Optional[list[Activity]] = None,
        weather_service: Optional[WeatherService] = None,
        location_service: Optional[LocationService] = None,
    ) -> None:
        self._activities = activities
        self.weather_service = weather_service or WeatherService()
        self.location_service = location_service or LocationService()

    def _get_activities(self) -> list[Activity]:
        """Return injected activities (for testing) or load the validated sample dataset."""
        if self._activities is not None:
            return self._activities
        return load_sample_activities()

    def _resolve_weather_context(self, request: RecommendationRequest) -> WeatherContext:
        """
        Determine weather context using Stage 4 WeatherService first, then optional
        user-supplied weather, or report weather as explicitly unavailable.
        """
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
    def _is_weather_suitable(
        activity: Activity,
        weather_ctx: WeatherContext,
    ) -> bool:
        """Check weather suitability when weather is known; keep when unavailable."""
        if not weather_ctx.available or weather_ctx.condition is None:
            return True
        if weather_ctx.condition == WeatherCondition.ANY:
            return True
        return (
            WeatherCondition.ANY in activity.weather_suitability
            or weather_ctx.condition in activity.weather_suitability
        )

    @staticmethod
    def _score_weather(weather_ctx: WeatherContext) -> tuple[float, Literal["live_verified", "user_supplied", "unavailable"], str]:
        """Compute weather score component and status label without inventing weather."""
        if weather_ctx.status == "live" and weather_ctx.condition is not None:
            return (
                WEIGHT_WEATHER,
                "live_verified",
                f"Verified suitable for live '{weather_ctx.condition.value}' weather.",
            )
        if weather_ctx.status == "user_supplied" and weather_ctx.condition is not None:
            return (
                15.0,
                "user_supplied",
                f"Matches user-supplied '{weather_ctx.condition.value}' weather (live Weather API not connected).",
            )
        return (
            10.0,
            "unavailable",
            "Weather suitability unverified (live weather information unavailable).",
        )

    @staticmethod
    def _score_interests(activity: Activity, interests: list[str]) -> tuple[float, str]:
        """Compute rule-based interest score (up to 40 points) and explanation."""
        if not interests:
            return (
                WEIGHT_INTEREST / 2.0,
                "No specific interests selected; neutral interest baseline applied.",
            )

        activity_tags = set(activity.interest_tags)
        matched = [tag for tag in interests if tag in activity_tags]
        if not matched:
            return (
                0.0,
                "No direct interest tag overlap, but satisfies your core time, budget, and group filters.",
            )

        score = round((len(matched) / len(interests)) * WEIGHT_INTEREST, 2)
        return (score, f"Matches your interests: {', '.join(matched)}.")

    @staticmethod
    def _score_category(activity: Activity, request: RecommendationRequest) -> tuple[float, str]:
        """Compute category score (up to 20 points)."""
        if request.preferred_categories:
            return (
                WEIGHT_CATEGORY,
                f"Matches selected category '{activity.category.value}'.",
            )
        return (
            WEIGHT_CATEGORY / 2.0,
            f"Category '{activity.category.value}' included (all categories searched).",
        )

    def _evaluate_location_and_time(
        self,
        activity: Activity,
        request: RecommendationRequest,
    ) -> _EvaluatedLocation:
        """
        Check radius and complete-outing time (outbound + activity + return).

        Only marks 'confirmed_complete_outing' when reliable road travel time
        is available and fits within available_time_minutes.
        """
        route_result: DistanceResult = self.location_service.get_route_distance_and_time(
            origin=request.coordinates,
            destination=activity.coordinates,
        )

        if (
            route_result.available
            and route_result.road_distance_km is not None
            and route_result.estimated_travel_time_minutes is not None
        ):
            if route_result.road_distance_km > request.max_distance_km:
                return _EvaluatedLocation(
                    fits_constraints=False,
                    distance_km=route_result.road_distance_km,
                    distance_type="road_routing",
                    travel_time_status="verified",
                    time_fit_status="confirmed_complete_outing",
                    round_trip_travel_minutes=route_result.estimated_travel_time_minutes * 2,
                    total_outing_minutes=None,
                    score=0.0,
                    reason="Excluded: road distance exceeds max_distance_km.",
                )

            round_trip = route_result.estimated_travel_time_minutes * 2
            total_outing = activity.estimated_duration_minutes + round_trip
            if total_outing > request.available_time_minutes:
                return _EvaluatedLocation(
                    fits_constraints=False,
                    distance_km=route_result.road_distance_km,
                    distance_type="road_routing",
                    travel_time_status="verified",
                    time_fit_status="confirmed_complete_outing",
                    round_trip_travel_minutes=round_trip,
                    total_outing_minutes=total_outing,
                    score=0.0,
                    reason="Excluded: outbound + activity + return travel exceeds available time.",
                )

            proximity_ratio = max(0.0, 1.0 - (route_result.road_distance_km / max(request.max_distance_km, 0.1)))
            distance_score = round(max(5.0, WEIGHT_DISTANCE * proximity_ratio), 2)
            return _EvaluatedLocation(
                fits_constraints=True,
                distance_km=route_result.road_distance_km,
                distance_type="road_routing",
                travel_time_status="verified",
                time_fit_status="confirmed_complete_outing",
                round_trip_travel_minutes=round_trip,
                total_outing_minutes=total_outing,
                score=distance_score,
                reason=(
                    f"Confirmed complete outing ({total_outing} min total = "
                    f"{activity.estimated_duration_minutes} min activity + {round_trip} min round-trip travel) "
                    f"at {route_result.road_distance_km} km road distance."
                ),
            )

        # Fallback when road routing is unavailable: check verified straight-line distance if present,
        # and mark travel time explicitly as unverified (conditional match only).
        straight_result = self.location_service.calculate_straight_line_distance(
            origin=request.coordinates,
            destination=activity.coordinates,
        )
        if straight_result.available and straight_result.straight_line_distance_km is not None:
            straight_km = straight_result.straight_line_distance_km
            if straight_km > request.max_distance_km:
                return _EvaluatedLocation(
                    fits_constraints=False,
                    distance_km=straight_km,
                    distance_type="straight_line_haversine",
                    travel_time_status="unavailable",
                    time_fit_status="conditional_activity_only",
                    round_trip_travel_minutes=None,
                    total_outing_minutes=None,
                    score=0.0,
                    reason="Excluded: straight-line distance exceeds max_distance_km.",
                )

            proximity_ratio = max(0.0, 1.0 - (straight_km / max(request.max_distance_km, 0.1)))
            distance_score = round(max(4.0, 15.0 * proximity_ratio), 2)
            return _EvaluatedLocation(
                fits_constraints=True,
                distance_km=straight_km,
                distance_type="straight_line_haversine",
                travel_time_status="unavailable",
                time_fit_status="conditional_activity_only",
                round_trip_travel_minutes=None,
                total_outing_minutes=None,
                score=distance_score,
                reason=(
                    f"Conditional match: {activity.estimated_duration_minutes} min activity fits "
                    f"available time and straight-line distance is {straight_km} km, "
                    "but road travel time is unverified."
                ),
            )

        return _EvaluatedLocation(
            fits_constraints=True,
            distance_km=None,
            distance_type="unavailable",
            travel_time_status="unavailable",
            time_fit_status="conditional_activity_only",
            round_trip_travel_minutes=None,
            total_outing_minutes=None,
            score=WEIGHT_DISTANCE / 2.0,
            reason=(
                f"Conditional match: {activity.estimated_duration_minutes} min activity fits "
                "available time, but distance and round-trip travel time are unverified."
            ),
        )

    def recommend(self, request: RecommendationRequest) -> RecommendationResponse:
        """Filter unsuitable activities and return rule-based ranked recommendations."""
        activities = self._get_activities()
        weather_ctx = self._resolve_weather_context(request)
        weather_score, weather_status, weather_reason = self._score_weather(weather_ctx)

        recommendations: list[RecommendedActivity] = []
        any_travel_verified = False

        for activity in activities:
            # 1. Hard filter: per-person budget
            if activity.estimated_cost > request.budget:
                continue

            # 2. Hard filter: activity duration alone (cannot exceed available time)
            if activity.estimated_duration_minutes > request.available_time_minutes:
                continue

            # 3. Hard filter: group size capacity
            if not (activity.min_group_size <= request.group_size <= activity.max_group_size):
                continue

            # 4. Hard filter: preferred categories (when provided)
            if request.preferred_categories and activity.category not in request.preferred_categories:
                continue

            # 5. Hard filter: weather suitability (only when weather is known)
            if not self._is_weather_suitable(activity, weather_ctx):
                continue

            # 6. Hard filter + evaluation: distance & verified complete-outing travel time
            loc_eval = self._evaluate_location_and_time(activity, request)
            if not loc_eval.fits_constraints:
                continue

            if loc_eval.travel_time_status == "verified":
                any_travel_verified = True

            interest_score, interest_reason = self._score_interests(activity, request.interests)
            category_score, category_reason = self._score_category(activity, request)

            total_score = round(
                min(100.0, interest_score + category_score + weather_score + loc_eval.score),
                2,
            )
            group_cost = round(activity.estimated_cost * request.group_size, 2)

            reasons = [
                f"Fits per-person budget ({activity.estimated_cost:g} {activity.currency}; "
                f"group total for {request.group_size}: {group_cost:g} {activity.currency}).",
                f"Suitable for group size {request.group_size} (capacity {activity.min_group_size}-{activity.max_group_size}).",
                loc_eval.reason,
                interest_reason,
                category_reason,
                weather_reason,
            ]
            if activity.is_sample_data:
                reasons.append("Sample/demo record: verify real-world hours, prices, and availability before visiting.")

            activity_data = activity.model_dump()
            activity_data["distance_km"] = loc_eval.distance_km

            recommendations.append(
                RecommendedActivity(
                    **activity_data,
                    match_score=total_score,
                    estimated_group_cost=group_cost,
                    travel_time_status=loc_eval.travel_time_status,
                    time_fit_status=loc_eval.time_fit_status,
                    estimated_round_trip_travel_minutes=loc_eval.round_trip_travel_minutes,
                    total_outing_minutes=loc_eval.total_outing_minutes,
                    distance_type=loc_eval.distance_type,
                    weather_data_status=weather_status,
                    suitability_reasons=reasons,
                )
            )

        # Deterministic ranking: highest score first, then lower cost, shorter duration, ID
        recommendations.sort(
            key=lambda item: (
                -item.match_score,
                item.estimated_cost,
                item.estimated_duration_minutes,
                item.id,
            )
        )

        contains_sample = any(item.is_sample_data for item in recommendations)
        if not recommendations:
            message = (
                "No activities matched all of your current requirements. "
                "Try increasing your budget or available time, adjusting group size, "
                "or clearing category filters."
            )
        elif not any_travel_verified:
            message = (
                f"Found {len(recommendations)} conditional sample match(es) for '{request.location}'. "
                "Activity durations fit your available time, but round-trip travel time is unverified "
                "because no Maps/routing provider is connected."
            )
        else:
            message = (
                f"Found {len(recommendations)} recommendation(s) for '{request.location}' "
                "ranked by rule-based context suitability."
            )

        return RecommendationResponse(
            request_summary=request,
            weather_context=weather_ctx,
            travel_time_data_available=any_travel_verified,
            total_matches=len(recommendations),
            recommendations=recommendations,
            message=message,
            contains_sample_data=contains_sample,
        )
