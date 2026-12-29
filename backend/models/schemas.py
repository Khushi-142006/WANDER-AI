"""
Pydantic data schemas for WANDER-AI Feature 1 ("What Can I Do Right Now?").

These models validate incoming requests from the frontend, activity records
from our dataset, and structured JSON responses sent back by FastAPI.
"""

from datetime import datetime
from decimal import Decimal
from enum import Enum
from typing import Annotated, Any, Literal, Optional
from urllib.parse import urlparse

from pydantic import BaseModel, Field, SkipValidation, field_validator, model_validator


class ActivityCategory(str, Enum):
    """The three supported Feature 1 recommendation categories."""

    ADVENTURE = "Adventure Finder"
    THEMED = "Themed Experience Finder"
    ACTIVITY = "Activity Finder"


class WeatherCondition(str, Enum):
    """Supported weather labels used for suitability matching."""

    SUNNY = "sunny"
    CLOUDY = "cloudy"
    RAINY = "rainy"
    WINDY = "windy"
    ANY = "any"


class AvailabilityStatus(str, Enum):
    """Availability status distinguishing sample placeholders from unknown live status."""

    SAMPLE_AVAILABLE = "sample_available"
    SAMPLE_LIMITED = "sample_limited"
    UNKNOWN = "unknown"


def _ensure_timezone_aware(value: Optional[datetime], field_name: str) -> Optional[datetime]:
    """Reject naive datetimes whenever a verification timestamp is provided."""
    if value is not None and (value.tzinfo is None or value.tzinfo.utcoffset(value) is None):
        raise ValueError(
            f"{field_name} must be timezone-aware (include a UTC offset or 'Z' suffix)."
        )
    return value


def _reject_sample_demo_sources(sources: list["SourceReference"], field_label: str) -> None:
    """Reject SourceReference entries marked sample_demo on real-world records."""
    for source in sources:
        if source.source_type == SourceType.SAMPLE_DEMO:
            raise ValueError(
                f"Real-world {field_label} cannot use SourceReference with source_type='sample_demo'."
            )


def _require_verified_provenance(
    is_verified: bool,
    sources: list["SourceReference"],
    last_verified_at: Optional[datetime],
    field_label: str,
) -> None:
    """Require independent sources and timezone-aware timestamp when claiming verified."""
    if not is_verified:
        return
    if not sources:
        raise ValueError(
            f"Verified real-world {field_label} requires at least one SourceReference in sources."
        )
    if last_verified_at is None:
        raise ValueError(
            f"Verified real-world {field_label} requires a timezone-aware last_verified_at timestamp."
        )


class SourceType(str, Enum):
    """Controlled provenance source categories for real-world and demo records."""

    OFFICIAL_WEBSITE = "official_website"
    GOVERNMENT_TOURISM = "government_tourism"
    VERIFIED_MAP_LISTING = "verified_map_listing"
    DIRECT_VENUE_CONTACT = "direct_venue_contact"
    OFFICIAL_BOOKING_PAGE = "official_booking_page"
    CURATED_DIRECTORY = "curated_directory"
    FIELD_SURVEY = "field_survey"
    SAMPLE_DEMO = "sample_demo"


class SourceReference(BaseModel):
    """Traceable provenance reference supporting a venue, offering, or specific fact."""

    source_name: str = Field(..., min_length=1, max_length=160)
    source_type: SourceType
    source_url: Optional[str] = Field(default=None, max_length=500)
    last_verified_at: Optional[datetime] = Field(
        default=None,
        description="Timezone-aware verification timestamp for this source.",
    )
    notes: Optional[str] = Field(default=None, max_length=400)

    @field_validator("source_name")
    @classmethod
    def validate_source_name(cls, value: str) -> str:
        """Trim surrounding whitespace and reject blank source names."""
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("source_name cannot be blank.")
        return cleaned

    @field_validator("source_url")
    @classmethod
    def validate_http_url(cls, value: Optional[str]) -> Optional[str]:
        """Accept only valid HTTP or HTTPS URLs when source_url is provided."""
        if value is None:
            return None
        cleaned = value.strip()
        if not cleaned:
            return None
        parsed = urlparse(cleaned)
        if parsed.scheme.lower() not in ("http", "https") or not parsed.netloc:
            raise ValueError("source_url must be a valid http or https URL.")
        return cleaned

    @field_validator("last_verified_at")
    @classmethod
    def validate_source_timestamp(cls, value: Optional[datetime]) -> Optional[datetime]:
        """Require timezone-aware verification timestamps when supplied."""
        return _ensure_timezone_aware(value, "last_verified_at")

    @field_validator("notes")
    @classmethod
    def clean_notes(cls, value: Optional[str]) -> Optional[str]:
        """Trim optional notes and collapse whitespace-only strings to None."""
        if value is None:
            return None
        return value.strip() or None


class LocationDetails(BaseModel):
    """Optional structured address and regional hierarchy for real-world venues."""

    address: Optional[str] = Field(default=None, max_length=300)
    locality: Optional[str] = Field(default=None, max_length=120)
    taluk: Optional[str] = Field(default=None, max_length=120)
    district: Optional[str] = Field(default=None, max_length=120)
    state: Optional[str] = Field(default=None, max_length=120)
    pincode: Optional[str] = Field(default=None, max_length=20)

    @field_validator("address", "locality", "taluk", "district", "state", "pincode")
    @classmethod
    def clean_location_fields(cls, value: Optional[str]) -> Optional[str]:
        """Trim optional location fields and collapse blank strings to None."""
        if value is None:
            return None
        return value.strip() or None


class Coordinates(BaseModel):
    """Geographic coordinates, explicitly marked as verified or unverified."""

    latitude: float = Field(..., ge=-90.0, le=90.0, description="Latitude in decimal degrees.")
    longitude: float = Field(..., ge=-180.0, le=180.0, description="Longitude in decimal degrees.")
    is_verified: bool = Field(
        default=False,
        description="True only when coordinates come from a verified location source.",
    )
    sources: list[SourceReference] = Field(default_factory=list)
    last_verified_at: Optional[datetime] = Field(
        default=None,
        description="Timezone-aware timestamp when these coordinates were verified.",
    )

    @field_validator("last_verified_at")
    @classmethod
    def validate_coordinate_timestamp(cls, value: Optional[datetime]) -> Optional[datetime]:
        """Require timezone-aware datetime when last_verified_at is supplied."""
        return _ensure_timezone_aware(value, "last_verified_at")


class Activity(BaseModel):
    """Schema representing a single tourism activity record."""

    id: str = Field(..., min_length=3, max_length=40, description="Unique activity identifier.")
    name: str = Field(..., min_length=2, max_length=120, description="Display name of the activity.")
    category: ActivityCategory = Field(..., description="One of the three Feature 1 finder categories.")
    description: str = Field(..., min_length=10, max_length=500, description="Short summary of the activity.")
    location: str = Field(..., min_length=2, max_length=120, description="Area or neighborhood name.")
    coordinates: Optional[Coordinates] = Field(
        default=None,
        description="Optional coordinates; left as null unless verified.",
    )
    estimated_cost: float = Field(
        ...,
        ge=0.0,
        description="Estimated cost per person (0 means free). Sample/demo unless verified.",
    )
    currency: str = Field(default="INR", min_length=3, max_length=5, description="ISO currency code.")
    estimated_duration_minutes: int = Field(
        ...,
        gt=0,
        le=1440,
        description="Estimated time needed to complete the activity in minutes.",
    )
    min_group_size: int = Field(..., ge=1, description="Minimum recommended participants.")
    max_group_size: int = Field(..., ge=1, description="Maximum recommended participants.")
    interest_tags: list[str] = Field(
        ...,
        min_length=1,
        description="Normalized lowercase tags describing themes and interests.",
    )
    weather_suitability: list[WeatherCondition] = Field(
        ...,
        min_length=1,
        description="Weather conditions under which this activity is suitable.",
    )
    indoor: bool = Field(..., description="True if the activity is primarily indoors.")
    opening_hours: Optional[str] = Field(
        default=None,
        description="Operating hours when known; null if unverified or unknown.",
    )
    availability_status: AvailabilityStatus = Field(
        default=AvailabilityStatus.UNKNOWN,
        description="Current availability state (uses sample/unknown labels when not live).",
    )
    distance_km: Optional[float] = Field(
        default=None,
        ge=0.0,
        description="Distance from user in kilometers when computed; null when unavailable.",
    )
    is_sample_data: bool = Field(
        default=True,
        description="Clearly marks whether this record is sample/demo data.",
    )
    data_source: str = Field(
        default="sample_demo_data",
        description="Origin label of the record (e.g. 'sample_demo_data').",
    )

    @field_validator("id", "name", "description", "location", "currency")
    @classmethod
    def strip_required_text(cls, value: str) -> str:
        """Trim surrounding whitespace and reject blank strings."""
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Field cannot be empty or whitespace only.")
        return cleaned

    @field_validator("interest_tags")
    @classmethod
    def normalize_interest_tags(cls, tags: list[str]) -> list[str]:
        """Normalize interest tags to lowercase and drop empty entries."""
        cleaned = [tag.strip().lower() for tag in tags if tag and tag.strip()]
        if not cleaned:
            raise ValueError("At least one non-empty interest tag is required.")
        return cleaned

    @model_validator(mode="after")
    def validate_group_range(self) -> "Activity":
        """Ensure max_group_size is greater than or equal to min_group_size."""
        if self.max_group_size < self.min_group_size:
            raise ValueError("max_group_size must be greater than or equal to min_group_size.")
        return self


