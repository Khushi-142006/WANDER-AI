"""
Tourist Crowd Predictor & All-India / Karnataka Heatmap API routes for WANDER-AI.

Exposes:
- GET /crowd/health
- GET /crowd/dataset
- GET /crowd/belagavi-benchmarks
- GET /crowd/asi-monuments
- POST /crowd/explore-heatmap
"""

from typing import Optional

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field

from models.schemas import VenueRecommendationResponse
from services.crowd_predictor_service import CrowdPredictorService
from services.geoapify_service import GeoapifyServiceError

router = APIRouter(prefix="/crowd", tags=["Tourist Crowd Predictor"])


class ExploreHeatmapRequest(BaseModel):
    destination: str = Field(..., min_length=2, max_length=120)
    date: Optional[str] = None
    hour: int = Field(default=11, ge=0, le=23)
    preferred_categories: list[str] = Field(default_factory=list)
    interests: list[str] = Field(default_factory=list)
    include_synthetic_preview: bool = False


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
        )
    except GeoapifyServiceError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.detail) from exc
    except (FileNotFoundError, ValueError) as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc
