"""
Tourist Crowd Predictor & All-India / Karnataka Heatmap API routes for WANDER-AI.

Exposes:
- GET /crowd/health
- GET /crowd/dataset
- GET /crowd/belagavi-benchmarks
- GET /crowd/asi-monuments
- POST /crowd/explore-heatmap
"""

from datetime import datetime, timedelta
from typing import Optional
from zoneinfo import ZoneInfo

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field

from data import DEFAULT_BELAGAVI_DATASET_PATH, load_real_world_venues_and_offerings
from models.schemas import BelagaviPeakCrowdPrediction, Coordinates, VenueRecommendationResponse
from services.belagavi_crowd_model_service import BelagaviCrowdModelService
from services.config import BACKEND_ENV_FILE, load_external_services_config
from services.crowd_predictor_service import CrowdPredictorService
from services.geoapify_service import GeoapifyService, GeoapifyServiceError
from services.location_service import LocationService
from services.opening_hours_service import evaluate_published_opening_hours

router = APIRouter(prefix="/crowd", tags=["Tourist Crowd Predictor"])


class ExploreHeatmapRequest(BaseModel):
    destination: str = Field(..., min_length=2, max_length=120)
    date: Optional[str] = None
    hour: int = Field(default=11, ge=0, le=23)
    preferred_categories: list[str] = Field(default_factory=list)
    interests: list[str] = Field(default_factory=list)
    include_synthetic_preview: bool = False
    origin_location: Optional[str] = None
    origin_coordinates: Optional[Coordinates] = None
    available_time_minutes: Optional[int] = Field(default=None, ge=1, le=1440)
    max_distance_km: Optional[float] = Field(default=None, gt=0.0, le=3000.0)
    departure_time: Optional[str] = None


@router.get("/providers-status")
def providers_status() -> dict:
    """Safely report external API configuration status without exposing any secret values."""
    ext_cfg = load_external_services_config()
    geo_svc = GeoapifyService()
    return {
        "env_file_exists": BACKEND_ENV_FILE.exists(),
        "env_file_path": str(BACKEND_ENV_FILE),
        "geoapify_configured": geo_svc.is_configured,
        "geoapify_error": (
            None
            if geo_svc.is_configured
            else f"GEOAPIFY_API_KEY is not configured in {BACKEND_ENV_FILE}."
        ),
        "openrouteservice_configured": bool(ext_cfg.has_maps_config),
        "routing_provider": ext_cfg.effective_maps_provider or "osrm_public_fallback",
        "places_fallback_provider": "openstreetmap_nominatim_overpass",
    }


class BelagaviModelPredictRequest(BaseModel):
    site: str = Field(
        ...,
        min_length=2,
        max_length=120,
        description="Belagavi site name (from belagavi_peak_crowd_2010_2030.csv) or curated venue ID (e.g. VEN-BGM-GOKAK-FALLS).",
    )
    year: int = Field(default=2026, ge=2010, le=2050)
    month: Optional[int] = Field(default=None, ge=1, le=12)
    category: Optional[str] = None
    peak_season: Optional[str] = None
    peak_window: Optional[str] = None


@router.get("/health")
def crowd_predictor_health() -> dict:
    """Report Tourist Crowd Predictor dataset coverage and hourly training eligibility."""
    try:
        svc = CrowdPredictorService()
    except (FileNotFoundError, ValueError) as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc

    return {
        "status": "ok",
        "service": "wander-ai-tourist-crowd-predictor",
        "dataset_record_count": len(svc.records),
        "hourly_training_eligible_records": svc.hourly_eligible_count,
        "hourly_model_status": (
            "not_trained_annual_only" if svc.hourly_eligible_count == 0 else "trained"
        ),
        "state_annual_trend_note": svc.build_state_trend_note(),
    }


@router.get("/dataset")
def list_crowd_dataset(
    training_group: Optional[str] = Query(default=None),
    district: Optional[str] = Query(default=None),
    year: Optional[int] = Query(default=None),
) -> dict:
    """Return official tourist crowd annual dataset records (WR0001-WR0037) with filters."""
    svc = CrowdPredictorService()
    rows = svc.records
    if training_group:
        rows = [r for r in rows if r.training_group == training_group]
    if district:
        rows = [r for r in rows if (r.district or "").lower() == district.strip().lower()]
    if year is not None:
        rows = [r for r in rows if r.year == year]

    return {
        "total_records": len(rows),
        "hourly_training_eligible_records": sum(1 for r in rows if r.hourly_training_eligible),
        "records": [r.model_dump() for r in rows],
    }


@router.get("/belagavi-benchmarks")
def belagavi_benchmarks() -> dict:
    """Return Belagavi District 2024 annual attraction benchmarks with relative crowd levels."""
    svc = CrowdPredictorService()
    return {
        "training_group": "belagavi_attraction_annual",
        "state_annual_trend_note": svc.build_state_trend_note(),
        "hourly_training_eligible": False,
        "attractions": svc.get_benchmarks_by_group("belagavi_attraction_annual"),
    }


@router.get("/asi-monuments")
def asi_monuments_benchmarks() -> dict:
    """Return ASI Karnataka monument-wise annual visitor benchmarks (FY2024-25 and FY2025-26)."""
    svc = CrowdPredictorService()
    return {
        "training_group": "asi_monument_annual",
        "hourly_training_eligible": False,
        "monuments": svc.get_benchmarks_by_group("asi_monument_annual"),
    }


@router.post("/explore-heatmap", response_model=VenueRecommendationResponse)
def explore_india_karnataka_heatmap(
    payload: ExploreHeatmapRequest,
) -> VenueRecommendationResponse:
    """
    Explore any city or state across Karnataka & All-India, returning tourist attractions,
    crowd estimates, suggested visiting order, and Leaflet.heat intensity points.
    """
    try:
        svc = CrowdPredictorService()
        return svc.build_india_karnataka_heatmap(
            destination=payload.destination,
            date_str=payload.date,
            hour=payload.hour,
            preferred_categories=payload.preferred_categories,
            interests=payload.interests,
            include_synthetic_preview=payload.include_synthetic_preview,
            origin_location=payload.origin_location,
            origin_coordinates=payload.origin_coordinates,
            available_time_minutes=payload.available_time_minutes,
            max_distance_km=payload.max_distance_km,
            departure_time=payload.departure_time,
        )
    except GeoapifyServiceError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.detail) from exc
    except (FileNotFoundError, ValueError) as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@router.get("/belagavi-model/info")
def belagavi_crowd_model_info() -> dict:
    """
    Return metadata, learned parameters, temporal validation metrics, and site profiles
    for the Log-Linear Bayesian Ridge model trained on belagavi_peak_crowd_2010_2030.csv.
    """
    try:
        svc = BelagaviCrowdModelService.get_cached()
        return svc.get_model_info()
    except (FileNotFoundError, ValueError) as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@router.post("/belagavi-model/predict", response_model=BelagaviPeakCrowdPrediction)
def predict_belagavi_peak_crowd(
    payload: BelagaviModelPredictRequest,
) -> BelagaviPeakCrowdPrediction:
    """
    Predict peak-season crowd for a Belagavi site and year using the trained
    Log-Linear Bayesian Ridge Panel Regression model.
    """
    try:
        svc = BelagaviCrowdModelService.get_cached()
        result = svc.predict(
            payload.site,
            payload.year,
            category=payload.category,
            peak_season=payload.peak_season,
            peak_window=payload.peak_window,
            month=payload.month,
        )
        return BelagaviPeakCrowdPrediction(**result)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except FileNotFoundError as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@router.get("/belagavi-model/predict-all")
def predict_all_belagavi_sites(
    year: int = Query(default=2026, ge=2010, le=2050),
    month: Optional[int] = Query(default=None, ge=1, le=12),
    sort_by: str = Query(default="predicted_desc", pattern="^(predicted_desc|predicted_asc)$"),
) -> dict:
    """Predict peak-season crowd across all 10 Belagavi sites in belagavi_peak_crowd_2010_2030.csv."""
    try:
        svc = BelagaviCrowdModelService.get_cached()
        predictions = svc.predict_all_sites(year, month=month, sort_by=sort_by)
        return {
            "year": year,
            "month": month,
            "model_name": "Log-Linear Bayesian Ridge Panel Regression",
            "total_sites": len(predictions),
            "predictions": predictions,
        }
    except (FileNotFoundError, ValueError) as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@router.get("/belagavi-model/series")
def get_belagavi_site_series(
    site: str = Query(..., min_length=2, max_length=120),
    start_year: int = Query(default=2010, ge=2010, le=2050),
    end_year: int = Query(default=2030, ge=2010, le=2050),
) -> dict:
    """Return year-by-year ML model predictions vs dataset figures for a Belagavi site."""
    if end_year < start_year:
        raise HTTPException(status_code=422, detail="end_year must be >= start_year.")
    try:
        svc = BelagaviCrowdModelService.get_cached()
        return svc.get_site_series(site, start_year=start_year, end_year=end_year)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except FileNotFoundError as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


class DirectionsRouteRequest(BaseModel):
    origin_text: Optional[str] = None
    origin_coordinates: Optional[Coordinates] = None
    destination_coordinates: Coordinates
    departure_time: Optional[str] = None
    venue_id: Optional[str] = None