class RecommendationRequest(BaseModel):
    """Incoming user context payload from the React frontend."""

    location: str = Field(
        ...,
        min_length=2,
        max_length=120,
        description="User's current area, city, or landmark.",
    )
    coordinates: Optional[Coordinates] = Field(
        default=None,
        description="Optional user coordinates if shared by the client.",
    )
    available_time_minutes: int = Field(
        ...,
        gt=0,
        le=1440,
        description="Free time the user currently has in minutes (1 to 1440).",
    )
    budget: float = Field(
        ...,
        ge=0.0,
        description="Maximum budget per person in INR (0 allows free activities).",
    )
    group_size: int = Field(
        ...,
        ge=1,
        le=50,
        description="Number of people in the user's group.",
    )
    interests: list[str] = Field(
        default_factory=list,
        description="Optional list of user interests (e.g. ['nature', 'photography']).",
    )
    preferred_categories: list[ActivityCategory] = Field(
        default_factory=list,
        description="Optional filter for Adventure, Themed Experience, or Activity Finder.",
    )
    max_distance_km: float = Field(
        default=15.0,
        gt=0.0,
        le=200.0,
        description="Preferred search radius in kilometers.",
    )
    weather_condition: Optional[WeatherCondition] = Field(
        default=None,
        description="Optional weather input; external weather service or fallback is used when omitted.",
    )

    @field_validator("location")
    @classmethod
    def validate_location_not_blank(cls, value: str) -> str:
        """Ensure location is not just whitespace."""
        cleaned = value.strip()
        if len(cleaned) < 2:
            raise ValueError("location must contain at least 2 non-whitespace characters.")
        return cleaned

    @field_validator("interests")
    @classmethod
    def clean_interests(cls, values: list[str]) -> list[str]:
        """Normalize user interests to lowercase and remove blank items."""
        return [item.strip().lower() for item in values if item and item.strip()]


class WeatherContext(BaseModel):
    """Describes the weather context used during recommendation and its data source."""

    available: bool = Field(
        default=False,
        description="True when live or user-supplied weather condition is available.",
    )
    status: Literal["live", "user_supplied", "unavailable"] = Field(
        default="unavailable",
        description="Indicates whether weather is live, user-supplied, or unavailable.",
    )
    condition: Optional[WeatherCondition] = Field(
        default=None,
        description="Weather condition applied to recommendations, or null when unavailable.",
    )
    is_live_data: bool = Field(
        default=False,
        description="True only when fetched from a live Weather API.",
    )
    source: str = Field(
        default="unavailable",
        description="Identifies whether weather came from a live API, user input, or is unavailable.",
    )
    note: str = Field(
        default="External weather service is not connected.",
        description="Human-readable explanation of the weather data source.",
    )


class RecommendedActivity(Activity):
    """Activity enriched with ranking score, cost/time breakdown, and suitability reasons."""

    match_score: float = Field(
        ...,
        ge=0.0,
        le=100.0,
        description="Rule-based suitability score from 0 to 100 computed by the context engine.",
    )
    estimated_group_cost: float = Field(
        ...,
        ge=0.0,
        description="Estimated total cost for the entire group (estimated_cost * group_size).",
    )
    travel_time_status: Literal["verified", "unavailable"] = Field(
        default="unavailable",
        description="Whether road travel time was verified by a Maps/routing provider.",
    )
    time_fit_status: Literal["confirmed_complete_outing", "conditional_activity_only"] = Field(
        default="conditional_activity_only",
        description=(
            "confirmed_complete_outing only when outbound + activity + return travel fits; "
            "conditional_activity_only when activity duration fits but travel time is unverified."
        ),
    )
    estimated_round_trip_travel_minutes: Optional[int] = Field(
        default=None,
        ge=0,
        description="Verified outbound + return travel minutes when routing is available.",
    )
    total_outing_minutes: Optional[int] = Field(
        default=None,
        ge=0,
        description="Verified round-trip travel + activity duration in minutes when available.",
    )
    distance_type: Literal["straight_line_haversine", "road_routing", "unavailable"] = Field(
        default="unavailable",
        description="Indicates how distance_km was obtained, or 'unavailable'.",
    )
    weather_data_status: Literal["live_verified", "user_supplied", "unavailable"] = Field(
        default="unavailable",
        description="Whether weather suitability was checked against live, user-supplied, or unavailable data.",
    )
    suitability_reasons: list[str] = Field(
        default_factory=list,
        description="Clear explanations of why this activity fits and any unverified conditions.",
    )


class RecommendationResponse(BaseModel):
    """Structured response returned to the React frontend for Feature 1."""

    request_summary: RecommendationRequest
    weather_context: WeatherContext
    travel_time_data_available: bool = Field(
        default=False,
        description="True when verified routing travel-time data was available for matching.",
    )
    total_matches: int = Field(..., ge=0)
    recommendations: list[RecommendedActivity] = Field(default_factory=list)
    message: str
    contains_sample_data: bool = Field(
        default=True,
        description="True when any returned activity comes from sample/demo data.",
    )


class ActivityListResponse(BaseModel):
    """Response schema for listing available activities."""

    total: int = Field(..., ge=0)
    contains_sample_data: bool = True
    activities: list[Activity] = Field(default_factory=list)


# =============================================================================
# Stage 8A: Venue + Offering Redesigned Schemas (Additive & Backward-Compatible)
# =============================================================================


class DiscoveryCategory(str, Enum):
    """Updated four discovery categories for WANDER-AI Feature 1."""

    NATURE_AND_TOURIST = "Nature & Tourist Places"
    FOOD_AND_CAFES = "Food & Cafés"
    ADVENTURE_AND_FUN = "Adventure & Fun"
    UNIQUE_EXPERIENCES = "Unique Experiences"


class PlaceType(str, Enum):
    """Physical venue/place classification, separate from user browsing categories."""

    WATERFALL = "waterfall"
    VIEWPOINT = "viewpoint"
    TEMPLE = "temple"
    HERITAGE_SITE = "heritage_site"
    BOTANICAL_GARDEN = "botanical_garden"
    CAFE = "cafe"
    RESTAURANT = "restaurant"
    ADVENTURE_PARK = "adventure_park"
    RIDING_CENTRE = "riding_centre"
    CLIMBING_GYM = "climbing_gym"
    POTTERY_STUDIO = "pottery_studio"
    PLANETARIUM = "planetarium"
    LAKEFRONT = "lakefront"
    MULTI_EXPERIENCE_VENUE = "multi_experience_venue"


