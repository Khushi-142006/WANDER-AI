"""
Stage 8C Venue + Offering recommendation route for WANDER-AI Feature 1.

Exposes POST /venue-recommendations alongside existing Feature 1 endpoints.
"""

from fastapi import APIRouter, HTTPException

from models.schemas import VenueRecommendationRequest, VenueRecommendationResponse
from services.crowd_predictor_service import CrowdPredictorService
from services.venue_recommendation_service import (
    UnknownOfferingSelectionError,
    VenueRecommendationService,
)

router = APIRouter(prefix="/venue-recommendations", tags=["Venue Recommendations"])


@router.post(
    "",
    response_model=VenueRecommendationResponse,
    summary="Get Venue + Offering context-aware recommendations",
    description=(
        "Evaluates venues and offerings across Nature & Tourist Places, Food & Cafés, "
        "Adventure & Fun, and Unique Experiences using rule-based Decimal pricing, "
        "bidirectional travel-time checks, facility filters, and Surprise Me diversity."
    ),
)
def get_venue_recommendations(
    request: VenueRecommendationRequest,
) -> VenueRecommendationResponse:
    """Evaluate user context against the Venue + Offering dataset."""
    try:
        service = VenueRecommendationService()
        response = service.recommend(request)
        return CrowdPredictorService().enrich_recommendation_response(response)
    except UnknownOfferingSelectionError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except (FileNotFoundError, ValueError) as exc:
        raise HTTPException(
            status_code=500,
            detail=f"Unable to generate venue recommendations: {exc}",
        ) from exc