def _derive_opening_status_fields(
    venue_id: Optional[str], arrival_dt: Optional[datetime]
) -> dict:
    if not venue_id or arrival_dt is None:
        return {
            "published_hours_status": "unknown_or_indeterminate",
            "opening_status_label": "Opening information unavailable",
            "published_hours_warning": None,
            "published_hours_note": None,
            "schedule_text": None,
        }
    try:
        ds = load_real_world_venues_and_offerings(DEFAULT_BELAGAVI_DATASET_PATH)
        venue = next((v for v in ds.venues if v.id == venue_id), None)
    except (FileNotFoundError, ValueError):
        venue = None

    if venue is None:
        return {
            "published_hours_status": "unknown_or_indeterminate",
            "opening_status_label": "Opening information unavailable",
            "published_hours_warning": None,
            "published_hours_note": None,
            "schedule_text": None,
        }

    eval_res = evaluate_published_opening_hours(
        schedule_text=venue.opening_hours.schedule_text,
        expected_arrival_at_ist=arrival_dt,
        verification_status=venue.opening_hours.verification_status,
    )
    if eval_res.status == "within_published_hours":
        label = "Open at estimated arrival"
        warning = eval_res.warning
    elif eval_res.status == "within_daylight_guidance":
        label = "Open at estimated arrival"
        warning = eval_res.warning
    elif eval_res.status in ("after_closing", "closed_on_day", "before_opening", "during_closed_interval"):
        label = "Closed at estimated arrival"
        warning = "This destination is expected to be closed when you arrive."
    elif eval_res.status == "outside_daylight_guidance":
        label = "Closing time reached; visit not assured"
        warning = "This destination is expected to be closed when you arrive."
    else:
        label = "Opening information unavailable"
        warning = eval_res.warning

    return {
        "published_hours_status": eval_res.status,
        "opening_status_label": label,
        "published_hours_warning": warning,
        "published_hours_note": eval_res.note,
        "schedule_text": venue.opening_hours.schedule_text,
    }


@router.post("/directions-route")
def compute_directions_route(payload: DirectionsRouteRequest) -> dict:
    """
    Compute real road route, distance, duration, arrival time, and polyline geometry
    between the user's starting location (GPS or geocoded text) and a destination.
    Never invents straight-line distance as road distance.
    """
    loc_service = LocationService()
    resolved_origin: Optional[Coordinates] = None
    origin_source = "missing"
    origin_message: Optional[str] = None

    if payload.origin_coordinates is not None and payload.origin_coordinates.is_verified:
        resolved_origin = payload.origin_coordinates
        origin_source = "user_coordinates"
    elif payload.origin_text and payload.origin_text.strip():
        geo = loc_service.geocode_location(payload.origin_text.strip(), scope_bounds=None)
        if geo.resolved and geo.coordinates is not None:
            resolved_origin = geo.coordinates
            origin_source = geo.provider or "geocoded_locality"
            origin_message = geo.message
        else:
            return {
                "available": False,
                "origin_resolved": False,
                "origin_source": "failed_or_missing",
                "origin_coordinates": None,
                "destination_coordinates": payload.destination_coordinates.model_dump(),
                "road_distance_km": None,
                "estimated_travel_time_minutes": None,
                "expected_arrival_at_ist": None,
                "route_geometry": None,
                "provider": None,
                "travel_time_is_estimate": False,
                "message": geo.message,
            }
    else:
        return {
            "available": False,
            "origin_resolved": False,
            "origin_source": "missing",
            "origin_coordinates": None,
            "destination_coordinates": payload.destination_coordinates.model_dump(),
            "road_distance_km": None,
            "estimated_travel_time_minutes": None,
            "expected_arrival_at_ist": None,
            "route_geometry": None,
            "provider": None,
            "travel_time_is_estimate": False,
            "message": "Starting location is unavailable. Allow GPS or enter a specific starting locality.",
        }

    route_res = loc_service.get_route_distance_and_time(
        origin=resolved_origin,
        destination=payload.destination_coordinates,
    )

    ist = ZoneInfo("Asia/Kolkata")
    dep_dt = datetime.now(ist)
    if payload.departure_time and payload.departure_time.strip().lower() != "now":
        try:
            parsed = datetime.fromisoformat(payload.departure_time.strip())
            dep_dt = parsed.astimezone(ist) if parsed.tzinfo else parsed.replace(tzinfo=ist)
        except ValueError:
            pass

    arrival_dt: Optional[datetime] = None
    arrival_iso: Optional[str] = None
    if route_res.available and route_res.estimated_travel_time_minutes is not None:
        arrival_dt = dep_dt + timedelta(minutes=route_res.estimated_travel_time_minutes)
        arrival_iso = arrival_dt.isoformat()

    hours_fields = _derive_opening_status_fields(payload.venue_id, arrival_dt)

    return {
        "available": bool(route_res.available and route_res.distance_type == "road_routing"),
        "origin_resolved": True,
        "origin_source": origin_source,
        "origin_coordinates": resolved_origin.model_dump(),
        "destination_coordinates": payload.destination_coordinates.model_dump(),
        "road_distance_km": route_res.road_distance_km,
        "estimated_travel_time_minutes": route_res.estimated_travel_time_minutes,
        "departure_time_ist": dep_dt.isoformat(),
        "expected_arrival_at_ist": arrival_iso,
        "route_geometry": route_res.route_geometry,
        "provider": route_res.provider,
        "travel_time_is_estimate": bool(route_res.is_live_maps_data),
        "traffic_included": False,
        "route_source_note": (
            f"Road route estimate via {route_res.provider} (live traffic not included)"
            if route_res.available
            else "Route unavailable"
        ),
        **hours_fields,
        "message": route_res.message or origin_message,
    }