class OfferingType(str, Enum):
    """Specific activity, experience, or service offered at a venue."""

    ENTRY = "entry"
    FOOD = "food"
    BOARD_GAMES = "board_games"
    HORSE_RIDING = "horse_riding"
    GO_KARTING = "go_karting"
    KAYAKING = "kayaking"
    CLIMBING = "climbing"
    CYCLING = "cycling"
    PC_GAMING = "pc_gaming"
    CONSOLE_GAMING = "console_gaming"
    SIM_RACING = "sim_racing"
    BILLIARDS_POOL = "billiards_pool"
    WORKSHOP = "workshop"
    GUIDED_TOUR = "guided_tour"
    SHOW_EXHIBIT = "show_exhibit"


class VerificationStatus(str, Enum):
    """Distinguishes verified real-world data from unverified, unknown, and demo data."""

    VERIFIED = "verified"
    UNVERIFIED = "unverified"
    UNKNOWN = "unknown"
    SAMPLE_DEMO = "sample_demo"


class PricingUnit(str, Enum):
    """Pricing unit for venue entry charges and individual offerings."""

    FREE = "free"
    PER_PERSON = "per_person"
    PER_GROUP = "per_group"
    PER_TABLE = "per_table"
    PER_HOUR = "per_hour"
    FLAT_FEE = "flat_fee"
    UNKNOWN = "unknown"


def _validate_unique_categories(
    categories: list[DiscoveryCategory],
) -> list[DiscoveryCategory]:
    """Reject duplicate DiscoveryCategory entries in a list."""
    if len(set(categories)) != len(categories):
        raise ValueError("discovery_categories must not contain duplicate values.")
    return categories


def _clean_string_list(values: list[str]) -> list[str]:
    """Trim whitespace, lowercase or preserve non-empty items, and deduplicate."""
    seen: set[str] = set()
    result: list[str] = []
    for raw in values:
        cleaned = raw.strip()
        if cleaned and cleaned not in seen:
            seen.add(cleaned)
            result.append(cleaned)
    return result


class PriceInfo(BaseModel):
    """Monetary price representation using Decimal, distinguishing free from unknown."""

    pricing_unit: PricingUnit
    amount: Optional[Decimal] = Field(default=None, ge=Decimal("0"))
    currency: str = Field(default="INR", min_length=3, max_length=5)
    unit_capacity: Optional[int] = Field(
        default=None,
        ge=1,
        description="Max people covered by one table/group unit (required for per_table).",
    )
    hourly_scope: Optional[Literal["per_person", "per_group", "per_table"]] = Field(
        default=None,
        description="Required when pricing_unit is per_hour; must be null otherwise.",
    )
    hourly_rounding: Literal["ceil_hour", "exact_pro_rata"] = Field(
        default="ceil_hour",
        description="Defines whether partial hours round up to full hours or bill pro-rata.",
    )
    verification_status: VerificationStatus = VerificationStatus.UNKNOWN
    price_note: Optional[str] = None
    sources: list[SourceReference] = Field(default_factory=list)
    last_verified_at: Optional[datetime] = Field(
        default=None,
        description="Timezone-aware timestamp when this pricing fact was checked.",
    )

    @field_validator("last_verified_at")
    @classmethod
    def validate_price_timestamp(cls, value: Optional[datetime]) -> Optional[datetime]:
        """Require timezone-aware datetime when last_verified_at is supplied."""
        return _ensure_timezone_aware(value, "last_verified_at")

    @field_validator("currency")
    @classmethod
    def clean_currency(cls, value: str) -> str:
        """Trim currency code and reject blank values."""
        cleaned = value.strip().upper()
        if not cleaned:
            raise ValueError("currency cannot be blank.")
        return cleaned

    @model_validator(mode="after")
    def validate_pricing_rules(self) -> "PriceInfo":
        """Enforce strict invariants for free, unknown, shared, and hourly pricing."""
        unit = self.pricing_unit

        if unit == PricingUnit.UNKNOWN:
            if self.amount is not None:
                raise ValueError("Unknown price must have amount=None (never treat unknown as 0).")
            if self.verification_status != VerificationStatus.UNKNOWN:
                raise ValueError("Unknown pricing_unit requires verification_status='unknown'.")
            if self.hourly_scope is not None or self.unit_capacity is not None:
                raise ValueError("Unknown price cannot set hourly_scope or unit_capacity.")
            return self

        if self.verification_status == VerificationStatus.UNKNOWN:
            raise ValueError(
                "verification_status='unknown' is only valid when pricing_unit='unknown'."
            )

        if unit == PricingUnit.FREE:
            if self.amount is None or self.amount != Decimal("0"):
                raise ValueError("Free pricing_unit requires amount equal to 0.")
            if self.hourly_scope is not None or self.unit_capacity is not None:
                raise ValueError("Free pricing_unit cannot set hourly_scope or unit_capacity.")
            return self

        if self.amount is None or self.amount <= Decimal("0"):
            raise ValueError(
                f"Paid pricing_unit '{unit.value}' requires a Decimal amount greater than 0 "
                "(use pricing_unit='free' for zero-cost items)."
            )

        if unit == PricingUnit.PER_HOUR:
            if self.hourly_scope is None:
                raise ValueError("hourly_scope is required when pricing_unit is 'per_hour'.")
            if self.hourly_scope == "per_table" and self.unit_capacity is None:
                raise ValueError("unit_capacity is required when hourly_scope is 'per_table'.")
            if self.hourly_scope == "per_person" and self.unit_capacity is not None:
                raise ValueError("unit_capacity must be null when hourly_scope is 'per_person'.")
            return self

        if self.hourly_scope is not None:
            raise ValueError("hourly_scope is only allowed when pricing_unit is 'per_hour'.")

        if unit == PricingUnit.PER_TABLE and self.unit_capacity is None:
            raise ValueError("unit_capacity is required when pricing_unit is 'per_table'.")

        if unit in (PricingUnit.PER_PERSON, PricingUnit.FLAT_FEE) and self.unit_capacity is not None:
            raise ValueError(f"unit_capacity must be null for pricing_unit '{unit.value}'.")

        return self


class OpeningHoursInfo(BaseModel):
    """Normal venue operating schedule, kept separate from temporary closures."""

    schedule_text: Optional[str] = None
    verification_status: VerificationStatus = VerificationStatus.UNKNOWN
    sources: list[SourceReference] = Field(default_factory=list)
    last_verified_at: Optional[datetime] = Field(
        default=None,
        description="Timezone-aware timestamp when opening hours were checked.",
    )

    @field_validator("last_verified_at")
    @classmethod
    def validate_hours_timestamp(cls, value: Optional[datetime]) -> Optional[datetime]:
        """Require timezone-aware datetime when last_verified_at is supplied."""
        return _ensure_timezone_aware(value, "last_verified_at")

    @model_validator(mode="after")
    def validate_schedule_verification(self) -> "OpeningHoursInfo":
        """Ensure unknown status and missing schedule text stay consistent."""
        if self.schedule_text is not None:
            cleaned = self.schedule_text.strip()
            self.schedule_text = cleaned or None

        if self.schedule_text is None and self.verification_status != VerificationStatus.UNKNOWN:
            raise ValueError("Missing schedule_text requires verification_status='unknown'.")
        if self.schedule_text is not None and self.verification_status == VerificationStatus.UNKNOWN:
            raise ValueError("verification_status='unknown' requires schedule_text=None.")
        return self


class OperationalStatusInfo(BaseModel):
    """Temporary or seasonal venue closure status, separate from opening hours."""

    status: Literal["open_normally", "temporarily_closed", "seasonally_closed", "unknown"] = "unknown"
    verification_status: VerificationStatus = VerificationStatus.UNKNOWN
    reason: Optional[str] = None
    sources: list[SourceReference] = Field(default_factory=list)
    last_verified_at: Optional[datetime] = Field(
        default=None,
        description="Timezone-aware timestamp when operational status was checked.",
    )

    @field_validator("last_verified_at")
    @classmethod
    def validate_operational_timestamp(cls, value: Optional[datetime]) -> Optional[datetime]:
        """Require timezone-aware datetime when last_verified_at is supplied."""
        return _ensure_timezone_aware(value, "last_verified_at")

    @model_validator(mode="after")
    def validate_operational_status(self) -> "OperationalStatusInfo":
        """Prevent unknown status from claiming live state and vice versa."""
        if self.status == "unknown" and self.verification_status != VerificationStatus.UNKNOWN:
            raise ValueError("status='unknown' requires verification_status='unknown'.")
        if self.status != "unknown" and self.verification_status == VerificationStatus.UNKNOWN:
            raise ValueError("Non-unknown operational status cannot use verification_status='unknown'.")
        return self


class OfferingAvailabilityInfo(BaseModel):
    """Offering/session availability, kept separate from venue opening hours."""

    status: Literal[
        "sample_available",
        "sample_limited",
        "confirmed_available",
        "sold_out",
        "unavailable",
        "unknown",
    ] = "unknown"
    verification_status: VerificationStatus = VerificationStatus.UNKNOWN
    booking_source: Optional[str] = None
    sources: list[SourceReference] = Field(default_factory=list)
    last_verified_at: Optional[datetime] = Field(
        default=None,
        description="Timezone-aware timestamp when availability was checked.",
    )

    @field_validator("last_verified_at")
    @classmethod
    def validate_availability_timestamp(cls, value: Optional[datetime]) -> Optional[datetime]:
        """Require timezone-aware datetime when last_verified_at is supplied."""
        return _ensure_timezone_aware(value, "last_verified_at")

    @model_validator(mode="after")
    def validate_booking_honesty(self) -> "OfferingAvailabilityInfo":
        """Never claim confirmed real-time availability from sample or unknown data."""
        if self.booking_source is not None:
            self.booking_source = self.booking_source.strip() or None

        if self.status == "unknown":
            if self.verification_status != VerificationStatus.UNKNOWN:
                raise ValueError("status='unknown' requires verification_status='unknown'.")
            return self

        if self.verification_status == VerificationStatus.UNKNOWN:
            raise ValueError("Non-unknown availability status requires non-unknown verification_status.")

        if self.status in ("sample_available", "sample_limited"):
            if self.verification_status != VerificationStatus.SAMPLE_DEMO:
                raise ValueError("Sample availability statuses require verification_status='sample_demo'.")

        if self.status == "confirmed_available":
            if self.verification_status != VerificationStatus.VERIFIED or not self.booking_source:
                raise ValueError(
                    "confirmed_available requires verification_status='verified' and a booking_source."
                )

        return self


class FacilityStatus(BaseModel):
    """Tri-state facility indicator ensuring unknown is never treated as yes or no."""

    available: Optional[bool] = None
    verification_status: VerificationStatus = VerificationStatus.UNKNOWN
    sources: list[SourceReference] = Field(default_factory=list)
    last_verified_at: Optional[datetime] = Field(
        default=None,
        description="Timezone-aware timestamp when this facility attribute was checked.",
    )

    @field_validator("last_verified_at")
    @classmethod
    def validate_facility_timestamp(cls, value: Optional[datetime]) -> Optional[datetime]:
        """Require timezone-aware datetime when last_verified_at is supplied."""
        return _ensure_timezone_aware(value, "last_verified_at")

    @model_validator(mode="after")
    def validate_tri_state(self) -> "FacilityStatus":
        """Ensure unknown facility status always has available=None."""
        if self.available is None and self.verification_status != VerificationStatus.UNKNOWN:
            raise ValueError("available=None requires verification_status='unknown'.")
        if self.available is not None and self.verification_status == VerificationStatus.UNKNOWN:
            raise ValueError("Boolean available value cannot use verification_status='unknown'.")
        return self


class VenueFacilities(BaseModel):
    """Structured venue facility attributes with explicit verification states."""

    pet_friendly: FacilityStatus = Field(default_factory=FacilityStatus)
    wheelchair_accessible: FacilityStatus = Field(default_factory=FacilityStatus)
    parking_available: FacilityStatus = Field(default_factory=FacilityStatus)
    wifi_available: FacilityStatus = Field(default_factory=FacilityStatus)
    outdoor_seating: FacilityStatus = Field(default_factory=FacilityStatus)


class VenueFacilityFilters(BaseModel):
    """Optional facility requirements supplied in VenueRecommendationRequest."""

    pet_friendly: Optional[bool] = None
    wheelchair_accessible: Optional[bool] = None
    parking_available: Optional[bool] = None
    wifi_available: Optional[bool] = None
    outdoor_seating: Optional[bool] = None


class Venue(BaseModel):
    """Physical place/venue schema supporting multi-category and venue-only visits."""

    id: str = Field(..., min_length=3, max_length=60)
    name: str = Field(..., min_length=2, max_length=140)
    place_type: PlaceType
    discovery_categories: list[DiscoveryCategory] = Field(..., min_length=1)
    description: str = Field(..., min_length=10, max_length=600)
    location: str = Field(..., min_length=2, max_length=120)
    location_details: Optional[LocationDetails] = None
    coordinates: Optional[Coordinates] = None
    indoor_outdoor: Literal["indoor", "outdoor", "mixed"]
    weather_suitability: Optional[list[WeatherCondition]] = Field(
        default=None,
        description="Known suitable weather conditions, or None when weather suitability is unknown.",
    )
    opening_hours: OpeningHoursInfo = Field(default_factory=OpeningHoursInfo)
    operational_status: OperationalStatusInfo = Field(default_factory=OperationalStatusInfo)
    entry_charge: PriceInfo
    facilities: VenueFacilities = Field(default_factory=VenueFacilities)
    supports_standalone_visit: bool = False
    estimated_visit_duration_minutes: Optional[int] = Field(default=None, gt=0, le=1440)
    min_group_size: int = Field(default=1, ge=1)
    max_group_size: Optional[int] = Field(default=None, ge=1)
    interest_tags: list[str] = Field(default_factory=list)
    geographical_area: Optional[str] = None
    alternate_names: list[str] = Field(default_factory=list)
    seasonal_availability: Optional[str] = None
    accessibility_info: Optional[str] = None
    geofence_geojson: Optional[dict[str, Any]] = None
    is_sample_data: bool = True
    verification_status: VerificationStatus = VerificationStatus.SAMPLE_DEMO
    data_source: str = "sample_demo_data"
    sources: list[SourceReference] = Field(default_factory=list)
    last_verified_at: Optional[datetime] = Field(
        default=None,
        description="Timezone-aware timestamp of the most recent venue verification.",
    )

    @field_validator("last_verified_at")
    @classmethod
    def validate_venue_timestamp(cls, value: Optional[datetime]) -> Optional[datetime]:
        """Require timezone-aware datetime when last_verified_at is supplied."""
        return _ensure_timezone_aware(value, "last_verified_at")

    @field_validator("id", "name", "description", "location", "data_source")
    @classmethod
    def strip_venue_text(cls, value: str) -> str:
        """Trim surrounding whitespace and reject blank strings."""
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Field cannot be empty or whitespace only.")
        return cleaned

    @field_validator("discovery_categories")
    @classmethod
    def validate_venue_categories(
        cls, categories: list[DiscoveryCategory]
    ) -> list[DiscoveryCategory]:
        """Disallow duplicate discovery categories on a venue."""
        return _validate_unique_categories(categories)

    @field_validator("interest_tags")
    @classmethod
    def normalize_venue_tags(cls, tags: list[str]) -> list[str]:
        """Normalize venue tags to unique lowercase values."""
        return _clean_string_list([t.lower() for t in tags])

    @model_validator(mode="after")
    def validate_venue_constraints(self) -> "Venue":
        """Validate standalone visit duration, weather suitability, group range, and provenance honesty."""
        if self.weather_suitability is not None and len(self.weather_suitability) == 0:
            raise ValueError(
                "weather_suitability cannot be an empty list; use None for unknown weather suitability."
            )

        if self.max_group_size is not None and self.max_group_size < self.min_group_size:
            raise ValueError("max_group_size must be greater than or equal to min_group_size.")

        if self.is_sample_data:
            if not self.weather_suitability:
                raise ValueError(
                    "Sample venue requires at least one entry in weather_suitability."
                )
            if self.supports_standalone_visit and self.estimated_visit_duration_minutes is None:
                raise ValueError(
                    "estimated_visit_duration_minutes is required when supports_standalone_visit is True."
                )
            if self.verification_status == VerificationStatus.VERIFIED:
                raise ValueError("Sample venue cannot claim verification_status='verified'.")
            if self.opening_hours.verification_status == VerificationStatus.VERIFIED:
                raise ValueError("Sample venue cannot claim verified live opening hours.")
            if self.operational_status.verification_status == VerificationStatus.VERIFIED:
                raise ValueError("Sample venue cannot claim verified live operational status.")
            if self.entry_charge.verification_status == VerificationStatus.VERIFIED:
                raise ValueError("Sample venue cannot claim verified live entry charges.")
        else:
            if self.verification_status == VerificationStatus.SAMPLE_DEMO:
                raise ValueError(
                    "Real-world venue (is_sample_data=False) cannot use verification_status='sample_demo'."
                )
            if self.data_source.strip().lower() == "sample_demo_data":
                raise ValueError(
                    "Real-world venue (is_sample_data=False) cannot use data_source='sample_demo_data'."
                )
            if (
                self.opening_hours.verification_status == VerificationStatus.SAMPLE_DEMO
                or self.operational_status.verification_status == VerificationStatus.SAMPLE_DEMO
                or self.entry_charge.verification_status == VerificationStatus.SAMPLE_DEMO
            ):
                raise ValueError(
                    "Real-world venue nested facts cannot use verification_status='sample_demo'."
                )

            _reject_sample_demo_sources(self.sources, "venue")
            _require_verified_provenance(
                self.verification_status == VerificationStatus.VERIFIED,
                self.sources,
                self.last_verified_at,
                "venue",
            )

            if self.coordinates is not None:
                _reject_sample_demo_sources(self.coordinates.sources, "coordinates")
                _require_verified_provenance(
                    self.coordinates.is_verified,
                    self.coordinates.sources,
                    self.coordinates.last_verified_at,
                    "coordinates",
                )

            for field_label, nested_fact in (
                ("opening_hours", self.opening_hours),
                ("operational_status", self.operational_status),
                ("entry_charge", self.entry_charge),
            ):
                _reject_sample_demo_sources(nested_fact.sources, field_label)
                _require_verified_provenance(
                    nested_fact.verification_status == VerificationStatus.VERIFIED,
                    nested_fact.sources,
                    nested_fact.last_verified_at,
                    field_label,
                )

            for facility_name in (
                "pet_friendly",
                "wheelchair_accessible",
                "parking_available",
                "wifi_available",
                "outdoor_seating",
            ):
                facility_status = getattr(self.facilities, facility_name)
                if facility_status.verification_status == VerificationStatus.SAMPLE_DEMO:
                    raise ValueError(
                        f"Real-world venue facility '{facility_name}' cannot use verification_status='sample_demo'."
                    )
                _reject_sample_demo_sources(facility_status.sources, f"facilities.{facility_name}")
                _require_verified_provenance(
                    facility_status.verification_status == VerificationStatus.VERIFIED,
                    facility_status.sources,
                    facility_status.last_verified_at,
                    f"facilities.{facility_name}",
                )

        return self


class Offering(BaseModel):
    """Individual activity, service, or experience offered at a specific Venue."""

    id: str = Field(..., min_length=3, max_length=60)
    venue_id: str = Field(..., min_length=3, max_length=60)
    name: str = Field(..., min_length=2, max_length=140)
    offering_type: OfferingType
    discovery_categories: list[DiscoveryCategory] = Field(..., min_length=1)
    description: str = Field(..., min_length=10, max_length=600)
    interest_tags: list[str] = Field(..., min_length=1)
    price_info: PriceInfo
    estimated_duration_minutes: int = Field(..., gt=0, le=1440)
    min_group_size: int = Field(default=1, ge=1)
    max_group_size: int = Field(default=20, ge=1)
    is_mandatory: bool = False
    availability: OfferingAvailabilityInfo = Field(default_factory=OfferingAvailabilityInfo)
    is_sample_data: bool = True
    verification_status: VerificationStatus = VerificationStatus.SAMPLE_DEMO
    data_source: str = "sample_demo_data"
    sources: list[SourceReference] = Field(default_factory=list)
    last_verified_at: Optional[datetime] = Field(
        default=None,
        description="Timezone-aware timestamp of the most recent offering verification.",
    )

    @field_validator("last_verified_at")
    @classmethod
    def validate_offering_timestamp(cls, value: Optional[datetime]) -> Optional[datetime]:
        """Require timezone-aware datetime when last_verified_at is supplied."""
        return _ensure_timezone_aware(value, "last_verified_at")

    @field_validator("id", "venue_id", "name", "description", "data_source")
    @classmethod
    def strip_offering_text(cls, value: str) -> str:
        """Trim surrounding whitespace and reject blank strings."""
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Field cannot be empty or whitespace only.")
        return cleaned

    @field_validator("discovery_categories")
    @classmethod
    def validate_offering_categories(
        cls, categories: list[DiscoveryCategory]
    ) -> list[DiscoveryCategory]:
        """Disallow duplicate discovery categories on an offering."""
        return _validate_unique_categories(categories)

    @field_validator("interest_tags")
    @classmethod
    def normalize_offering_tags(cls, tags: list[str]) -> list[str]:
        """Normalize offering interest tags and require at least one non-empty tag."""
        cleaned = _clean_string_list([t.lower() for t in tags])
        if not cleaned:
            raise ValueError("At least one non-empty interest tag is required.")
        return cleaned

    @model_validator(mode="after")
    def validate_offering_constraints(self) -> "Offering":
        """Validate group bounds and enforce provenance honesty for sample/real offerings."""
        if self.max_group_size < self.min_group_size:
            raise ValueError("max_group_size must be greater than or equal to min_group_size.")

        if self.is_sample_data:
            if self.verification_status == VerificationStatus.VERIFIED:
                raise ValueError("Sample offering cannot claim verification_status='verified'.")
            if self.price_info.verification_status == VerificationStatus.VERIFIED:
                raise ValueError("Sample offering cannot claim verified live pricing.")
            if (
                self.availability.verification_status == VerificationStatus.VERIFIED
                or self.availability.status == "confirmed_available"
            ):
                raise ValueError(
                    "Sample offering cannot claim verified or confirmed real-time booking availability."
                )
        else:
            if self.verification_status == VerificationStatus.SAMPLE_DEMO:
                raise ValueError(
                    "Real-world offering (is_sample_data=False) cannot use verification_status='sample_demo'."
                )
            if self.data_source.strip().lower() == "sample_demo_data":
                raise ValueError(
                    "Real-world offering (is_sample_data=False) cannot use data_source='sample_demo_data'."
                )
            if self.price_info.verification_status == VerificationStatus.SAMPLE_DEMO:
                raise ValueError(
                    "Real-world offering price_info cannot use verification_status='sample_demo'."
                )
            if (
                self.availability.verification_status == VerificationStatus.SAMPLE_DEMO
                or self.availability.status in ("sample_available", "sample_limited")
            ):
                raise ValueError(
                    "Real-world offering cannot use sample availability status or verification_status='sample_demo'."
                )

            _reject_sample_demo_sources(self.sources, "offering")
            _require_verified_provenance(
                self.verification_status == VerificationStatus.VERIFIED,
                self.sources,
                self.last_verified_at,
                "offering",
            )

            for field_label, nested_fact in (
                ("price_info", self.price_info),
                ("availability", self.availability),
            ):
                _reject_sample_demo_sources(nested_fact.sources, field_label)
                _require_verified_provenance(
                    nested_fact.verification_status == VerificationStatus.VERIFIED,
                    nested_fact.sources,
                    nested_fact.last_verified_at,
                    field_label,
                )

        return self


class VenueRecommendationRequest(BaseModel):
    """Request schema for Venue + Offering discovery recommendations."""

    location: str = Field(..., min_length=2, max_length=120)
    coordinates: Optional[Coordinates] = None
    available_time_minutes: int = Field(..., gt=0, le=1440)
    budget: Decimal = Field(..., ge=Decimal("0"))
    group_size: int = Field(..., ge=1, le=50)
    interests: list[str] = Field(default_factory=list)
    preferred_categories: list[DiscoveryCategory] = Field(default_factory=list)
    surprise_me: bool = False
    selected_offering_ids: list[str] = Field(default_factory=list)
    facility_filters: VenueFacilityFilters = Field(default_factory=VenueFacilityFilters)
    max_distance_km: float = Field(default=15.0, gt=0.0, le=200.0)
    weather_condition: Optional[WeatherCondition] = None
    include_unknown_prices: bool = False
    experience_preference: Optional[str] = Field(
        default=None,
        max_length=80,
        description="Optional experience vibe/preference (e.g. 'Calm and peaceful').",
    )
    departure_time: Optional[str] = Field(
        default="now",
        max_length=64,
        description="Departure time in Asia/Kolkata: 'now' or ISO-8601 datetime string.",
    )
    planned_stay_minutes: Optional[int] = Field(
        default=None,
        gt=0,
        le=1440,
        description="Optional user-planned exploration stay duration in minutes; never invented.",
    )
    planned_return_departure_time: Optional[str] = Field(
        default=None,
        max_length=64,
        description="Optional user-planned return departure ISO-8601 datetime in Asia/Kolkata.",
    )

    @field_validator("experience_preference")
    @classmethod
    def clean_experience_preference(cls, value: Optional[str]) -> Optional[str]:
        """Trim optional experience preference and collapse blanks to None."""
        if value is None:
            return None
        return value.strip() or None

    @field_validator("departure_time")
    @classmethod
    def validate_departure_time(cls, value: Optional[str]) -> str:
        """Normalize 'now' or validate an ISO-8601 datetime string."""
        if value is None:
            return "now"
        cleaned = value.strip()
        if not cleaned or cleaned.lower() == "now":
            return "now"
        try:
            datetime.fromisoformat(cleaned)
        except ValueError as exc:
            raise ValueError(
                "departure_time must be 'now' or a valid ISO-8601 datetime string."
            ) from exc
        return cleaned

    @field_validator("planned_return_departure_time")
    @classmethod
    def validate_planned_return_departure_time(
        cls, value: Optional[str]
    ) -> Optional[str]:
        """Validate optional ISO-8601 return departure time."""
        if value is None:
            return None
        cleaned = value.strip()
        if not cleaned:
            return None
        try:
            datetime.fromisoformat(cleaned)
        except ValueError as exc:
            raise ValueError(
                "planned_return_departure_time must be a valid ISO-8601 datetime string."
            ) from exc
        return cleaned

    @field_validator("location")
    @classmethod
    def clean_request_location(cls, value: str) -> str:
        """Reject blank or under-2-char locations."""
        cleaned = value.strip()
        if len(cleaned) < 2:
            raise ValueError("location must contain at least 2 non-whitespace characters.")
        return cleaned

    @field_validator("interests")
    @classmethod
    def clean_request_interests(cls, values: list[str]) -> list[str]:
        """Normalize user interests to unique lowercase tags."""
        return _clean_string_list([v.lower() for v in values])

    @field_validator("preferred_categories")
    @classmethod
    def validate_unique_preferred_categories(
        cls, categories: list[DiscoveryCategory]
    ) -> list[DiscoveryCategory]:
        """Disallow duplicate preferred categories."""
        return _validate_unique_categories(categories)

    @field_validator("selected_offering_ids")
    @classmethod
    def clean_selected_offering_ids(cls, values: list[str]) -> list[str]:
        """Strip whitespace and deduplicate selected offering IDs."""
        return _clean_string_list(values)


class RecommendedOffering(BaseModel):
    """An offering evaluated for a specific group size and user context."""

    offering: Offering
    calculated_group_cost: Optional[Decimal] = Field(default=None, ge=Decimal("0"))
    calculated_per_person_cost: Optional[Decimal] = Field(default=None, ge=Decimal("0"))
    units_required: int = Field(default=1, ge=1)
    billable_hours: Optional[int] = Field(default=None, ge=1)
    selection_source: Literal[
        "default_top_ranked",
        "user_selected",
        "mandatory",
        "optional",
    ] = "default_top_ranked"
    match_score: float = Field(..., ge=0.0, le=100.0)
    suitability_reasons: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_calculated_cost_presence(self) -> "RecommendedOffering":
        """Keep unknown offering prices as None and require costs for known prices."""
        if self.offering.price_info.pricing_unit == PricingUnit.UNKNOWN:
            if (
                self.calculated_group_cost is not None
                or self.calculated_per_person_cost is not None
            ):
                raise ValueError(
                    "Unknown offering price must keep calculated_group_cost and "
                    "calculated_per_person_cost as None."
                )
        else:
            if (
                self.calculated_group_cost is None
                or self.calculated_per_person_cost is None
            ):
                raise ValueError(
                    "Known offering price requires calculated_group_cost and "
                    "calculated_per_person_cost."
                )
        return self


def _sum_offering_group_costs(
    items: list[RecommendedOffering],
) -> tuple[Decimal, bool]:
    """Sum known calculated_group_cost values and report whether any item has unknown price."""
    total = Decimal("0.00")
    has_unknown = False
    for item in items:
        if (
            item.offering.price_info.pricing_unit == PricingUnit.UNKNOWN
            or item.calculated_group_cost is None
        ):
            has_unknown = True
        else:
            total += item.calculated_group_cost
    return total, has_unknown


class CostBreakdown(BaseModel):
    """Transparent Decimal cost breakdown ensuring entry fees and offerings are never double-counted."""

    currency: str = Field(default="INR", min_length=3, max_length=5)
    entry_charge_applied_once: bool = True
    venue_entry_group_cost: Optional[Decimal] = Field(default=Decimal("0.00"), ge=Decimal("0"))
    venue_entry_per_person_cost: Optional[Decimal] = Field(default=Decimal("0.00"), ge=Decimal("0"))
    mandatory_offerings_group_cost: Decimal = Field(default=Decimal("0.00"), ge=Decimal("0"))
    selected_offerings_group_cost: Decimal = Field(default=Decimal("0.00"), ge=Decimal("0"))
    total_group_cost: Decimal = Field(..., ge=Decimal("0"))
    total_per_person_cost: Decimal = Field(..., ge=Decimal("0"))
    max_group_budget: Optional[Decimal] = Field(default=None, ge=Decimal("0"))
    included_offering_ids: list[str] = Field(default_factory=list)
    has_unknown_price_component: bool = False
    venue_entry_price_known: bool = True
    budget_fit_status: Literal[
        "not_evaluated",
        "confirmed_within_budget",
        "conditional_partial_known_only",
        "exceeds_budget",
    ] = "not_evaluated"
    is_final_total_confirmed: Optional[bool] = None
    pricing_notes: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_cost_integrity(self) -> "CostBreakdown":
        """Prevent entry double-counting, duplicate billed offerings, and mismatched totals."""
        if not self.entry_charge_applied_once:
            raise ValueError("Venue entry charge must be applied at most once per visit.")

        if len(set(self.included_offering_ids)) != len(self.included_offering_ids):
            raise ValueError("included_offering_ids must not contain duplicate offerings.")

        if not self.venue_entry_price_known:
            if (
                self.venue_entry_group_cost is not None
                or self.venue_entry_per_person_cost is not None
            ):
                raise ValueError(
                    "Unknown venue entry price must keep venue_entry_group_cost and "
                    "venue_entry_per_person_cost as None (never 0.00)."
                )
            if not self.has_unknown_price_component:
                raise ValueError(
                    "has_unknown_price_component must be True when venue_entry_price_known is False."
                )
        elif (
            self.venue_entry_group_cost is None
            or self.venue_entry_per_person_cost is None
        ):
            raise ValueError(
                "Known venue entry price requires non-null venue_entry_group_cost and "
                "venue_entry_per_person_cost."
            )

        entry_known_component = (
            self.venue_entry_group_cost
            if self.venue_entry_group_cost is not None
            else Decimal("0.00")
        )
        expected_group_total = (
            entry_known_component
            + self.mandatory_offerings_group_cost
            + self.selected_offerings_group_cost
        )
        if self.total_group_cost != expected_group_total:
            raise ValueError(
                "total_group_cost must equal venue_entry_group_cost + "
                "mandatory_offerings_group_cost + selected_offerings_group_cost."
            )

        if self.has_unknown_price_component:
            if self.budget_fit_status == "confirmed_within_budget":
                raise ValueError(
                    "budget_fit_status cannot be 'confirmed_within_budget' when unknown prices exist."
                )
            if self.is_final_total_confirmed is True:
                raise ValueError(
                    "is_final_total_confirmed cannot be True when unknown prices exist."
                )

        if (
            self.budget_fit_status == "confirmed_within_budget"
            and self.is_final_total_confirmed is False
        ):
            raise ValueError(
                "is_final_total_confirmed cannot be False when budget_fit_status is 'confirmed_within_budget'."
            )
        return self


class CrowdEstimate(BaseModel):
    """Annual popularity and crowd reference estimate produced by the Tourist Crowd Predictor."""

    crowd_estimate_status: Literal[
        "annual_reference_only",
        "hourly_model_predicted",
        "synthetic_test",
        "insufficient_data",
    ] = "insufficient_data"
    crowd_level: Literal["Low", "Moderate", "High", "Very High", "Insufficient data"] = (
        "Insufficient data"
    )
    normalized_crowd_score: Optional[float] = Field(default=None, ge=0.0, le=1.0)
    prediction_label: str = "Insufficient data"
    record_id: Optional[str] = None
    matched_attraction_name: Optional[str] = None
    reporting_period: Optional[str] = None
    year: Optional[int] = None
    annual_visitors: Optional[int] = Field(default=None, ge=0)
    domestic_visitors: Optional[int] = Field(default=None, ge=0)
    foreign_visitors: Optional[int] = Field(default=None, ge=0)
    training_group: Optional[str] = None
    hourly_training_eligible: bool = False
    hourly_prediction_status: Literal["supported", "insufficient_data"] = "insufficient_data"
    data_source: Optional[str] = None
    source_url: Optional[str] = None
    data_notes: Optional[str] = None
    limitations: str = (
        "No annual or hourly visitor dataset record is available for this venue yet."
    )


class VisitingOrderStop(BaseModel):
    """Single stop in the suggested visiting order output."""

    stop_number: int = Field(..., ge=1)
    venue_id: str
    venue_name: str
    crowd_level: str
    annual_visitors: Optional[int] = Field(default=None, ge=0)
    normalized_crowd_score: Optional[float] = Field(default=None, ge=0.0, le=1.0)
    outbound_distance_km: Optional[float] = Field(default=None, ge=0.0)
    outbound_travel_minutes: Optional[int] = Field(default=None, ge=0)
    published_hours_status: str
    order_reason: str


class CrowdPredictorSummary(BaseModel):
    """Dataset provenance and granularity summary for the Tourist Crowd Predictor engine."""

    dataset_record_count: int = Field(..., ge=0)
    hourly_training_eligible_records: int = Field(..., ge=0)
    hourly_model_status: Literal["trained", "not_trained_annual_only"] = (
        "not_trained_annual_only"
    )
    matched_venues_with_annual_data: int = Field(..., ge=0)
    venues_with_insufficient_data: int = Field(..., ge=0)
    state_annual_trend_note: Optional[str] = None
    methodology_note: str


class BelagaviPeakCrowdInterval(BaseModel):
    """95% predictive confidence interval from the Bayesian Ridge model."""

    lower: int = Field(..., ge=0)
    upper: int = Field(..., ge=0)


class BelagaviPeakCrowdDatasetRef(BaseModel):
    """Dataset ground/modeled reference when (site, year) exists in belagavi_peak_crowd_2010_2030.csv."""

    modeled_peak_crowd: int = Field(..., ge=0)
    data_status: Literal["synthetic_baseline", "estimated_current", "projected"]
    confidence_tier: str
    notes: str
    prediction_residual: int
    prediction_error_pct: float
    used_in_training: bool


class BelagaviPeakCrowdPrediction(BaseModel):
    """ML crowd prediction produced by the Log-Linear Bayesian Ridge model trained on belagavi_peak_crowd_2010_2030.csv."""

    site: str
    matched_dataset_site: bool = True
    venue_id: Optional[str] = None
    year: int = Field(..., ge=2000, le=2100)
    category: str
    peak_season: Optional[str] = None
    peak_window: Optional[str] = None
    peak_months: list[int] = Field(default_factory=list)
    requested_month: Optional[int] = Field(default=None, ge=1, le=12)
    in_peak_window: Optional[bool] = None
    predicted_peak_crowd: int = Field(..., ge=0)
    prediction_interval_95: BelagaviPeakCrowdInterval
    crowd_level: Literal["Low", "Moderate", "High", "Very High"]
    normalized_crowd_score: float = Field(..., ge=0.0, le=1.0)
    estimated_annual_growth_pct: Optional[float] = None
    model_name: str
    prediction_target: str
    training_years: str
    dataset_reference: Optional[BelagaviPeakCrowdDatasetRef] = None
    provenance_note: str


class RecommendedVenue(BaseModel):
    """Deduplicated venue recommendation with primary offering and separate optional offerings."""

    venue: Venue
    recommendation_mode: Literal["venue_only", "venue_with_offering"]
    primary_offering: Optional[RecommendedOffering] = None
    mandatory_offerings: list[RecommendedOffering] = Field(default_factory=list)
    selected_offerings: list[RecommendedOffering] = Field(default_factory=list)
    optional_offerings: list[RecommendedOffering] = Field(default_factory=list)
    cost_breakdown: CostBreakdown
    match_score: float = Field(..., ge=0.0, le=100.0)
    crowd_estimate: Optional[CrowdEstimate] = None
    belagavi_peak_crowd_prediction: Optional[BelagaviPeakCrowdPrediction] = None
    total_selected_duration_minutes: Optional[int] = Field(default=None, gt=0, le=1440)
    distance_km: Optional[float] = Field(default=None, ge=0.0)
    distance_type: Literal["straight_line_haversine", "road_routing", "unavailable"] = "unavailable"
    approximate_proximity_km: Optional[float] = Field(default=None, ge=0.0)
    travel_time_status: Literal[
        "route_estimates_available",
        "partial_only",
        "unavailable",
    ] = "unavailable"
    time_fit_status: Literal[
        "travel_fit_user_controlled_stay",
        "confirmed_complete_outing",
        "conditional_activity_only",
    ] = "conditional_activity_only"
    estimated_round_trip_travel_minutes: Optional[int] = Field(default=None, ge=0)
    outbound_travel_minutes: Optional[int] = Field(default=None, ge=0)
    return_travel_minutes: Optional[int] = Field(default=None, ge=0)
    outbound_distance_km: Optional[float] = Field(default=None, ge=0.0)
    return_distance_km: Optional[float] = Field(default=None, ge=0.0)
    total_round_trip_distance_km: Optional[float] = Field(default=None, ge=0.0)
    outbound_route_geometry: Optional[list[list[float]]] = None
    remaining_available_time_minutes: Optional[int] = Field(default=None, ge=0)
    total_outing_minutes: Optional[int] = Field(default=None, ge=0)
    departure_time_ist: Optional[datetime] = None
    expected_arrival_at_ist: Optional[datetime] = None
    expected_return_at_ist: Optional[datetime] = None
    route_provider: Optional[str] = None
    travel_mode: Optional[str] = None
    travel_time_is_estimate: bool = False
    weather_data_status: Literal["live_verified", "user_supplied", "unavailable"] = "unavailable"
    opening_hours_verified_live: bool = False
    published_hours_status: Literal[
        "within_published_hours",
        "within_daylight_guidance",
        "outside_daylight_guidance",
        "before_opening",
        "during_closed_interval",
        "after_closing",
        "closed_on_day",
        "unknown_or_indeterminate",
    ] = "unknown_or_indeterminate"
    published_hours_warning: Optional[str] = None
    published_hours_note: Optional[str] = None
    interest_match_type: Literal[
        "direct_match",
        "related_match",
        "general_fallback",
        "no_preferences_neutral",
    ] = "no_preferences_neutral"
    related_match_reason: Optional[str] = None
    matched_interests: list[str] = Field(default_factory=list)
    data_confidence_score: float = Field(default=0.0, ge=0.0, le=100.0)
    data_confidence_level: Literal["high", "medium", "low"] = "low"
    verified_facts: list[str] = Field(default_factory=list)
    unknown_or_unverified_facts: list[str] = Field(default_factory=list)
    constraint_warnings: list[str] = Field(default_factory=list)
    score_breakdown: dict[str, float] = Field(default_factory=dict)
    suitability_reasons: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_offering_separation_and_links(self) -> "RecommendedVenue":
        """Ensure offerings belong to this venue and cannot be charged twice."""
        if (
            self.opening_hours_verified_live
            and self.venue.opening_hours.verification_status != VerificationStatus.VERIFIED
        ):
            raise ValueError(
                "opening_hours_verified_live cannot be True unless venue opening_hours are verified."
            )

        all_groups = (
            ([self.primary_offering] if self.primary_offering is not None else [])
            + self.mandatory_offerings
            + self.selected_offerings
            + self.optional_offerings
        )
        for item in all_groups:
            if item.offering.venue_id != self.venue.id:
                raise ValueError(
                    f"Offering '{item.offering.id}' belongs to venue '{item.offering.venue_id}', "
                    f"not '{self.venue.id}'."
                )

        if self.recommendation_mode == "venue_only":
            if not self.venue.supports_standalone_visit:
                raise ValueError("venue_only mode requires venue.supports_standalone_visit=True.")
            if self.primary_offering is not None or self.selected_offerings or self.mandatory_offerings:
                raise ValueError("venue_only mode cannot include primary, mandatory, or selected offerings.")
        elif self.primary_offering is None:
            raise ValueError("venue_with_offering mode requires a primary_offering.")

        mandatory_ids = [item.offering.id for item in self.mandatory_offerings]
        selected_ids = [item.offering.id for item in self.selected_offerings]
        optional_ids = [item.offering.id for item in self.optional_offerings]

        if len(set(mandatory_ids)) != len(mandatory_ids):
            raise ValueError("mandatory_offerings must not contain duplicate offering IDs.")
        if len(set(selected_ids)) != len(selected_ids):
            raise ValueError("selected_offerings must not contain duplicate offering IDs.")
        if len(set(optional_ids)) != len(optional_ids):
            raise ValueError("optional_offerings must not contain duplicate offering IDs.")

        if any(not item.offering.is_mandatory for item in self.mandatory_offerings):
            raise ValueError("All items in mandatory_offerings must have is_mandatory=True.")

        overlap_mandatory_selected = set(mandatory_ids) & set(selected_ids)
        if overlap_mandatory_selected:
            raise ValueError(
                f"Offerings cannot appear in both mandatory_offerings and selected_offerings: {overlap_mandatory_selected}"
            )

        billed_ids = set(mandatory_ids) | set(selected_ids)
        if set(optional_ids) & billed_ids:
            raise ValueError(
                "optional_offerings must remain separate from billed mandatory/selected offerings."
            )

        if self.primary_offering is not None:
            primary_id = self.primary_offering.offering.id
            if primary_id not in billed_ids:
                raise ValueError(
                    "primary_offering must be included in mandatory_offerings or selected_offerings (once)."
                )

        if set(self.cost_breakdown.included_offering_ids) != billed_ids:
            raise ValueError(
                "cost_breakdown.included_offering_ids must match the unique union of "
                "mandatory_offerings and selected_offerings."
            )

        mandatory_sum, mandatory_has_unknown = _sum_offering_group_costs(
            self.mandatory_offerings
        )
        selected_sum, selected_has_unknown = _sum_offering_group_costs(
            self.selected_offerings
        )
        entry_is_unknown = self.venue.entry_charge.pricing_unit == PricingUnit.UNKNOWN
        any_unknown = entry_is_unknown or mandatory_has_unknown or selected_has_unknown

        if any_unknown and not self.cost_breakdown.has_unknown_price_component:
            raise ValueError(
                "has_unknown_price_component must be True when venue entry or any billed "
                "offering has an unknown price."
            )
        if not any_unknown and self.cost_breakdown.has_unknown_price_component:
            raise ValueError(
                "has_unknown_price_component cannot be True when all billed prices are known."
            )

        if entry_is_unknown:
            if self.cost_breakdown.venue_entry_price_known:
                raise ValueError(
                    "venue_entry_price_known must be False when venue entry price is unknown."
                )
            if (
                self.cost_breakdown.venue_entry_group_cost is not None
                or self.cost_breakdown.venue_entry_per_person_cost is not None
            ):
                raise ValueError(
                    "Unknown venue entry charge must keep entry costs as None."
                )
        elif not self.cost_breakdown.venue_entry_price_known:
            raise ValueError(
                "venue_entry_price_known cannot be False when venue entry price is known."
            )

        if self.venue.entry_charge.pricing_unit == PricingUnit.FREE:
            if (
                self.cost_breakdown.venue_entry_group_cost != Decimal("0")
                or self.cost_breakdown.venue_entry_per_person_cost != Decimal("0")
            ):
                raise ValueError("Free venue entry must have zero venue entry costs.")

        if not mandatory_has_unknown:
            if self.cost_breakdown.mandatory_offerings_group_cost != mandatory_sum:
                raise ValueError(
                    "mandatory_offerings_group_cost must equal the sum of calculated_group_cost "
                    "for mandatory_offerings."
                )

        if not selected_has_unknown:
            if self.cost_breakdown.selected_offerings_group_cost != selected_sum:
                raise ValueError(
                    "selected_offerings_group_cost must equal the sum of calculated_group_cost "
                    "for selected_offerings (without adding primary_offering again)."
                )

        return self


class ExcludedInterestMatch(BaseModel):
    """Explains why a venue directly matching user interests was excluded by filters/radius."""

    venue_id: str
    venue_name: str
    matched_interests: list[str] = Field(default_factory=list)
    exclusion_reason: str
    constraint_category: Literal[
        "radius", "budget", "available_time", "missing_coordinates", "other"
    ] = "other"
    constraint_label: Optional[str] = None
    constraint_warnings: list[str] = Field(default_factory=list)
    unavailable_warnings: list[str] = Field(default_factory=list)
    distance_km: Optional[float] = None
    distance_type: Literal["road_routing", "straight_line_haversine", "unavailable"] = "unavailable"
    approximate_proximity_km: Optional[float] = None
    outbound_travel_minutes: Optional[int] = None
    expected_arrival_at_ist: Optional[datetime] = None
    venue: Optional[Annotated[Venue, SkipValidation]] = None


class VenueRecommendationResponse(BaseModel):
    """Structured response for Venue + Offering discovery recommendations."""

    request_summary: VenueRecommendationRequest
    weather_context: WeatherContext
    travel_time_data_available: bool = False
    surprise_me_applied: bool = False
    total_matches: int = Field(..., ge=0)
    recommendations: list[RecommendedVenue] = Field(default_factory=list)
    excluded_interest_matches: list[ExcludedInterestMatch] = Field(default_factory=list)
    extended_interest_matches: list[RecommendedVenue] = Field(default_factory=list)
    all_waterfalls_catalogue: list[RecommendedVenue] = Field(default_factory=list)
    origin_resolution_status: Literal[
        "user_coordinates",
        "geocoded_locality",
        "failed_or_missing",
        "not_attempted",
    ] = "not_attempted"
    resolved_origin_coordinates: Optional[Coordinates] = None
    origin_coordinates_source: Optional[str] = None
    origin_resolution_message: Optional[str] = None
    message: str
    contains_sample_data: bool = True
    suggested_visiting_order: list[VisitingOrderStop] = Field(default_factory=list)
    crowd_predictor_summary: Optional[CrowdPredictorSummary] = None
    heatmap_points: list[list[float]] = Field(default_factory=list)
    is_synthetic_preview: bool = False

    @model_validator(mode="after")
    def validate_no_duplicate_venues(self) -> "VenueRecommendationResponse":
        """Ensure each venue appears at most once in recommendations."""
        venue_ids = [item.venue.id for item in self.recommendations]
        if len(set(venue_ids)) != len(venue_ids):
            raise ValueError("recommendations must not contain duplicate venues.")
        return self
